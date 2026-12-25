# One HTTP Cloud Run function, built from a folder of Python code. Used twice:
# for `analyse` (A2) and for `etl` (A5).

terraform {
  required_providers {
    google  = { source = "hashicorp/google" }
    archive = { source = "hashicorp/archive" }
  }
}

# 1. Zip the folder. output_file_mode keeps the zip identical on any computer.
data "archive_file" "code" {
  type             = "zip"
  source_dir       = var.source_dir
  output_path      = "${path.root}/.build/${var.name}.zip"
  output_file_mode = "0644"
  excludes         = ["**/__pycache__/**", "**/*.pyc", "**/venv/**", "**/.venv/**", "schema/**", "*.sql"]
}

# 2. Upload it. The name holds a hash of the content, so a change in the code
#    gives a new object, which makes Terraform deploy the function again.
resource "google_storage_bucket_object" "code" {
  bucket = var.build.source_bucket
  name   = "${var.name}/${data.archive_file.code.output_md5}.zip"
  source = data.archive_file.code.output_path
}

# 3. Build and deploy it.
resource "google_cloudfunctions2_function" "this" {
  project     = var.project_id
  location    = var.region
  name        = var.name
  description = var.description

  build_config {
    runtime           = var.runtime
    entry_point       = var.entry_point
    docker_repository = var.build.repository_id
    service_account   = var.build.service_account

    source {
      storage_source {
        bucket = google_storage_bucket_object.code.bucket
        object = google_storage_bucket_object.code.name
      }
    }
  }

  service_config {
    available_memory      = var.memory
    timeout_seconds       = var.timeout_seconds
    max_instance_count    = var.max_instances
    environment_variables = var.environment
    service_account_email = var.service_account_email
  }
}

# 4. Decide who may call it. A 2nd gen function is a Cloud Run service with the
#    same name, so the permission goes on that service.
resource "google_cloud_run_v2_service_iam_member" "invoker" {
  for_each = var.invokers
  project  = var.project_id
  location = var.region
  name     = google_cloudfunctions2_function.this.name
  role     = "roles/run.invoker"
  member   = each.value
}

output "url" {
  value = google_cloudfunctions2_function.this.service_config[0].uri
}
