# COMM034-Cloud_Computing
COMM034 Cloud Computing Coursework – Event-driven text analysis service

| Folder | Part | What it is |
| --- | --- | --- |
| `A1_analysis/` | A1 | The three text analysis functions |
| `A2_api/` | A2, A4 | Text Analysis API: a Cloud Run function with a Firestore cache |
| `webapp/` | A3, A4, A5 | Flask web app on Cloud Run: analyses several files in parallel, and shows the BigQuery report |
| `A5_pipeline/` | A5 | ETL pipeline: a private Cloud Run function that copies Firestore to BigQuery, and the table schemas |
| `terraform/` | A6 | Terraform configuration that deploys everything above |
| `tests/` | A4, A5 | Tests for the cache and the pipeline |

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
  --set-env-vars=ANALYSE_URL=$ANALYSE_URL,INPUT_BUCKET=$IN_BUCKET,MAX_PARALLEL=10,BQ_DATASET=text_analytics,BQ_LOCATION=$REGION,SCHEDULER_JOB=etl-hourly \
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

## A5: Scheduled pipeline and report

Cloud Scheduler calls the private `etl` function every hour. Each run reads the Firestore documents whose `updated_at` is newer than the newest one in BigQuery, loads them into a staging table and merges them into `files` by hash. Every run is recorded in `pipeline_runs`.

```bash
gcloud services enable bigquery.googleapis.com cloudscheduler.googleapis.com
bq --location=$REGION mk --dataset $PROJECT_ID:text_analytics
bq mk --table text_analytics.files A5_pipeline/schema/files.json
bq mk --table text_analytics.pipeline_runs A5_pipeline/schema/pipeline_runs.json
bq query --location=$REGION --use_legacy_sql=false \
  "GRANT \`roles/bigquery.dataEditor\` ON SCHEMA text_analytics TO 'serviceAccount:$SA'"
for ROLE in roles/bigquery.jobUser roles/cloudscheduler.jobRunner; do
  gcloud projects add-iam-policy-binding $PROJECT_ID \
    --member=serviceAccount:$SA --role=$ROLE --condition=None
done
```

Deploy from `A5_pipeline/`, then create the schedule:

```bash
gcloud functions deploy etl --gen2 --runtime=python313 --region=$REGION \
  --source=. --entry-point=etl --trigger-http --no-allow-unauthenticated \
  --service-account=$SA --memory=512Mi --timeout=120s --max-instances=1 \
  --set-env-vars=BQ_DATASET=text_analytics,BQ_LOCATION=$REGION
export ETL_URL=$(gcloud functions describe etl --gen2 --region=$REGION --format='value(serviceConfig.uri)')
gcloud run services add-iam-policy-binding etl --region=$REGION \
  --member=serviceAccount:$SA --role=roles/run.invoker
gcloud scheduler jobs create http etl-hourly --location=$REGION \
  --schedule="0 * * * *" --time-zone="Europe/London" --uri=$ETL_URL --http-method=POST \
  --oidc-service-account-email=$SA --oidc-token-audience=$ETL_URL \
  --attempt-deadline=180s --max-retry-attempts=3
```

Run it by hand with the **Run pipeline now** button on the web app's Report page, or:

```bash
gcloud scheduler jobs run etl-hourly --location=$REGION
curl -X POST -H "Authorization: Bearer $(gcloud auth print-identity-token)" "$ETL_URL?full=true"   # full reload
```

## A6: Terraform

`terraform/` deploys the whole system: both functions, the web app, the input bucket, Firestore, BigQuery, Cloud Scheduler and the IAM roles. It makes a separate copy whose names start with `tf-`, so it can run beside the one deployed with the commands above. The functions and the web app read the database name from `FIRESTORE_DATABASE`, which is `(default)` when it is not set.

It needs Terraform 1.5 or newer and a signed-in `gcloud`, which builds the web app's image.

```bash
cd terraform
cp terraform.tfvars.example terraform.tfvars   # then set project_id
terraform init
terraform plan
terraform apply
terraform output webapp_url
terraform destroy
```

| Module | Creates |
| --- | --- |
| `apis` | Turns on the Google Cloud APIs, and leaves them on after `destroy` |
| `build` | Source bucket, image repository and the account that runs Cloud Build |
| `database` | Firestore database, with indexing off for `results` |
| `warehouse` | BigQuery dataset, with one table per file in `A5_pipeline/schema/` |
| `function` | A Cloud Run function from a folder of code. Used for `analyse` and `etl` |
| `scheduler` | The hourly job that calls `etl` |
| `webapp` | Builds the Flask image and runs it on Cloud Run |

The input bucket is in `main.tf`, and the service accounts and their roles are in `iam.tf`. The state file is local and is not committed.

## Tests

```bash
pip install pytest -r A2_api/requirements.txt -r A5_pipeline/requirements.txt
pytest tests
```
