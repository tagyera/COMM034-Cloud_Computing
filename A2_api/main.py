import json
import os
import tempfile

import functions_framework
import text_analysis as ta
from google.cloud import storage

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


# Reads the caller's choice from ?analyses=..., a form field or a JSON body.
# Accepts "top_words,sentence_lengths", a JSON list, or nothing / "all".
def get_requested_analyses(request):
    body = request.get_json(silent=True) or {}
    value = (request.args.get("analyses") or request.form.get("analyses")
             or body.get("analyses") or "all")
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
    body = request.get_json(silent=True) or {}
    bucket = request.args.get("bucket") or body.get("bucket")
    name = request.args.get("file_name") or body.get("file_name")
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

    return {"file": filename,
            "analyses_run": analyses,
            "results": run_analyses(file_bytes, analyses)}


@functions_framework.cloud_event
def analyse_upload(cloud_event):
    data = cloud_event.data
    bucket, name = data["bucket"], data["name"]
    if not name.endswith(".txt"):
        print(f"Skipping {name}: not a .txt file")
        return

    file_bytes = gcs().bucket(bucket).blob(name).download_as_bytes()
    results = run_analyses(file_bytes, list(ANALYSES))

    out_name = name[:-4] + ".json"
    gcs().bucket(os.environ["RESULTS_BUCKET"]).blob(out_name) \
        .upload_from_string(json.dumps({"file": name, "results": results}),
                            content_type="application/json")
    print(f"Analysed gs://{bucket}/{name} -> {out_name}")