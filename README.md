# COMM034-Cloud_Computing
COMM034 Cloud Computing Coursework – Event-driven text analysis service

| Folder | Part | What it is |
| --- | --- | --- |
| `A1_analysis/` | A1 | The three text analysis functions |
| `A2_api/` | A2, A4 | Text Analysis API: a Cloud Run function with a Firestore cache |
| `webapp/` | A3, A4 | Flask web app on Cloud Run that analyses several files in parallel |
| `tests/` | A4 | Tests for the cache logic |

## Settings used by the commands below

```bash
export PROJECT_ID=your-project-id
export REGION=europe-west2
export IN_BUCKET=${PROJECT_ID}-a2-input
export SA=$(gcloud projects describe $PROJECT_ID --format='value(projectNumber)')-compute@developer.gserviceaccount.com
```

## A2: Text Analysis API

Deploy from `A2_api/`:

```bash
gcloud functions deploy analyse --gen2 --runtime=python313 --region=$REGION \
  --source=. --entry-point=analyse --trigger-http --allow-unauthenticated \
  --memory=512Mi --timeout=60s
```

Choose any of `top_words`, `sentence_starts` and `sentence_lengths`, or leave `analyses` out to run all three:

```bash
curl -F "file=@book.txt" "$URL?analyses=top_words,sentence_lengths"
```

## A3: Flask web app

The app saves uploads to Cloud Storage and sends one request per file to the API at the same time.

```bash
gcloud storage buckets add-iam-policy-binding gs://$IN_BUCKET \
  --member=serviceAccount:$SA --role=roles/storage.objectUser
```

Deploy from `webapp/`:

```bash
gcloud run deploy webapp --source . --region=$REGION --allow-unauthenticated \
  --service-account=$SA \
  --set-env-vars=ANALYSE_URL=$ANALYSE_URL,INPUT_BUCKET=$IN_BUCKET,MAX_PARALLEL=10 \
  --memory=512Mi --timeout=300
```

Five books, warm, average of three runs: 8.09 s in parallel, 13.76 s one after another (1.70 times faster).

## A4: Firestore cache

The API hashes each file's bytes with SHA-256 and uses the hash as the document ID in the Firestore collection `analyses`. A known hash returns the stored results. The `cache` field in the reply is `hit`, `partial`, `miss`, `refresh` or `unavailable`.

```bash
gcloud services enable firestore.googleapis.com
gcloud firestore databases create --location=$REGION
gcloud firestore indexes fields update results --collection-group=analyses --disable-indexes
gcloud projects add-iam-policy-binding $PROJECT_ID \
  --member=serviceAccount:$SA --role=roles/datastore.user --condition=None
```

Average of three warm runs, with the files read from the bucket:

| Files | Analysed | From the cache | Speed-up |
| --- | --- | --- | --- |
| Five books in parallel | 5.97 s | 0.66 s | 9.0 times |
| Bleak House alone | 5.60 s | 0.28 s | 19.8 times |

Send `refresh=true` to analyse a file again. Increase `ANALYSIS_VERSION` in `cache.py` when `text_analysis.py` changes.

## Tests

```bash
pip install pytest -r A2_api/requirements.txt
pytest tests
```
