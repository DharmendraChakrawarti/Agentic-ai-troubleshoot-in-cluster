# =============================================================
#  GCP FIREWALL MODULE — Internal, Health Checks & IAP SSH
# =============================================================

locals {
  name_prefix = "${var.project_name}-${var.environment}"
}

# --- Allow internal communication across nodes, pods, and services ---
resource "google_compute_firewall" "allow_internal" {
  project = var.project_id
  name    = "${local.name_prefix}-allow-internal"
  network = var.network_name

  allow {
    protocol = "tcp"
  }
  allow {
    protocol = "udp"
  }
  allow {
    protocol = "icmp"
  }

  source_ranges = [
    var.vpc_subnet_cidr,
    var.pods_cidr,
    var.services_cidr,
  ]
}

# --- Allow Google Cloud Load Balancer & Health Check probes ---
resource "google_compute_firewall" "allow_health_checks" {
  project = var.project_id
  name    = "${local.name_prefix}-allow-health-checks"
  network = var.network_name

  allow {
    protocol = "tcp"
    ports    = ["80", "443", "8080", "30000-32767"]
  }

  source_ranges = [
    "130.211.0.0/22",
    "35.191.0.0/16",
  ]
}

# --- Allow SSH via Identity-Aware Proxy (IAP) only (no public SSH) ---
resource "google_compute_firewall" "allow_iap_ssh" {
  project = var.project_id
  name    = "${local.name_prefix}-allow-iap-ssh"
  network = var.network_name

  allow {
    protocol = "tcp"
    ports    = ["22"]
  }

  source_ranges = ["35.235.240.0/20"]
}
