# A5: the BigQuery dataset, with one table for each schema file. The files are
# the ones the A5 commands used, so the columns are written down only once.

terraform {
  required_providers {
    google = { source = "hashicorp/google" }
  }
}

variable "project_id" { type = string }
variable "region" { type = string }
variable "dataset_id" { type = string }

variable "schema_dir" {
  description = "Folder with one JSON schema per table. files.json makes the table `files`"
  type        = string
}

resource "google_bigquery_dataset" "warehouse" {
  project     = var.project_id
  dataset_id  = var.dataset_id
  location    = var.region
  description = "Analysis results copied from Firestore"

  # Lets `destroy` work when there is data (Lab 6). It also removes a staging
  # table, if a failed pipeline run ever left one.
  delete_contents_on_destroy = true
}

resource "google_bigquery_table" "this" {
  for_each   = fileset(var.schema_dir, "*.json")
  project    = var.project_id
  dataset_id = google_bigquery_dataset.warehouse.dataset_id
  table_id   = trimsuffix(each.value, ".json")
  schema     = file("${var.schema_dir}/${each.value}")

  deletion_protection = false
}

output "dataset_id" {
  value = google_bigquery_dataset.warehouse.dataset_id

  # Whoever uses the dataset also needs the tables to exist.
  depends_on = [google_bigquery_table.this]
}
