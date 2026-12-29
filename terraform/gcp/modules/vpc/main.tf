# =============================================================
#  GCP VPC MODULE — Network, Subnet, Cloud NAT & Private Service Access
# =============================================================

locals {
  name_prefix         = "${var.project_name}-${var.environment}"
  pods_range_name     = "${local.name_prefix}-pods"
  services_range_name = "${local.name_prefix}-services"
}

# --- Custom VPC (no auto-created subnets) ---
resource "google_compute_network" "main" {
  project                 = var.project_id
  name                    = "${local.name_prefix}-vpc"
  auto_create_subnetworks = false
  routing_mode            = "REGIONAL"
}

# --- Primary Subnet + Secondary Ranges for GKE Pods & Services ---
resource "google_compute_subnetwork" "gke" {
  project                  = var.project_id
  name                     = "${local.name_prefix}-gke-subnet"
  region                   = var.region
  network                  = google_compute_network.main.id
  ip_cidr_range            = var.vpc_subnet_cidr
  private_ip_google_access = true

  secondary_ip_range {
    range_name    = local.pods_range_name
    ip_cidr_range = var.pods_cidr
  }

  secondary_ip_range {
    range_name    = local.services_range_name
    ip_cidr_range = var.services_cidr
  }
}

# --- Cloud Router + Cloud NAT (outbound internet for private GKE nodes) ---
resource "google_compute_router" "main" {
  project = var.project_id
  name    = "${local.name_prefix}-router"
  region  = var.region
  network = google_compute_network.main.id
}

resource "google_compute_router_nat" "main" {
  project                            = var.project_id
  name                               = "${local.name_prefix}-nat"
  router                             = google_compute_router.main.name
  region                             = var.region
  nat_ip_allocate_option             = "AUTO_ONLY"
  source_subnetwork_ip_ranges_to_nat = "ALL_SUBNETWORKS_ALL_IP_RANGES"

  log_config {
    enable = true
    filter = "ERRORS_ONLY"
  }
}

# --- Private Service Access (for Cloud SQL private IP) ---
resource "google_compute_global_address" "private_ip_alloc" {
  project       = var.project_id
  name          = "${local.name_prefix}-psa-range"
  purpose       = "VPC_PEERING"
  address_type  = "INTERNAL"
  prefix_length = var.psa_prefix_length
  network       = google_compute_network.main.id
}

resource "google_service_networking_connection" "private_vpc_connection" {
  network                 = google_compute_network.main.id
  service                 = "servicenetworking.googleapis.com"
  reserved_peering_ranges = [google_compute_global_address.private_ip_alloc.name]
}
