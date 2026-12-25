# Everything needed to turn source code into container images: a bucket for the
# code, a repository for the images, and the account that Cloud Build runs as.
# Keeping them here means `destroy` removes the images and zips as well.

terraform {
  required_providers {
    google = { source = "hashicorp/google" }
    time   = { source = "hashicorp/time" }
  }
}

variable "project_id" { type = string }
variable "region" { type = string }
variable "name_prefix" { type = string }
variable "suffix" { type = string }

resource "google_storage_bucket" "source" {
  project                     = var.project_id
  name                        = "${var.project_id}-${var.name_prefix}-source-${var.suffix}"
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = true

  soft_delete_policy {
    retention_duration_seconds = 0
  }
}

resource "google_artifact_registry_repository" "images" {
  project       = var.project_id
  location      = var.region
  repository_id = "${var.name_prefix}-images"
  format        = "DOCKER"
  description   = "Container images of the web app and the two functions"
}

resource "google_service_account" "build" {
  project      = var.project_id
  account_id   = "${var.name_prefix}-build"
  display_name = "Runs Cloud Build for this deployment"
}

# The three roles Google lists for a custom build account.
resource "google_project_iam_member" "build" {
  for_each = toset([
    "roles/artifactregistry.writer",
    "roles/logging.logWriter",
    "roles/storage.objectViewer",
  ])
  project = var.project_id
  role    = each.value
  member  = google_service_account.build.member
}

# New roles take a minute or so to reach every Google service. Without this
# pause the first build can fail with a permission error.
resource "time_sleep" "roles_ready" {
  depends_on      = [google_project_iam_member.build]
  create_duration = "90s"
}

output "source_bucket" {
  value = google_storage_bucket.source.name
}

output "repository_id" {
  description = "projects/.../repositories/..., the form Cloud Functions wants"
  value       = google_artifact_registry_repository.images.id
}

output "image_base" {
  description = "Start of an image address, the form docker wants"
  value       = "${var.region}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.images.repository_id}"
}

output "service_account" {
  description = "The build account, available only once its roles are ready"
  value       = google_service_account.build.name
  depends_on  = [time_sleep.roles_ready]
}
