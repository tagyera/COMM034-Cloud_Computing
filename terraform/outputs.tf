output "webapp_url" {
  description = "Open this in the browser"
  value       = module.webapp.url
}

output "analyse_url" {
  description = "The A2 API, for curl"
  value       = module.analyse.url
}

output "etl_url" {
  description = "The private pipeline function"
  value       = module.etl.url
}

output "input_bucket" {
  value = google_storage_bucket.input.name
}

output "firestore_database" {
  value = module.database.name
}

output "bigquery_dataset" {
  value = module.warehouse.dataset_id
}

output "scheduler_job" {
  value = module.scheduler.job_name
}
