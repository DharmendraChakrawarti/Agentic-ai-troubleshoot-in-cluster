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

variable "vpc_subnet_cidr" {
  description = "Primary CIDR for GKE node subnet"
  type        = string
}

variable "pods_cidr" {
  description = "Secondary CIDR for GKE pods"
  type        = string
}

variable "services_cidr" {
  description = "Secondary CIDR for GKE services"
  type        = string
}

variable "psa_prefix_length" {
  description = "Prefix length for Private Service Access reserved range"
  type        = number
  default     = 20
}
