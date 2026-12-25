"""
COMM034 Coursework - Task A4: cache of analysis results in Firestore.

Collection `analyses`, one document per different file content. The document
ID is the SHA-256 hash of the file's bytes, so a lookup is a single read by
key and needs no query or index.

    analyses/{sha256}
        original_filename   name used the first time this content was seen
        filenames           every name this content has been sent under
        size_bytes          file size
        results             map: top_words, sentence_starts, sentence_lengths
        analysis_version    version of the A1 code that made the results
        analysis_ms         time the analysis took
        hit_count           how many times the cache was used for this file
        first_analysed_at   first time the file was analysed
        updated_at          last change (A5 can use it to copy only new data)
"""

import hashlib
import os

from google.cloud import firestore

COLLECTION = "analyses"

# The database that `gcloud` made is "(default)". Terraform (A6) makes its own and
# passes the name in here.
DATABASE = os.environ.get("FIRESTORE_DATABASE", "(default)")

# Increase this when text_analysis.py changes. Results stored by an older
# version are then ignored and worked out again.
ANALYSIS_VERSION = 1

_db = None


# One Firestore client, created on first use and reused by warm instances.
def document(file_hash):
    global _db
    if _db is None:
        _db = firestore.Client(database=DATABASE)
    return _db.collection(COLLECTION).document(file_hash)


# The hash depends only on the content, so a renamed copy has the same hash.
def hash_file(file_bytes):
    return hashlib.sha256(file_bytes).hexdigest()


# Returns the stored document for this hash, or None if there isn't one
# (or it was made by an older version of the analysis code).
def lookup(file_hash):
    data = document(file_hash).get().to_dict()
    if data and data.get("analysis_version") == ANALYSIS_VERSION:
        return data
    return None


# Cache hit: count it, and remember the name the file came in under.
def record_hit(file_hash, filename):
    document(file_hash).update({
        "hit_count": firestore.Increment(1),
        "filenames": firestore.ArrayUnion([filename]),
        "updated_at": firestore.SERVER_TIMESTAMP,
    })


# Cache miss: store the results. `is_new` is False when the document already
# exists and only gains analyses that were not asked for before.
def save(file_hash, filename, size_bytes, results, analysis_ms, is_new):
    data = {
        "results": results,
        "analysis_ms": analysis_ms,
        "filenames": firestore.ArrayUnion([filename]),
        "updated_at": firestore.SERVER_TIMESTAMP,
    }
    if is_new:
        data.update({
            "original_filename": filename,
            "size_bytes": size_bytes,
            "analysis_version": ANALYSIS_VERSION,
            "hit_count": 0,
            "first_analysed_at": firestore.SERVER_TIMESTAMP,
        })
        document(file_hash).set(data)
    else:
        document(file_hash).update(data)
