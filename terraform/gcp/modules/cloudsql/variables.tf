variable "project_id" {
  description = "GCP Project ID"
  type        = string
}

variable "project_name" {
  description = "Project name prefix"
  type        = string
}

variable "environment" {
  description = "Environment name"
  type        = string
}

variable "region" {
  description = "GCP region"
  type        = string
}

variable "network_id" {
  description = "VPC network ID for Private Service Access"
  type        = string
}

variable "db_tier" {
  description = "Cloud SQL machine tier"
  type        = string
}

variable "db_disk_size_gb" {
  description = "Initial SSD disk size in GB"
  type        = number
}

variable "db_name" {
  description = "MySQL database name"
  type        = string
}

variable "db_username" {
  description = "MySQL user name"
  type        = string
}

variable "db_password" {
  description = "MySQL user password"
  type        = string
  sensitive   = true
}

variable "db_backup_enabled" {
  description = "Enable automated daily backups and binary logging"
  type        = bool
  default     = true
}

variable "db_deletion_protection" {
  description = "Enable deletion protection"
  type        = bool
  default     = false
}

variable "labels" {
  description = "Resource labels"
  type        = map(string)
  default     = {}
}
