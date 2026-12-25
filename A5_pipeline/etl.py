"""
COMM034 Coursework - Task A5: copy the analysis cache from Firestore to BigQuery.

Each run is incremental:
  extract    ask BigQuery for the newest `updated_at` it holds, then read only
             the Firestore documents changed since then
  transform  flatten each document into one row of the `files` table
  load       load the rows into a temporary staging table, then MERGE it into
             `files`, so a new hash is inserted and a known one is updated

The MERGE makes a run safe to repeat: the same document never gives two rows.
If `files` is empty there is no newest `updated_at`, so every document is copied.
Every run, successful or not, adds one row to `pipeline_runs`.
"""

import os
import uuid
from datetime import datetime, timedelta, timezone

from google.cloud import bigquery, firestore

COLLECTION = "analyses"
DATABASE = os.environ.get("FIRESTORE_DATABASE", "(default)")
DATASET = os.environ.get("BQ_DATASET", "text_analytics")
LOCATION = os.environ.get("BQ_LOCATION", "europe-west2")

# Each run reads again from one minute before the newest change it has, in
# case a document was still being saved while the last run was reading.
OVERLAP = timedelta(minutes=1)

_db = None
_bq = None


# One client of each kind, created on first use and reused by warm instances.
def firestore_client():
    global _db
    if _db is None:
        _db = firestore.Client(database=DATABASE)
    return _db


def bigquery_client():
    global _bq
    if _bq is None:
        _bq = bigquery.Client(location=LOCATION)
    return _bq


def table_id(name):
    return f"{bigquery_client().project}.{DATASET}.{name}"


# Cloud Scheduler sends the time a run was due. When someone starts the job by
# hand, Google sends the time of the NEXT run instead, or leaves the header
# out. So a due time that is still in the future means a manual run.
def trigger_type(schedule_time, now):
    try:
        due = datetime.fromisoformat(schedule_time)
        return "scheduled" if due <= now + timedelta(seconds=5) else "manual"
    except (TypeError, ValueError):
        return "manual"


# EXTRACT: the newest change that is already in the warehouse, or None.
def get_watermark():
    sql = f"SELECT MAX(updated_at) AS newest FROM `{table_id('files')}`"
    return next(iter(bigquery_client().query(sql).result())).newest


# EXTRACT: documents changed since the watermark, or all of them if it is None.
def read_documents(watermark):
    query = firestore_client().collection(COLLECTION)
    if watermark is not None:
        query = query.where(filter=firestore.FieldFilter(
            "updated_at", ">=", watermark - OVERLAP))
    return list(query.stream())


# TRANSFORM: one Firestore document -> one BigQuery row. The sentence_lengths
# map becomes four plain columns. The word lists stay together as repeated
# records, which SQL opens with UNNEST. An analysis that was never requested
# is missing from the document, and becomes NULL or an empty list.
def to_row(file_hash, doc, loaded_at):
    results = doc.get("results") or {}
    lengths = results.get("sentence_lengths") or {}
    first = doc.get("first_analysed_at")
    return {
        "file_hash": file_hash,
        "original_filename": doc.get("original_filename"),
        "filenames": doc.get("filenames") or [],
        "size_bytes": doc.get("size_bytes"),
        "analysis_version": doc.get("analysis_version"),
        "analysis_ms": doc.get("analysis_ms"),
        "hit_count": doc.get("hit_count", 0),
        "sentences": lengths.get("sentences"),
        "mean_sentence_length": lengths.get("mean"),
        "median_sentence_length": lengths.get("median"),
        "std_dev_sentence_length": lengths.get("std_dev"),
        "top_words": results.get("top_words") or [],
        "sentence_starts": results.get("sentence_starts") or [],
        "first_analysed_at": first.isoformat() if first else None,
        "updated_at": doc["updated_at"].isoformat(),
        "loaded_at": loaded_at.isoformat(),
    }


# The SQL that updates known hashes and inserts new ones, in one statement.
def merge_sql(target, staging, columns):
    updates = ", ".join(f"{c} = S.{c}" for c in columns if c != "file_hash")
    return f"""
        MERGE `{target}` T
        USING `{staging}` S
        ON T.file_hash = S.file_hash
        WHEN MATCHED AND S.updated_at > T.updated_at THEN
          UPDATE SET {updates}
        WHEN NOT MATCHED THEN
          INSERT ({", ".join(columns)}) VALUES ({", ".join("S." + c for c in columns)})
    """


# Batch load jobs are free in BigQuery, unlike streaming inserts.
def load_rows(rows, table, schema, disposition):
    config = bigquery.LoadJobConfig(schema=schema, write_disposition=disposition)
    bigquery_client().load_table_from_json(rows, table, job_config=config).result()


# LOAD: returns (rows inserted, rows updated).
def load_files(rows, run_id, full):
    bq, target = bigquery_client(), table_id("files")
    schema = bq.get_table(target).schema
    if full:                                    # replace the whole table
        load_rows(rows, target, schema, "WRITE_TRUNCATE")
        return len(rows), 0
    if not rows:
        return 0, 0
    staging = table_id(f"files_staging_{run_id}")
    try:
        load_rows(rows, staging, schema, "WRITE_TRUNCATE")
        job = bq.query(merge_sql(target, staging, [f.name for f in schema]))
        job.result()
        return job.dml_stats.inserted_row_count, job.dml_stats.updated_row_count
    finally:
        bq.delete_table(staging, not_found_ok=True)


def record_run(run):
    table = table_id("pipeline_runs")
    load_rows([run], table, bigquery_client().get_table(table).schema, "WRITE_APPEND")


# One pipeline run. `full` copies every document and replaces the table, which
# also removes files that have since been deleted from Firestore.
def run_pipeline(trigger, full=False):
    started = datetime.now(timezone.utc)
    run = {"run_id": started.strftime("%Y%m%d_%H%M%S_") + uuid.uuid4().hex[:6],
           "trigger": trigger, "mode": "full" if full else "incremental",
           "status": "success", "started_at": started.isoformat(),
           "docs_read": 0, "rows_inserted": 0, "rows_updated": 0, "error": None}
    try:
        docs = read_documents(None if full else get_watermark())
        run["docs_read"] = len(docs)
        rows = [to_row(d.id, d.to_dict(), started) for d in docs]
        run["rows_inserted"], run["rows_updated"] = load_files(rows, run["run_id"], full)
    except Exception as e:
        run["status"], run["error"] = "failed", str(e)[:500]
        raise
    finally:
        run["finished_at"] = datetime.now(timezone.utc).isoformat()
        print(f"pipeline {run}")
        try:
            record_run(run)
        except Exception as e:                  # never hide the real error
            print(f"Could not record the run: {e}")
    return run
