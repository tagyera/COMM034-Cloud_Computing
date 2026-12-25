"""
COMM034 Coursework - Tasks A3 to A5: a Flask web app that analyses several
text files in parallel by calling the A2 Text Analysis API.

What happens when the user submits a batch:
  1. Uploaded files are saved to Cloud Storage under uploads/<batch id>/.
     (The user can also tick files that are already in the bucket.)
  2. The app sends one HTTP request per file to the `analyse` Cloud Run
     function, all at the same time, using a ThreadPoolExecutor. The function
     handles one request per instance, so Cloud Run starts one instance per
     file and the files are analysed in parallel.
  3. The function checks its Firestore cache before it analyses a file (A4)
     and replies with "hit", "miss" and so on.
  4. The results page shows a comparison table, each file's full results,
     whether each one was analysed or came from the cache, and the timings.

/cached lists the files that are in the cache, read straight from Firestore.
/report shows statistics about all the files, read from BigQuery (A5). Its
button starts the pipeline that copies new results there (see reporting.py).

Settings come from environment variables:
  ANALYSE_URL   URL of the A2 `analyse` function
  INPUT_BUCKET  Cloud Storage bucket that holds the text files
  MAX_PARALLEL  most requests in flight at once (default 10)
  FIRESTORE_DATABASE  Firestore database that holds the cache (default "(default)")
  BQ_DATASET, BQ_LOCATION, SCHEDULER_JOB  used by reporting.py
"""

import hashlib
import os
import time
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import requests
from flask import Flask, redirect, render_template, request, url_for
from google.cloud import firestore, storage
from werkzeug.utils import secure_filename

import reporting

ANALYSE_URL = os.environ.get("ANALYSE_URL", "")
INPUT_BUCKET = os.environ.get("INPUT_BUCKET", "")
MAX_PARALLEL = int(os.environ.get("MAX_PARALLEL", "10"))
MAX_FILES = 20
FIRESTORE_DATABASE = os.environ.get("FIRESTORE_DATABASE", "(default)")

# Name sent to the API -> label shown in the web page
ANALYSES = {
    "top_words": "Top 50 words",
    "sentence_starts": "Top 30 sentence starts",
    "sentence_lengths": "Sentence length statistics",
}

# Cache status sent back by the API -> label shown in the web page.
CACHE_LABELS = {
    "hit": "From cache",
    "partial": "Partly cached",
    "miss": "Analysed",
    "refresh": "Analysed again",
    "unavailable": "Analysed (cache unavailable)",
}

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 30 * 1024 * 1024   # Cloud Run's limit is 32 MB

_storage_client = None
_db = None


# One Cloud Storage client, created on first use and reused afterwards.
def bucket():
    global _storage_client
    if _storage_client is None:
        _storage_client = storage.Client()
    return _storage_client.bucket(INPUT_BUCKET)


# Text files already in the bucket, for the "choose existing files" list.
def list_bucket_files():
    try:
        return sorted(b.name for b in bucket().list_blobs() if b.name.endswith(".txt"))
    except Exception as e:
        app.logger.warning("Could not list bucket: %s", e)
        return []


# The newest files in the cache. select() leaves out the word lists, which
# this page doesn't show, so much less data is sent.
def cached_files(limit=50):
    global _db
    if _db is None:
        _db = firestore.Client(database=FIRESTORE_DATABASE)
    query = (_db.collection("analyses")
             .select(["original_filename", "filenames", "size_bytes",
                      "analysis_ms", "hit_count", "first_analysed_at",
                      "updated_at"])
             .order_by("updated_at", direction=firestore.Query.DESCENDING)
             .limit(limit))
    return [{"hash": doc.id, **doc.to_dict()} for doc in query.stream()]


# Work for one file: upload it to Cloud Storage if it is new, then ask the
# A2 API to analyse it. Runs in its own thread, so files run side by side.
def analyse_one(job, analyses, refresh=False):
    start = time.perf_counter()
    try:
        if job["data"] is not None:
            bucket().blob(job["path"]).upload_from_string(
                job["data"], content_type="text/plain")
        resp = requests.post(
            ANALYSE_URL,
            json={"bucket": INPUT_BUCKET, "file_name": job["path"],
                  "analyses": analyses, "refresh": refresh},
            timeout=300)
        body = resp.json()
        if resp.status_code != 200:
            raise RuntimeError(body.get("error", f"HTTP {resp.status_code}"))
        return {"name": job["name"], "path": job["path"],
                "results": body["results"], "error": None,
                "cache": body["cache"], "file_hash": body["file_hash"],
                "timings": body["timings_ms"],
                "seconds": round(time.perf_counter() - start, 2)}
    except Exception as e:
        return {"name": job["name"], "path": job["path"], "results": {},
                "cache": None, "error": str(e), "seconds": round(time.perf_counter() - start, 2)}


# Runs a list of jobs, either all at once (parallel) or one after another
# (serial, kept only so the two can be timed against each other).
def run_jobs(jobs, analyses, parallel, refresh):
    if parallel and jobs:
        with ThreadPoolExecutor(max_workers=min(MAX_PARALLEL, len(jobs))) as pool:
            return list(pool.map(lambda j: analyse_one(j, analyses, refresh), jobs))
    return [analyse_one(j, analyses, refresh) for j in jobs]


# Runs the batch. If two uploads have the same content, sending both at once
# would analyse both, because neither is in the cache yet. So the first copy
# goes in round 1 and its duplicates wait for round 2, where they are hits.
def run_batch(jobs, analyses, parallel=True, refresh=False):
    start = time.perf_counter()
    seen, first, duplicates = set(), [], []
    for job in jobs:
        key = hashlib.sha256(job["data"]).hexdigest() if job["data"] is not None else job["path"]
        (duplicates if key in seen else first).append(job)
        seen.add(key)
    done = run_jobs(first, analyses, parallel, refresh)
    done += run_jobs(duplicates, analyses, parallel, refresh=False)
    order = {id(job): n for n, job in enumerate(jobs)}      # back to form order
    pairs = sorted(zip(first + duplicates, done), key=lambda p: order[id(p[0])])
    return [result for _, result in pairs], round(time.perf_counter() - start, 2)


# Words that appear in the top-50 list of every file that was analysed.
def shared_top_words(results):
    lists = [r["results"].get("top_words") for r in results if not r["error"]]
    lists = [l for l in lists if l]
    if len(lists) < 2:
        return []
    common = set.intersection(*({w["word"] for w in l} for l in lists))
    totals = Counter()
    for l in lists:
        for w in l:
            if w["word"] in common:
                totals[w["word"]] += w["count"]
    return totals.most_common()


@app.route("/")
def index():
    return render_template("index.html", analyses=ANALYSES,
                           bucket_files=list_bucket_files(),
                           bucket_name=INPUT_BUCKET, max_files=MAX_FILES)


@app.route("/analyse", methods=["POST"])
def analyse():
    analyses = [a for a in request.form.getlist("analyses") if a in ANALYSES]
    parallel = request.form.get("mode", "parallel") == "parallel"
    refresh = request.form.get("cache", "use") == "refresh"
    batch_id = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]

    # New uploads: read the bytes now, upload them inside the worker threads.
    jobs = []
    for f in request.files.getlist("files"):
        name = secure_filename(f.filename or "")
        if name.endswith(".txt"):
            jobs.append({"name": name, "path": f"uploads/{batch_id}/{name}",
                         "data": f.read()})
    # Files the user ticked that are already in the bucket.
    for path in request.form.getlist("existing"):
        jobs.append({"name": path.rsplit("/", 1)[-1], "path": path, "data": None})

    error = None
    if not ANALYSE_URL or not INPUT_BUCKET:
        error = "ANALYSE_URL and INPUT_BUCKET must be set."
    elif not analyses:
        error = "Choose at least one analysis."
    elif not jobs:
        error = "Upload or choose at least one .txt file."
    elif len(jobs) > MAX_FILES:
        error = f"Choose at most {MAX_FILES} files."
    if error:
        return render_template("index.html", analyses=ANALYSES, error=error,
                               bucket_files=list_bucket_files(),
                               bucket_name=INPUT_BUCKET, max_files=MAX_FILES), 400

    results, wall = run_batch(jobs, analyses, parallel, refresh)
    total_single = round(sum(r["seconds"] for r in results), 2)
    from_cache = sum(r["cache"] == "hit" for r in results)
    failed = sum(r["error"] is not None for r in results)
    app.logger.info("batch %s: %d files, %d from cache, %s, %.2f s", batch_id,
                    len(jobs), from_cache, "parallel" if parallel else "serial", wall)
    return render_template(
        "results.html", results=results, analyses=analyses, labels=ANALYSES,
        cache_labels=CACHE_LABELS, from_cache=from_cache,
        failed=failed,
        parallel=parallel, wall=wall, total_single=total_single,
        speedup=round(total_single / wall, 1) if wall else None,
        shared=shared_top_words(results), batch_id=batch_id,
        workers=min(MAX_PARALLEL, len(jobs)) if parallel else 1)


@app.route("/cached")
def cached():
    try:
        return render_template("cached.html", files=cached_files(), error=None)
    except Exception as e:
        app.logger.warning("Could not read Firestore: %s", e)
        return render_template("cached.html", files=[],
                               error=f"Could not read Firestore: {e}"), 503


# A5: summary statistics, queried from BigQuery each time the page is opened.
@app.route("/report")
def report():
    try:
        return render_template("report.html", data=reporting.get_report(),
                               started="started" in request.args, error=None)
    except Exception as e:
        app.logger.warning("Could not query BigQuery: %s", e)
        return render_template("report.html", data=None, started=False,
                               error=f"Could not query BigQuery: {e}"), 503


# A5: the "Run pipeline now" button.
@app.route("/report/run", methods=["POST"])
def run_pipeline():
    try:
        reporting.start_pipeline()
    except Exception as e:
        app.logger.warning("Could not start the pipeline: %s", e)
        return render_template("report.html", data=None, started=False,
                               error=f"Could not start the pipeline: {e}"), 503
    return redirect(url_for("report", started=1))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080)), debug=True)
