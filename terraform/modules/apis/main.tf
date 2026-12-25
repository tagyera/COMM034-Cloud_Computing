# Turns on the Google Cloud APIs. The same as `gcloud services enable`.

terraform {
  required_providers {
    google = { source = "hashicorp/google" }
    time   = { source = "hashicorp/time" }
  }
}

variable "project_id" {
  type = string
}

resource "google_project_service" "this" {
  for_each = toset([
    "artifactregistry.googleapis.com",
    "bigquery.googleapis.com",
    "cloudbuild.googleapis.com",
    "cloudfunctions.googleapis.com",
    "cloudresourcemanager.googleapis.com",
    "cloudscheduler.googleapis.com",
    "firestore.googleapis.com",
    "iam.googleapis.com",
    "run.googleapis.com",
    "storage.googleapis.com",
  ])
  project = var.project_id
  service = each.value

  # `destroy` leaves the APIs on. Turning them off would break everything else
  # in the project, including the system deployed by hand.
  disable_on_destroy = false
}

# A new API is not usable the moment it is switched on.
resource "time_sleep" "ready" {
  depends_on      = [google_project_service.this]
  create_duration = "30s"
}

output "project_id" {
  description = "The project ID, available only once the APIs are ready"
  value       = var.project_id
  depends_on  = [time_sleep.ready]
}
