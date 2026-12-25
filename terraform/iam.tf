# Who is allowed to do what. In A2 to A5 one default service account had every
# role. Here each part has its own account with only the roles it needs.

locals {
  accounts = {
    analyse   = "Runs the text analysis API"
    etl       = "Runs the Firestore to BigQuery pipeline"
    webapp    = "Runs the Flask web app"
    scheduler = "Lets Cloud Scheduler call the pipeline"
  }

  # Roles that Google only offers for the whole project.
  project_roles = {
    analyse_firestore = { account = "analyse", role = "roles/datastore.user" }
    etl_firestore     = { account = "etl", role = "roles/datastore.viewer" }
    etl_queries       = { account = "etl", role = "roles/bigquery.jobUser" }
    webapp_firestore  = { account = "webapp", role = "roles/datastore.viewer" }
    webapp_queries    = { account = "webapp", role = "roles/bigquery.jobUser" }
    webapp_scheduler  = { account = "webapp", role = "roles/cloudscheduler.jobRunner" }
  }

  # Roles on the input bucket only.
  bucket_roles = {
    analyse = "roles/storage.objectViewer"
    webapp  = "roles/storage.objectUser"
  }

  # Roles on the BigQuery dataset only.
  dataset_roles = {
    etl    = "roles/bigquery.dataEditor"
    webapp = "roles/bigquery.dataViewer"
  }
}

resource "google_service_account" "app" {
  for_each     = local.accounts
  project      = local.project_id
  account_id   = "${var.name_prefix}-${each.key}"
  display_name = each.value
}

resource "google_project_iam_member" "app" {
  for_each = local.project_roles
  project  = local.project_id
  role     = each.value.role
  member   = google_service_account.app[each.value.account].member
}

resource "google_storage_bucket_iam_member" "input" {
  for_each = local.bucket_roles
  bucket   = google_storage_bucket.input.name
  role     = each.value
  member   = google_service_account.app[each.key].member
}

resource "google_bigquery_dataset_iam_member" "warehouse" {
  for_each   = local.dataset_roles
  project    = local.project_id
  dataset_id = module.warehouse.dataset_id
  role       = each.value
  member     = google_service_account.app[each.key].member
}
