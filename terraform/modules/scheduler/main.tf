# A5: calls a private function on a schedule, with a signed token.

terraform {
  required_providers {
    google = { source = "hashicorp/google" }
  }
}

variable "project_id" { type = string }
variable "region" { type = string }
variable "name" { type = string }
variable "schedule" { type = string }
variable "time_zone" { type = string }
variable "target_url" { type = string }

variable "service_account_email" {
  description = "Account that signs the token. It needs the invoker role on the target"
  type        = string
}

resource "google_cloud_scheduler_job" "this" {
  project          = var.project_id
  region           = var.region
  name             = var.name
  schedule         = var.schedule
  time_zone        = var.time_zone
  attempt_deadline = "180s"

  retry_config {
    retry_count = 3
  }

  http_target {
    http_method = "POST"
    uri         = var.target_url

    oidc_token {
      service_account_email = var.service_account_email
      audience              = var.target_url
    }
  }
}

output "job_name" {
  value = google_cloud_scheduler_job.this.name
}
