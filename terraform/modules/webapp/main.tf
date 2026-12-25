# A3: the Flask web app as a Cloud Run service. This replaces
# `gcloud run deploy --source .`, which built the image and deployed it.

terraform {
  required_providers {
    google = { source = "hashicorp/google" }
  }
}

locals {
  files = [
    for f in sort(fileset(var.source_dir, "**")) : f
    if !can(regex("(^|/)(__pycache__|venv|\\.venv)/", f))
  ]
  # A hash of all the files is the image's tag, so new code means a new image.
  tag   = substr(sha256(join("", [for f in local.files : "${f}${filesha256("${var.source_dir}/${f}")}"])), 0, 12)
  image = "${var.build.image_base}/${var.name}:${local.tag}"
}

# Terraform has no resource that builds an image, so this runs one gcloud
# command, and runs it again only when the image address changes.
resource "terraform_data" "image" {
  triggers_replace = local.image

  provisioner "local-exec" {
    command = join(" ", [
      "gcloud builds submit '${var.source_dir}' --quiet",
      "--project=${var.project_id} --region=${var.region}",
      "--config='${path.module}/cloudbuild.yaml'",
      "--substitutions=_IMAGE=${local.image}",
      "--service-account=${var.build.service_account}",
      "--gcs-source-staging-dir=gs://${var.build.source_bucket}/${var.name}",
    ])
  }
}

resource "google_cloud_run_v2_service" "this" {
  project             = var.project_id
  location            = var.region
  name                = var.name
  deletion_protection = false
  depends_on          = [terraform_data.image]

  template {
    service_account = var.service_account_email
    timeout         = "300s"

    scaling {
      max_instance_count = 3
    }

    containers {
      image = local.image

      resources {
        limits = {
          cpu    = "1"
          memory = "512Mi"
        }
      }

      dynamic "env" {
        for_each = var.environment
        content {
          name  = env.key
          value = env.value
        }
      }
    }
  }
}

# Open to everyone, like --allow-unauthenticated (Lab 6, step 30).
resource "google_cloud_run_v2_service_iam_member" "public" {
  project  = var.project_id
  location = var.region
  name     = google_cloud_run_v2_service.this.name
  role     = "roles/run.invoker"
  member   = "allUsers"
}

output "url" {
  value = google_cloud_run_v2_service.this.uri
}
