# A4: a Firestore database for the cache. Its collection `analyses` appears by
# itself when the first result is saved, so it is not created here.

terraform {
  required_providers {
    google = { source = "hashicorp/google" }
  }
}

variable "project_id" { type = string }
variable "region" { type = string }
variable "name" { type = string }

resource "google_firestore_database" "cache" {
  project     = var.project_id
  name        = var.name
  location_id = var.region
  type        = "FIRESTORE_NATIVE"

  # The default is ABANDON, which would leave the database behind on `destroy`.
  deletion_policy         = "DELETE"
  delete_protection_state = "DELETE_PROTECTION_DISABLED"
}

# Nothing searches inside `results`, so it needs no index. The empty block is
# the same as `gcloud firestore indexes fields update --disable-indexes`.
resource "google_firestore_field" "results" {
  project    = var.project_id
  database   = google_firestore_database.cache.name
  collection = "analyses"
  field      = "results"

  index_config {}
}

output "name" {
  value = google_firestore_database.cache.name
}
