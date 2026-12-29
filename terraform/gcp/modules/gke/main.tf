# =============================================================
#  GCP GKE MODULE — Private-Node Standard Cluster & Node Pool
# =============================================================
#  COST NOTES (asia-south1):
#    - Zonal GKE control plane: $0/mo (1 free zonal cluster/billing acct)
#    - e2-medium x2 nodes:      2 vCPU, 4 GiB RAM each
# =============================================================

resource "google_container_cluster" "main" {
  project  = var.project_id
  name     = var.cluster_name
  location = var.location

  # Remove default node pool so we can manage our own dedicated pool
  remove_default_node_pool = true
  initial_node_count       = 1

  # Allow terraform destroy in dev; set true for production clusters
  deletion_protection = false

  network    = var.network_id
  subnetwork = var.subnet_id

  networking_mode = "VPC_NATIVE"
  ip_allocation_policy {
    cluster_secondary_range_name  = var.pods_range_name
    services_secondary_range_name = var.services_range_name
  }

  private_cluster_config {
    enable_private_nodes    = true
    enable_private_endpoint = false # Allow kubectl from Jenkins/dev machines
    master_ipv4_cidr_block  = "172.16.0.0/28"
  }

  # For production, restrict API access with master_authorized_networks_config:
  # master_authorized_networks_config {
  #   cidr_blocks {
  #     cidr_block   = "YOUR_IP/32"
  #     display_name = "admin"
  #   }
  # }

  release_channel {
    channel = var.release_channel
  }

  workload_identity_config {
    workload_pool = "${var.project_id}.svc.id.goog"
  }

  addons_config {
    http_load_balancing {
      disabled = false
    }
    horizontal_pod_autoscaling {
      disabled = false
    }
  }

  logging_config {
    enable_components = ["SYSTEM_COMPONENTS", "WORKLOADS"]
  }

  monitoring_config {
    enable_components = ["SYSTEM_COMPONENTS"]
  }

  resource_labels = var.labels
}

# --- Dedicated Managed Node Pool ---
resource "google_container_node_pool" "general" {
  project  = var.project_id
  name     = "${var.cluster_name}-general"
  location = var.location
  cluster  = google_container_cluster.main.name

  initial_node_count = var.node_desired_count

  autoscaling {
    min_node_count = var.node_min_count
    max_node_count = var.node_max_count
  }

  management {
    auto_repair  = true
    auto_upgrade = true
  }

  node_config {
    machine_type    = var.node_machine_type
    disk_size_gb    = var.node_disk_size_gb
    disk_type       = var.node_disk_type
    spot            = var.use_spot_nodes
    service_account = var.node_sa_email
    oauth_scopes    = ["https://www.googleapis.com/auth/cloud-platform"]

    labels = merge(var.labels, {
      role = "general"
    })

    workload_metadata_config {
      mode = "GKE_METADATA"
    }

    shielded_instance_config {
      enable_secure_boot          = true
      enable_integrity_monitoring = true
    }

    metadata = {
      disable-legacy-endpoints = "true"
    }
  }

  lifecycle {
    ignore_changes = [initial_node_count]
  }
}

# --- Workload Identity binding (must run after GKE creates the pool) ---
resource "google_service_account_iam_member" "workload_identity" {
  service_account_id = var.app_workload_identity_sa_id
  role               = "roles/iam.workloadIdentityUser"
  member             = "serviceAccount:${var.project_id}.svc.id.goog[${var.k8s_namespace}/${var.k8s_service_account}]"

  depends_on = [google_container_cluster.main]
}
