output "network_id" {
  description = "Self link / ID of the VPC network"
  value       = google_compute_network.main.id
}

output "network_name" {
  description = "Name of the VPC network"
  value       = google_compute_network.main.name
}

output "subnet_id" {
  description = "ID of the GKE subnet"
  value       = google_compute_subnetwork.gke.id
}

output "subnet_name" {
  description = "Name of the GKE subnet"
  value       = google_compute_subnetwork.gke.name
}

output "pods_range_name" {
  description = "Secondary IP range name for GKE pods"
  value       = local.pods_range_name
}

output "services_range_name" {
  description = "Secondary IP range name for GKE services"
  value       = local.services_range_name
}

output "private_vpc_connection_id" {
  description = "Service Networking connection ID for Cloud SQL"
  value       = google_service_networking_connection.private_vpc_connection.id
}
