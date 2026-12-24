"""
Tests for the A5 pipeline. Firestore and BigQuery are replaced by stand-ins, so
they run anywhere without a Google Cloud login:

    pip install pytest -r A2_api/requirements.txt -r A5_pipeline/requirements.txt
    pytest tests
"""

import pathlib
import sys
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

ROOT = pathlib.Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "A5_pipeline"))
import etl

NOW = datetime(2026, 12, 28, 14, 0, 2, tzinfo=timezone.utc)
DOC = {
    "original_filename": "a.txt", "filenames": ["a.txt", "b.txt"],
    "size_bytes": 62, "analysis_version": 1, "analysis_ms": 4.2, "hit_count": 3,
    "first_analysed_at": NOW - timedelta(days=1), "updated_at": NOW,
    "results": {
        "top_words": [{"word": "door", "count": 2}],
        "sentence_starts": [{"word": "the", "count": 2}],
        "sentence_lengths": {"sentences": 3, "mean": 4.33, "median": 3, "std_dev": 1.89}},
}


@pytest.fixture
def pipeline(monkeypatch):
    """Records what the pipeline read, loaded and logged."""
    seen = SimpleNamespace(watermark="not read", rows=None, runs=[])

    def read_documents(watermark):
        seen.watermark = watermark
        return [SimpleNamespace(id="hash1", to_dict=lambda: DOC)]

    def load_files(rows, run_id, full):
        seen.rows = rows
        return len(rows), 0

    monkeypatch.setattr(etl, "get_watermark", lambda: NOW)
    monkeypatch.setattr(etl, "read_documents", read_documents)
    monkeypatch.setattr(etl, "load_files", load_files)
    monkeypatch.setattr(etl, "record_run", seen.runs.append)
    return seen


def test_run_is_scheduled_only_when_its_due_time_has_passed():
    assert etl.trigger_type("2026-12-28T14:00:00Z", NOW) == "scheduled"
    assert etl.trigger_type("2026-12-28T15:00:00Z", NOW) == "manual"   # next run
    assert etl.trigger_type(None, NOW) == "manual"


def test_document_becomes_one_flat_row():
    row = etl.to_row("hash1", DOC, NOW)
    assert (row["file_hash"], row["sentences"], row["mean_sentence_length"]) == ("hash1", 3, 4.33)
    assert row["top_words"] == [{"word": "door", "count": 2}]
    assert row["updated_at"] == "2026-12-28T14:00:02+00:00"


def test_analysis_that_was_never_requested_is_left_empty():
    doc = {**DOC, "results": {"top_words": DOC["results"]["top_words"]}}
    row = etl.to_row("hash1", doc, NOW)
    assert row["sentences"] is None and row["sentence_starts"] == []


def test_row_columns_match_the_table_schema():
    import json
    schema = json.loads((ROOT / "A5_pipeline/schema/files.json").read_text())
    assert list(etl.to_row("hash1", DOC, NOW)) == [f["name"] for f in schema]


def test_incremental_run_starts_from_the_watermark(pipeline):
    run = etl.run_pipeline("scheduled")
    assert pipeline.watermark == NOW
    assert (run["mode"], run["docs_read"], run["rows_inserted"]) == ("incremental", 1, 1)
    assert pipeline.runs == [run]


def test_full_run_ignores_the_watermark(pipeline):
    assert etl.run_pipeline("manual", full=True)["mode"] == "full"
    assert pipeline.watermark is None


def test_failed_run_is_recorded_and_still_raises(pipeline, monkeypatch):
    def fail(*args):
        raise RuntimeError("no warehouse")
    monkeypatch.setattr(etl, "load_files", fail)
    with pytest.raises(RuntimeError):
        etl.run_pipeline("scheduled")
    assert (pipeline.runs[0]["status"], pipeline.runs[0]["error"]) == ("failed", "no warehouse")
