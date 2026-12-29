#!/usr/bin/env bash
# ==============================================================
#  SETUP GCP REMOTE STATE BACKEND — Run ONCE before terraform init
# ==============================================================
#  Automatically:
#    1. Detects your active GCP Project ID (or uses GCP_PROJECT_ID env var)
#    2. Creates a versioned, uniform-access GCS bucket for Terraform state
#    3. Prints the exact 'terraform init' command
#
#  Usage:
#    cd terraform/gcp
#    chmod +x setup-remote-state.sh
#    ./setup-remote-state.sh
# ==============================================================

set -euo pipefail

GCP_REGION="${GCP_REGION:-asia-south1}"
PROJECT_NAME="${PROJECT_NAME:-dcmusic}"
PROJECT_ID="${GCP_PROJECT_ID:-$(gcloud config get-value project 2>/dev/null || true)}"

if [ -z "${PROJECT_ID}" ] || [ "${PROJECT_ID}" = "(unset)" ]; then
    echo "❌ Failed to detect GCP Project ID."
    echo "   Set GCP_PROJECT_ID or run: gcloud config set project YOUR_PROJECT_ID"
    exit 1
fi

BUCKET_NAME="${PROJECT_NAME}-tf-state-${PROJECT_ID}"

echo "============================================"
echo "  Setting up GCP Terraform Remote State"
echo "============================================"
echo "  GCP Project:    ${PROJECT_ID}"
echo "  Region:         ${GCP_REGION}"
echo "  GCS Bucket:     gs://${BUCKET_NAME}"
echo "  Locking:        Native GCS object generation"
echo "============================================"

echo ""
echo "📦 Checking GCS bucket: gs://${BUCKET_NAME}..."
if gcloud storage buckets describe "gs://${BUCKET_NAME}" --project="${PROJECT_ID}" >/dev/null 2>&1; then
    echo "   ✅ Bucket already exists, skipping creation."
else
    echo "   Creating GCS bucket..."
    gcloud storage buckets create "gs://${BUCKET_NAME}" \
        --project="${PROJECT_ID}" \
        --location="${GCP_REGION}" \
        --uniform-bucket-level-access \
        --public-access-prevention

    gcloud storage buckets update "gs://${BUCKET_NAME}" \
        --versioning

    echo "   ✅ GCS bucket created (versioned + private + uniform access)!"
fi

echo ""
echo "============================================"
echo "  ✅ Remote State Setup Complete!"
echo "============================================"
echo ""
echo "  Run this command to initialize Terraform:"
echo ""
echo "  terraform init \\"
echo "    -backend-config=\"bucket=${BUCKET_NAME}\" \\"
echo "    -backend-config=\"prefix=dev/terraform\""
echo ""
echo "============================================"
