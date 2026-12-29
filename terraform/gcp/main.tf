# =============================================================
#  GCP ROOT MAIN — Wires all GCP modules together
# =============================================================
#  Deployment order (resolved by Terraform dependency graph):
#    0. Project APIs       (enable required GCP services)
#    1. VPC                (network, subnet, NAT, PSA peering)
#    2. Firewall           (internal, LB health checks, IAP SSH)
#    3. Artifact Registry  (Docker repository for backend/frontend)
#    4. IAM                (GKE node SA + app Workload Identity SA)
#    5. GKE                (zonal GKE Standard cluster + node pool)
#    6. Cloud SQL          (private IP MySQL 8.0)
# =============================================================

locals {
  registry_location = var.artifact_registry_location != "" ? var.artifact_registry_location : var.region

  required_apis = toset([
    "compute.googleapis.com",
    "container.googleapis.com",
    "sqladmin.googleapis.com",
    "servicenetworking.googleapis.com",
    "artifactregistry.googleapis.com",
    "iam.googleapis.com",
    "cloudresourcemanager.googleapis.com",
    "logging.googleapis.com",
    "monitoring.googleapis.com",
  ])

  common_labels = {
    project     = var.project_name
    environment = var.environment
    managed_by  = "terraform"
  }
}

# -----------------------------------------------------------
# 0. ENABLE REQUIRED GCP APIS
# -----------------------------------------------------------
resource "google_project_service" "apis" {
  for_each = local.required_apis

  project            = var.project_id
  service            = each.value
  disable_on_destroy = false
}

# -----------------------------------------------------------
# 1. VPC MODULE — Network, Subnet, Cloud NAT, Private Service Access
# -----------------------------------------------------------
module "vpc" {
  source = "./modules/vpc"

  project_id        = var.project_id
  project_name      = var.project_name
  environment       = var.environment
  region            = var.region
  vpc_subnet_cidr   = var.vpc_subnet_cidr
  pods_cidr         = var.pods_cidr
  services_cidr     = var.services_cidr
  psa_prefix_length = var.psa_prefix_length

  depends_on = [google_project_service.apis]
}

# -----------------------------------------------------------
# 2. FIREWALL MODULE — Internal, Health Checks, IAP SSH
# -----------------------------------------------------------
module "firewall" {
  source = "./modules/firewall"

  project_id      = var.project_id
  project_name    = var.project_name
  environment     = var.environment
  network_name    = module.vpc.network_name
  vpc_subnet_cidr = var.vpc_subnet_cidr
  pods_cidr       = var.pods_cidr
  services_cidr   = var.services_cidr
}

# -----------------------------------------------------------
# 3. ARTIFACT REGISTRY MODULE — Docker repositories
# -----------------------------------------------------------
module "artifact_registry" {
  source = "./modules/artifact-registry"

  project_id   = var.project_id
  project_name = var.project_name
  environment  = var.environment
  location     = local.registry_location
  labels       = local.common_labels

  depends_on = [google_project_service.apis]
}

# -----------------------------------------------------------
# 4. IAM MODULE — GKE node SA + App Workload Identity SA
# -----------------------------------------------------------
module "iam" {
  source = "./modules/iam"

  project_id          = var.project_id
  project_name        = var.project_name
  environment         = var.environment
  k8s_namespace       = var.k8s_namespace
  k8s_service_account = var.k8s_service_account

  depends_on = [google_project_service.apis]
}

# -----------------------------------------------------------
# 5. GKE MODULE — Private-node GKE Standard cluster + node pool
# -----------------------------------------------------------
module "gke" {
  source = "./modules/gke"

  project_id          = var.project_id
  project_name        = var.project_name
  environment         = var.environment
  cluster_name        = var.cluster_name
  location            = var.zone
  release_channel     = var.release_channel
  network_id          = module.vpc.network_id
  subnet_id           = module.vpc.subnet_id
  pods_range_name     = module.vpc.pods_range_name
  services_range_name         = module.vpc.services_range_name
  node_sa_email               = module.iam.gke_node_service_account_email
  app_workload_identity_sa_id = module.iam.app_workload_identity_sa_id
  k8s_namespace               = var.k8s_namespace
  k8s_service_account         = var.k8s_service_account

  node_machine_type  = var.node_machine_type
  node_desired_count = var.node_desired_count
  node_min_count     = var.node_min_count
  node_max_count     = var.node_max_count
  node_disk_size_gb  = var.node_disk_size_gb
  node_disk_type     = var.node_disk_type
  use_spot_nodes     = var.use_spot_nodes
  labels             = local.common_labels

  depends_on = [
    module.vpc,
    module.firewall,
    module.iam,
  ]
}

# -----------------------------------------------------------
# 6. CLOUD SQL MODULE — Private IP MySQL 8.0
# -----------------------------------------------------------
module "cloudsql" {
  source = "./modules/cloudsql"

  project_id             = var.project_id
  project_name           = var.project_name
  environment            = var.environment
  region                 = var.region
  network_id             = module.vpc.network_id
  db_tier                = var.db_tier
  db_disk_size_gb        = var.db_disk_size_gb
  db_name                = var.db_name
  db_username            = var.db_username
  db_password            = var.db_password
  db_backup_enabled      = var.db_backup_enabled
  db_deletion_protection = var.db_deletion_protection
  labels                 = local.common_labels

  depends_on = [module.vpc]
}
