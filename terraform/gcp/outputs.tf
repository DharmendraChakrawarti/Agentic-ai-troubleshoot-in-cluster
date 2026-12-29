# =============================================================
#  GCP ROOT OUTPUTS — Key values printed after terraform apply
# =============================================================

# -------------------------------------------------------
# VPC
# -------------------------------------------------------
output "vpc_id" {
  description = "ID of the GCP VPC network"
  value       = module.vpc.network_id
}

output "vpc_name" {
  description = "Name of the GCP VPC network"
  value       = module.vpc.network_name
}

output "subnet_name" {
  description = "Name of the GKE node subnet"
  value       = module.vpc.subnet_name
}

# -------------------------------------------------------
# GKE Cluster
# -------------------------------------------------------
output "gke_cluster_name" {
  description = "Name of the GKE cluster"
  value       = module.gke.cluster_name
}

output "gke_cluster_location" {
  description = "Zone/location of the GKE cluster"
  value       = module.gke.cluster_location
}

output "gke_cluster_endpoint" {
  description = "GKE control plane API endpoint"
  value       = module.gke.cluster_endpoint
  sensitive   = true
}

output "kubeconfig_update_command" {
  description = "Run this command to configure kubectl for the GKE cluster"
  value       = "gcloud container clusters get-credentials ${module.gke.cluster_name} --zone ${var.zone} --project ${var.project_id}"
}

# -------------------------------------------------------
# Artifact Registry
# -------------------------------------------------------
output "artifact_registry_url" {
  description = "Artifact Registry Docker repository base URL"
  value       = module.artifact_registry.repository_url
}

output "backend_image_repository" {
  description = "Full image repository path for backend"
  value       = "${module.artifact_registry.repository_url}/${var.project_name}-backend"
}

output "frontend_image_repository" {
  description = "Full image repository path for frontend"
  value       = "${module.artifact_registry.repository_url}/${var.project_name}-frontend"
}

# -------------------------------------------------------
# Cloud SQL
# -------------------------------------------------------
output "cloudsql_instance_name" {
  description = "Cloud SQL instance name"
  value       = module.cloudsql.instance_name
}

output "cloudsql_connection_name" {
  description = "Cloud SQL connection name (for Cloud SQL Auth Proxy)"
  value       = module.cloudsql.connection_name
}

output "cloudsql_private_ip" {
  description = "Private IP address of the Cloud SQL MySQL instance"
  value       = module.cloudsql.private_ip_address
}

# -------------------------------------------------------
# IAM
# -------------------------------------------------------
output "gke_node_service_account_email" {
  description = "Service account email used by GKE worker nodes"
  value       = module.iam.gke_node_service_account_email
}

output "app_workload_identity_sa_email" {
  description = "GCP service account email bound to Kubernetes SA via Workload Identity"
  value       = module.iam.app_workload_identity_sa_email
}
