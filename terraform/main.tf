# COMM034 Coursework - Task A6: the whole Task A system as code.
#
# This file only connects the modules. Terraform works out the order from the
# references between them, for example the web app needs the URL of `analyse`.

# Google keeps the name of a deleted bucket or Firestore database for a while.
# A new random ending on each deployment means `apply` works straight after
# `destroy`.
resource "random_id" "suffix" {
  byte_length = 3
}

locals {
  # Every other resource takes the project ID from here and not from the
  # variable, so nothing is created before the APIs are on.
  project_id = module.apis.project_id
  suffix     = random_id.suffix.hex
  code       = "${path.root}/.."
}

module "apis" {
  source     = "./modules/apis"
  project_id = var.project_id
}

# Where source code is uploaded and turned into container images.
module "build" {
  source      = "./modules/build"
  project_id  = local.project_id
  region      = var.region
  name_prefix = var.name_prefix
  suffix      = local.suffix
}

# A3: the text files. force_destroy lets `destroy` delete it with files inside.
resource "google_storage_bucket" "input" {
  project                     = local.project_id
  name                        = "${var.project_id}-${var.name_prefix}-input-${local.suffix}"
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = true

  # Without this, deleted files are kept, and charged for, for 7 more days.
  soft_delete_policy {
    retention_duration_seconds = 0
  }
}

# A4: the Firestore cache.
module "database" {
  source     = "./modules/database"
  project_id = local.project_id
  region     = var.region
  name       = "${var.name_prefix}-cache-${local.suffix}"
}

# A5: the BigQuery dataset and its two tables.
module "warehouse" {
  source     = "./modules/warehouse"
  project_id = local.project_id
  region     = var.region
  dataset_id = "${replace(var.name_prefix, "-", "_")}_text_analytics"
  schema_dir = "${local.code}/A5_pipeline/schema"
}

# A2: the Text Analysis API. Public, like the one deployed by hand.
module "analyse" {
  source      = "./modules/function"
  project_id  = local.project_id
  region      = var.region
  name        = "${var.name_prefix}-analyse"
  description = "A2 and A4: text analysis API with a Firestore cache"
  source_dir  = "${local.code}/A2_api"
  entry_point = "analyse"

  timeout_seconds = 60
  max_instances   = 2 * var.max_parallel # room for two full batches at once
  environment     = { FIRESTORE_DATABASE = module.database.name }

  service_account_email = google_service_account.app["analyse"].email
  invokers              = { everyone = "allUsers" }
  build                 = module.build
}

# A5: the pipeline. Private, and never more than one run at a time.
module "etl" {
  source      = "./modules/function"
  project_id  = local.project_id
  region      = var.region
  name        = "${var.name_prefix}-etl"
  description = "A5: copies new results from Firestore to BigQuery"
  source_dir  = "${local.code}/A5_pipeline"
  entry_point = "etl"

  timeout_seconds = 120
  max_instances   = 1
  environment = {
    FIRESTORE_DATABASE = module.database.name
    BQ_DATASET         = module.warehouse.dataset_id
    BQ_LOCATION        = var.region
  }

  service_account_email = google_service_account.app["etl"].email
  invokers              = { scheduler = google_service_account.app["scheduler"].member }
  build                 = module.build
}

# A5: the hourly trigger, also used by the web app's "Run pipeline now" button.
module "scheduler" {
  source                = "./modules/scheduler"
  project_id            = local.project_id
  region                = var.region
  name                  = "${var.name_prefix}-etl-hourly"
  schedule              = var.schedule
  time_zone             = var.time_zone
  target_url            = module.etl.url
  service_account_email = google_service_account.app["scheduler"].email
}

# A3 and A5: the Flask web app with its Report page.
module "webapp" {
  source                = "./modules/webapp"
  project_id            = local.project_id
  region                = var.region
  name                  = "${var.name_prefix}-webapp"
  source_dir            = "${local.code}/webapp"
  service_account_email = google_service_account.app["webapp"].email
  build                 = module.build

  environment = {
    ANALYSE_URL        = module.analyse.url
    INPUT_BUCKET       = google_storage_bucket.input.name
    MAX_PARALLEL       = tostring(var.max_parallel)
    FIRESTORE_DATABASE = module.database.name
    BQ_DATASET         = module.warehouse.dataset_id
    BQ_LOCATION        = var.region
    SCHEDULER_JOB      = module.scheduler.job_name
  }
}
