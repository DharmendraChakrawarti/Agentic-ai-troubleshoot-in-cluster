# =============================================================
#  GCP TERRAFORM PROVIDER & BACKEND CONFIGURATION
# =============================================================

terraform {
  required_version = ">= 1.5.0"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 5.0"
    }
  }

  # -----------------------------------------------------------
  # STATE BACKEND: GCS (Partial Config)
  # -----------------------------------------------------------
  # Uses partial backend configuration. Actual values (bucket,
  # prefix) are passed at 'terraform init' time via
  # -backend-config flags so no project-specific values are
  # committed to Git.
  #
  # For local dev, run:
  #   PROJECT_ID=$(gcloud config get-value project)
  #   terraform init \
  #     -backend-config="bucket=dcmusic-tf-state-${PROJECT_ID}" \
  #     -backend-config="prefix=dev/terraform"
  # -----------------------------------------------------------
  backend "gcs" {}
}

provider "google" {
  project = var.project_id
  region  = var.region
}
