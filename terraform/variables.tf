variable "project_id" {
  description = "The Google Cloud project to deploy into"
  type        = string
}

variable "region" {
  description = "Region for every resource, so that data never leaves it"
  type        = string
  default     = "europe-west2"
}

variable "name_prefix" {
  description = "Start of every resource name. It keeps this copy apart from the one deployed by hand in A2 to A5"
  type        = string
  default     = "tf"

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{0,10}[a-z0-9]$", var.name_prefix))
    error_message = "Use 2 to 12 lowercase letters, numbers or hyphens, starting with a letter."
  }
}

variable "schedule" {
  description = "When the A5 pipeline runs, in cron format"
  type        = string
  default     = "0 * * * *"
}

variable "time_zone" {
  description = "Time zone of the schedule"
  type        = string
  default     = "Europe/London"
}

variable "max_parallel" {
  description = "Most files the web app analyses at the same time (A3)"
  type        = number
  default     = 10
}
