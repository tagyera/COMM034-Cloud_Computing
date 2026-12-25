-- A5 SQL reference: a readable copy of the queries used by the deployed code.
-- The code does not read this file. The live versions are in etl.py (pipeline)
-- and reporting.py (report page). If a query changes there, update it here too.

-- ============================================================
-- LISTING 1: pipeline, Firestore to BigQuery (etl.py)
-- files_staging stands for the temporary table each run creates and deletes,
-- so the MERGE cannot be run by hand.
-- ============================================================

-- 1. Find the newest change already in BigQuery
SELECT MAX(updated_at) AS newest FROM text_analytics.files;

-- 2. After loading the changed documents into files_staging
MERGE text_analytics.files T
USING text_analytics.files_staging S
ON T.file_hash = S.file_hash
WHEN MATCHED AND S.updated_at > T.updated_at THEN
  UPDATE SET
    original_filename = S.original_filename, filenames = S.filenames,
    size_bytes = S.size_bytes, analysis_version = S.analysis_version,
    analysis_ms = S.analysis_ms, hit_count = S.hit_count, sentences = S.sentences,
    mean_sentence_length = S.mean_sentence_length,
    median_sentence_length = S.median_sentence_length,
    std_dev_sentence_length = S.std_dev_sentence_length, top_words = S.top_words,
    sentence_starts = S.sentence_starts, first_analysed_at = S.first_analysed_at,
    updated_at = S.updated_at, loaded_at = S.loaded_at
WHEN NOT MATCHED THEN
  INSERT (
    file_hash, original_filename, filenames, size_bytes, analysis_version, analysis_ms,
    hit_count, sentences, mean_sentence_length, median_sentence_length,
    std_dev_sentence_length, top_words, sentence_starts, first_analysed_at, updated_at,
    loaded_at)
  VALUES (
    S.file_hash, S.original_filename, S.filenames, S.size_bytes, S.analysis_version,
    S.analysis_ms, S.hit_count, S.sentences, S.mean_sentence_length,
    S.median_sentence_length, S.std_dev_sentence_length, S.top_words, S.sentence_starts,
    S.first_analysed_at, S.updated_at, S.loaded_at);

-- ============================================================
-- LISTING 2: report page (reporting.py)
-- These only read data and can be run in BigQuery Studio.
-- ============================================================

-- Totals
SELECT COUNT(*) AS files,
       IFNULL(SUM(hit_count), 0) AS cache_hits,
       IFNULL(SUM(hit_count * analysis_ms) / 1000, 0) AS seconds_saved,
       IFNULL(SUM(sentences), 0) AS sentences,
       SUM(mean_sentence_length * sentences) / NULLIF(SUM(sentences), 0) AS mean_length
FROM text_analytics.files;

-- Most frequent words
SELECT w.word AS label, SUM(w.count) AS value, COUNT(*) AS files
FROM text_analytics.files, UNNEST(top_words) AS w
GROUP BY label ORDER BY value DESC, label LIMIT 20;

-- Most common sentence starts
SELECT w.word AS label, SUM(w.count) AS value, COUNT(*) AS files
FROM text_analytics.files, UNNEST(sentence_starts) AS w
GROUP BY label ORDER BY value DESC, label LIMIT 10;

-- Sentence length by file
SELECT original_filename, sentences, mean_sentence_length,
       median_sentence_length, std_dev_sentence_length, hit_count
FROM text_analytics.files WHERE sentences IS NOT NULL
ORDER BY mean_sentence_length DESC LIMIT 30;

-- Files first analysed per day
SELECT DATE(first_analysed_at, 'Europe/London') AS label, COUNT(*) AS value
FROM text_analytics.files GROUP BY label ORDER BY label DESC LIMIT 14;

-- Latest pipeline runs
SELECT * FROM text_analytics.pipeline_runs ORDER BY started_at DESC LIMIT 10;
