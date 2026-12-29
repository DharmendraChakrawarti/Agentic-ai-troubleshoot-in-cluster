output "gke_node_service_account_email" {
  description = "Email of the GKE worker node service account"
  value       = google_service_account.gke_nodes.email
}

output "app_workload_identity_sa_id" {
  description = "Fully qualified resource ID of the app Workload Identity service account"
  value       = google_service_account.app_workload_identity.name
}

output "app_workload_identity_sa_email" {
  description = "Email of the app Workload Identity service account"
  value       = google_service_account.app_workload_identity.email
}
