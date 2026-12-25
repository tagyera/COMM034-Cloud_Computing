variable "project_id" { type = string }
variable "region" { type = string }
variable "name" { type = string }
variable "description" { type = string }

variable "source_dir" {
  description = "Folder with main.py and requirements.txt"
  type        = string
}

variable "entry_point" {
  description = "Name of the Python function that handles a request"
  type        = string
}

variable "runtime" {
  type    = string
  default = "python313"
}

variable "memory" {
  type    = string
  default = "512Mi"
}

variable "timeout_seconds" { type = number }
variable "max_instances" { type = number }

variable "environment" {
  description = "Environment variables for the code"
  type        = map(string)
}

variable "service_account_email" {
  description = "Account the function runs as"
  type        = string
}

variable "invokers" {
  description = "Who may call the function, as label = member"
  type        = map(string)
}

variable "build" {
  description = "The outputs of the build module"
  type = object({
    source_bucket   = string
    repository_id   = string
    service_account = string
  })
}
