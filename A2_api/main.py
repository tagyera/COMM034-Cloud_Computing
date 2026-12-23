"""
COMM034 Coursework - Tasks A2 and A4: the Text Analysis API.

HTTP Cloud Run function. The caller sends a text file, or names one in Cloud
Storage, and chooses which analyses to run with "analyses".

A4 adds a cache. The file's SHA-256 hash is looked up in Firestore first, and
only analyses that are not stored yet are run. "cache" in the reply says what
happened:
    hit          every result came from Firestore, nothing was analysed
    partial      some results were stored, only the missing ones were analysed
    miss         none of the results were stored, so all were analysed
    refresh      the caller sent refresh=true, so all were analysed again
    unavailable  Firestore could not be reached, so the file was analysed
"""

import os
import tempfile
import time

import functions_framework
from google.cloud import storage

import cache
import text_analysis as ta

# Name the caller uses -> A1 function that does the work.
ANALYSES = {
    "top_words": ta.most_frequent_words,
    "sentence_starts": ta.most_freq_word_start_sentence,
    "sentence_lengths": ta.stats_sentence_length,
}

_storage_client = None


# One Cloud Storage client, created on first use and then reused by warm
# instances (creating it on every request would add latency).
def gcs():
    global _storage_client
    if _storage_client is None:
        _storage_client = storage.Client()
    return _storage_client


# A setting can come from the URL (?name=...), a form field or a JSON body.
def get_setting(request, name, default):
    body = request.get_json(silent=True) or {}
    return (request.args.get(name) or request.form.get(name)
            or body.get(name) or default)


# Accepts "top_words,sentence_lengths", a JSON list, or nothing / "all".
def get_requested_analyses(request):
    value = get_setting(request, "analyses", "all")
    if isinstance(value, str):
        value = [v.strip() for v in value.split(",") if v.strip()]
    if value == ["all"]:
        return list(ANALYSES)
    return value


# Returns the raw bytes of the file: an uploaded file, or bucket + file_name.
def get_file_bytes(request):
    if "file" in request.files:
        f = request.files["file"]
        return f.filename, f.read()
    bucket = get_setting(request, "bucket", None)
    name = get_setting(request, "file_name", None)
    if bucket and name:
        blob = gcs().bucket(bucket).blob(name)
        return name, blob.download_as_bytes()
    return None, None


# The A1 functions take a file name, so the bytes are saved to a temporary
# file (in /tmp, the only writable folder) and deleted afterwards.
def run_analyses(file_bytes, analyses):
    with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as tmp:
        tmp.write(file_bytes)
        path = tmp.name
    try:
        return {name: ANALYSES[name](path) for name in analyses}
    finally:
        os.remove(path)


def ms_since(start):
    return round((time.perf_counter() - start) * 1000, 1)


# A4: check the cache, analyse only what is missing, store what is new.
def analyse_with_cache(filename, file_bytes, analyses, refresh):
    start = time.perf_counter()
    name = os.path.basename(filename)
    file_hash = cache.hash_file(file_bytes)

    # 1. Look the hash up. If Firestore fails, carry on without the cache.
    lookup_start = time.perf_counter()
    try:
        stored, available = cache.lookup(file_hash), True
    except Exception as e:
        print(f"Cache lookup failed: {e}")
        stored, available = None, False
    lookup_ms = ms_since(lookup_start)

    # 2. Decide which analyses still have to be run.
    results = dict(stored["results"]) if stored else {}
    missing = [a for a in analyses if refresh or a not in results]
    if not available:
        status = "unavailable"
    elif refresh:
        status = "refresh"
    elif not missing:
        status = "hit"
    else:
        status = "miss" if missing == analyses else "partial"

    # 3. Run them, and update the cache.
    analysis_start = time.perf_counter()
    if missing:
        results.update(run_analyses(file_bytes, missing))
    analysis_ms = ms_since(analysis_start) if missing else 0

    if available:
        try:
            if missing:
                # A refresh repeats work, so it doesn't add to the stored time.
                total_ms = stored["analysis_ms"] if stored else analysis_ms
                if stored and not refresh:
                    total_ms += analysis_ms
                cache.save(file_hash, name, len(file_bytes), results,
                           total_ms, is_new=stored is None)
            else:
                cache.record_hit(file_hash, name)
        except Exception as e:
            print(f"Cache write failed: {e}")

    print(f"cache={status} file={name} hash={file_hash[:12]} "
          f"lookup_ms={lookup_ms} analysis_ms={analysis_ms}")
    return {"file": filename,
            "file_hash": file_hash,
            "analyses_run": analyses,
            "cache": status,
            "newly_analysed": missing,
            "timings_ms": {"lookup": lookup_ms, "analysis": analysis_ms,
                           "total": ms_since(start)},
            "results": {a: results[a] for a in analyses}}


@functions_framework.http
def analyse(request):
    analyses = get_requested_analyses(request)
    unknown = [a for a in analyses if a not in ANALYSES]
    if unknown or not analyses:
        return {"error": f"unknown analyses: {unknown}",
                "valid_analyses": list(ANALYSES)}, 400

    try:
        filename, file_bytes = get_file_bytes(request)
    except Exception as e:               # e.g. the object does not exist
        return {"error": f"could not read file: {e}"}, 404
    if file_bytes is None:
        return {"error": "send a file upload ('file') or 'bucket' and "
                         "'file_name' of a file in Cloud Storage"}, 400

    refresh = str(get_setting(request, "refresh", "")).lower() == "true"
    return analyse_with_cache(filename, file_bytes, analyses, refresh)
