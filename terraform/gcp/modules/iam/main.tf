# =============================================================
#  GCP IAM MODULE — GKE Node SA & App Workload Identity SA
# =============================================================
#  NOTE: The Workload Identity binding to the Kubernetes SA is
#  created inside the GKE module so the '<project>.svc.id.goog'
#  pool is guaranteed to exist before the IAM policy is applied.
# =============================================================

locals {
  name_prefix = "${var.project_name}-${var.environment}"

  node_roles = toset([
    "roles/logging.logWriter",
    "roles/monitoring.metricWriter",
    "roles/monitoring.viewer",
    "roles/stackdriver.resourceMetadata.writer",
    "roles/artifactregistry.reader",
  ])
}

# --- Dedicated Service Account for GKE Worker Nodes ---
resource "google_service_account" "gke_nodes" {
  project      = var.project_id
  account_id   = "${local.name_prefix}-gke-node"
  display_name = "GKE Worker Nodes (${local.name_prefix})"
}

resource "google_project_iam_member" "gke_nodes_roles" {
  for_each = local.node_roles

  project = var.project_id
  role    = each.value
  member  = "serviceAccount:${google_service_account.gke_nodes.email}"
}

# --- Dedicated Service Account for Application Pods (Workload Identity) ---
resource "google_service_account" "app_workload_identity" {
  project      = var.project_id
  account_id   = "${local.name_prefix}-app-sa"
  display_name = "DC Music App Workload Identity (${local.name_prefix})"
}
