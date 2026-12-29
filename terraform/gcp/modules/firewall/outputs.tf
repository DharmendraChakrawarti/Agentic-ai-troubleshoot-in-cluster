output "internal_firewall_name" {
  description = "Name of the internal allow firewall rule"
  value       = google_compute_firewall.allow_internal.name
}

output "health_check_firewall_name" {
  description = "Name of the Google health check firewall rule"
  value       = google_compute_firewall.allow_health_checks.name
}

output "iap_ssh_firewall_name" {
  description = "Name of the IAP SSH firewall rule"
  value       = google_compute_firewall.allow_iap_ssh.name
}
