"""
Tests for the A4 cache logic. Firestore is replaced by a dictionary, so they
run anywhere without a Google Cloud login:

    pip install pytest -r A2_api/requirements.txt
    pytest tests
"""

import pathlib
import sys

import flask
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / "A2_api"))
import cache
import main

BOOK = b"It was late. The door opened. The dog barked at the open door."


@pytest.fixture
def store(monkeypatch):
    docs = {}

    def save(file_hash, filename, size, results, ms, is_new):
        docs[file_hash] = {"results": results, "analysis_ms": ms, "hits": 0}

    def record_hit(file_hash, filename):
        docs[file_hash]["hits"] += 1

    monkeypatch.setattr(cache, "lookup", docs.get)
    monkeypatch.setattr(cache, "save", save)
    monkeypatch.setattr(cache, "record_hit", record_hit)
    return docs


def call(name, content, **settings):
    import io
    data = {"file": (io.BytesIO(content), name), **settings}
    with flask.Flask(__name__).test_request_context(method="POST", data=data):
        return main.analyse(flask.request)


def test_second_request_is_a_hit_with_the_same_results(store):
    first, second = call("a.txt", BOOK), call("a.txt", BOOK)
    assert (first["cache"], second["cache"]) == ("miss", "hit")
    assert first["results"] == second["results"]
    assert second["newly_analysed"] == []


def test_same_content_under_another_name_is_a_hit(store):
    call("a.txt", BOOK)
    assert call("copy_of_a.txt", BOOK)["cache"] == "hit"
    assert len(store) == 1


def test_same_name_with_different_content_is_a_miss(store):
    call("a.txt", BOOK)
    assert call("a.txt", BOOK + b"!")["cache"] == "miss"
    assert len(store) == 2


def test_only_missing_analyses_are_run(store):
    call("a.txt", BOOK, analyses="top_words")
    reply = call("a.txt", BOOK)
    assert reply["cache"] == "partial"
    assert reply["newly_analysed"] == ["sentence_starts", "sentence_lengths"]
    assert call("a.txt", BOOK)["cache"] == "hit"


def test_refresh_analyses_again_and_keeps_other_results(store):
    call("a.txt", BOOK)
    reply = call("a.txt", BOOK, analyses="top_words", refresh="true")
    assert (reply["cache"], reply["newly_analysed"]) == ("refresh", ["top_words"])
    assert call("a.txt", BOOK)["cache"] == "hit"


def test_still_works_when_firestore_is_down(monkeypatch):
    def fail(*args):
        raise RuntimeError("no database")
    monkeypatch.setattr(cache, "lookup", fail)
    reply = call("a.txt", BOOK)
    assert reply["cache"] == "unavailable"
    assert reply["results"]["sentence_lengths"]["sentences"] == 3
