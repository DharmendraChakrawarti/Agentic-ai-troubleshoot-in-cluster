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

variable "cluster_name" {
  description = "Name of the GKE cluster"
  type        = string
}

variable "location" {
  description = "GCP zone (for zonal cluster) or region (for regional cluster)"
  type        = string
}

variable "release_channel" {
  description = "GKE release channel (RAPID, REGULAR, STABLE)"
  type        = string
  default     = "REGULAR"
}

variable "network_id" {
  description = "VPC network ID"
  type        = string
}

variable "subnet_id" {
  description = "GKE subnet ID"
  type        = string
}

variable "pods_range_name" {
  description = "Secondary range name for pods"
  type        = string
}

variable "services_range_name" {
  description = "Secondary range name for services"
  type        = string
}

variable "node_sa_email" {
  description = "Service account email for GKE worker nodes"
  type        = string
}

variable "app_workload_identity_sa_id" {
  description = "Resource ID of the app Workload Identity service account"
  type        = string
}

variable "k8s_namespace" {
  description = "Kubernetes namespace for Workload Identity binding"
  type        = string
  default     = "dcmusic"
}

variable "k8s_service_account" {
  description = "Kubernetes ServiceAccount name for Workload Identity binding"
  type        = string
  default     = "dcmusic-sa"
}

variable "node_machine_type" {
  description = "GCE machine type for worker nodes"
  type        = string
}

variable "node_desired_count" {
  description = "Initial desired node count"
  type        = number
}

variable "node_min_count" {
  description = "Minimum node count for autoscaling"
  type        = number
}

variable "node_max_count" {
  description = "Maximum node count for autoscaling"
  type        = number
}

variable "node_disk_size_gb" {
  description = "Boot disk size in GB per node"
  type        = number
}

variable "node_disk_type" {
  description = "Boot disk type per node"
  type        = string
}

variable "use_spot_nodes" {
  description = "Use Spot VMs for worker nodes"
  type        = bool
  default     = false
}

variable "labels" {
  description = "Resource labels"
  type        = map(string)
  default     = {}
}
