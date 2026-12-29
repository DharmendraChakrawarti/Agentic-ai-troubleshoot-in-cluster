# =============================================================
#  GCP ROOT VARIABLES — Configurable inputs for DC Music on GKE
# =============================================================

variable "project_id" {
  description = "GCP Project ID where resources will be created"
  type        = string
}

variable "region" {
  description = "GCP Region to deploy regional resources"
  type        = string
  default     = "asia-south1" # Mumbai
}

variable "zone" {
  description = "GCP Zone for zonal GKE cluster (1 free zonal control plane per billing account)"
  type        = string
  default     = "asia-south1-a"
}

variable "project_name" {
  description = "Name prefix for all resources"
  type        = string
  default     = "dcmusic"
}

variable "environment" {
  description = "Environment name (dev, staging, prod)"
  type        = string
  default     = "dev"
}

# -------------------------------------------------------
# VPC & Networking Configuration
# -------------------------------------------------------
variable "vpc_subnet_cidr" {
  description = "Primary CIDR block for the GKE node subnet"
  type        = string
  default     = "10.1.10.0/24"
}

variable "pods_cidr" {
  description = "Secondary CIDR block for GKE pods"
  type        = string
  default     = "10.2.0.0/16"
}

variable "services_cidr" {
  description = "Secondary CIDR block for GKE services"
  type        = string
  default     = "10.3.0.0/20"
}

variable "psa_prefix_length" {
  description = "Prefix length for Private Service Access IP range (Cloud SQL private IP)"
  type        = number
  default     = 20
}

# -------------------------------------------------------
# GKE Configuration
# -------------------------------------------------------
variable "cluster_name" {
  description = "Name of the GKE cluster"
  type        = string
  default     = "dcmusic-gke"
}

variable "release_channel" {
  description = "GKE release channel (RAPID, REGULAR, STABLE)"
  type        = string
  default     = "REGULAR"
}

variable "node_machine_type" {
  description = "GCE machine type for GKE worker nodes (e2-medium: 2 vCPU, 4 GiB RAM)"
  type        = string
  default     = "e2-medium"
}

variable "node_desired_count" {
  description = "Initial desired number of GKE worker nodes"
  type        = number
  default     = 2
}

variable "node_min_count" {
  description = "Minimum number of GKE worker nodes for autoscaler"
  type        = number
  default     = 1
}

variable "node_max_count" {
  description = "Maximum number of GKE worker nodes for autoscaler"
  type        = number
  default     = 3
}

variable "node_disk_size_gb" {
  description = "Boot disk size in GB for each GKE worker node"
  type        = number
  default     = 30
}

variable "node_disk_type" {
  description = "Boot disk type for GKE worker nodes (pd-standard, pd-balanced, pd-ssd)"
  type        = string
  default     = "pd-standard"
}

variable "use_spot_nodes" {
  description = "Use Spot VMs for worker nodes (cheaper for dev, preemptible)"
  type        = bool
  default     = false
}

# -------------------------------------------------------
# Artifact Registry Configuration
# -------------------------------------------------------
variable "artifact_registry_location" {
  description = "Artifact Registry location (defaults to var.region if empty)"
  type        = string
  default     = ""
}

# -------------------------------------------------------
# Cloud SQL (MySQL 8.0) Configuration
# -------------------------------------------------------
variable "db_tier" {
  description = "Cloud SQL machine tier (db-f1-micro = lowest cost for dev)"
  type        = string
  default     = "db-f1-micro"
}

variable "db_disk_size_gb" {
  description = "Initial disk size in GB for Cloud SQL"
  type        = number
  default     = 10
}

variable "db_name" {
  description = "Name of the MySQL database"
  type        = string
  default     = "dcmusic_db"
}

variable "db_username" {
  description = "Application/master username for Cloud SQL MySQL"
  type        = string
  default     = "admin"
}

variable "db_password" {
  description = "Password for Cloud SQL MySQL user (pass via TF_VAR_db_password or -var, never commit)"
  type        = string
  sensitive   = true
}

variable "db_backup_enabled" {
  description = "Enable automated daily backups for Cloud SQL"
  type        = bool
  default     = true
}

variable "db_deletion_protection" {
  description = "Prevent accidental deletion of the Cloud SQL instance (set true in prod)"
  type        = bool
  default     = false
}

# -------------------------------------------------------
# Kubernetes Workload Identity Configuration
# -------------------------------------------------------
variable "k8s_namespace" {
  description = "Kubernetes namespace running DC Music workloads"
  type        = string
  default     = "dcmusic"
}

variable "k8s_service_account" {
  description = "Kubernetes ServiceAccount name bound via Workload Identity"
  type        = string
  default     = "dcmusic-sa"
}
