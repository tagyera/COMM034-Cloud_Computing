"""
COMM034 Coursework - Task A5: the queries behind the reporting page.

Every number on the page comes from BigQuery, not from Firestore. The queries
are started together, so the page waits for the slowest one and not for the sum.
"""

import os

from google.cloud import bigquery, scheduler_v1

DATASET = os.environ.get("BQ_DATASET", "text_analytics")
LOCATION = os.environ.get("BQ_LOCATION", "europe-west2")
SCHEDULER_JOB = os.environ.get("SCHEDULER_JOB", "etl-hourly")

QUERIES = {
    # Longer files count for more in the mean, because each file's mean is
    # weighted by its number of sentences.
    "totals": """
        SELECT COUNT(*) AS files,
               IFNULL(SUM(hit_count), 0) AS cache_hits,
               IFNULL(SUM(hit_count * analysis_ms) / 1000, 0) AS seconds_saved,
               IFNULL(SUM(sentences), 0) AS sentences,
               SUM(mean_sentence_length * sentences) / NULLIF(SUM(sentences), 0) AS mean_length
        FROM files""",
    "words": """
        SELECT w.word AS label, SUM(w.count) AS value, COUNT(*) AS files
        FROM files, UNNEST(top_words) AS w
        GROUP BY label ORDER BY value DESC, label LIMIT 20""",
    "starts": """
        SELECT w.word AS label, SUM(w.count) AS value, COUNT(*) AS files
        FROM files, UNNEST(sentence_starts) AS w
        GROUP BY label ORDER BY value DESC, label LIMIT 10""",
    "lengths": """
        SELECT original_filename, sentences, mean_sentence_length,
               median_sentence_length, std_dev_sentence_length, hit_count
        FROM files WHERE sentences IS NOT NULL
        ORDER BY mean_sentence_length DESC LIMIT 30""",
    "days": """
        SELECT DATE(first_analysed_at, 'Europe/London') AS label, COUNT(*) AS value
        FROM files GROUP BY label ORDER BY label DESC LIMIT 14""",
    "runs": """
        SELECT * FROM pipeline_runs ORDER BY started_at DESC LIMIT 10""",
}

_bq = None
_scheduler = None


def bigquery_client():
    global _bq
    if _bq is None:
        _bq = bigquery.Client(location=LOCATION)
    return _bq


# Runs all the queries and returns {name: list of rows}. The byte limit stops
# a query that would scan far more than these small tables should need.
def get_report():
    bq = bigquery_client()
    config = bigquery.QueryJobConfig(
        default_dataset=f"{bq.project}.{DATASET}",
        maximum_bytes_billed=100 * 1024 * 1024)
    jobs = {name: bq.query(sql, job_config=config) for name, sql in QUERIES.items()}
    return {name: [dict(row.items()) for row in job.result()]
            for name, job in jobs.items()}


# Starts the Cloud Scheduler job now, exactly as if its time had come. The
# job calls the ETL function, so the web app never needs access to it.
def start_pipeline():
    global _scheduler
    if _scheduler is None:
        _scheduler = scheduler_v1.CloudSchedulerClient()
    _scheduler.run_job(name=_scheduler.job_path(
        bigquery_client().project, LOCATION, SCHEDULER_JOB))
