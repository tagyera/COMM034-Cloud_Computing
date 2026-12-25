variable "project_id" { type = string }
variable "region" { type = string }
variable "name" { type = string }

variable "source_dir" {
  description = "Folder with the Dockerfile"
  type        = string
}

variable "environment" {
  description = "Environment variables for the code"
  type        = map(string)
}

variable "service_account_email" {
  description = "Account the web app runs as"
  type        = string
}

variable "build" {
  description = "The outputs of the build module"
  type = object({
    source_bucket   = string
    image_base      = string
    service_account = string
  })
}
