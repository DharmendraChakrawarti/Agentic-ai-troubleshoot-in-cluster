#!/usr/bin/env bash
# ==============================================================
#  scripts/pre-destroy-cleanup-gcp.sh — Safe GCP Teardown Cleanup
# ==============================================================
#  Removes Kubernetes LoadBalancer Services, Ingresses, and ArgoCD
#  apps BEFORE 'terraform destroy' so GKE-created forwarding rules,
#  target pools, and backend services don't block VPC deletion.
# ==============================================================
set -euo pipefail

PROJECT_ID="${GCP_PROJECT_ID:-$(gcloud config get-value project 2>/dev/null || true)}"
REGION="${GCP_REGION:-asia-south1}"
ZONE="${GCP_ZONE:-asia-south1-a}"
CLUSTER_NAME="${GKE_CLUSTER_NAME:-dcmusic-gke}"
PROJECT_NAME="${PROJECT_NAME:-dcmusic}"

echo "🧹 ====================================================="
echo "🧹  Starting Pre-Destroy Cleanup for GKE ${CLUSTER_NAME}"
echo "🧹 ====================================================="

if [ -z "${PROJECT_ID}" ] || [ "${PROJECT_ID}" = "(unset)" ]; then
    echo "⚠️  GCP_PROJECT_ID not set and no active gcloud project. Skipping cleanup."
    exit 0
fi

# 1. Delete Kubernetes LoadBalancers, Ingresses, and ArgoCD apps if cluster exists
if gcloud container clusters describe "${CLUSTER_NAME}" --zone="${ZONE}" --project="${PROJECT_ID}" >/dev/null 2>&1; then
    echo "🔧 Found active GKE cluster: ${CLUSTER_NAME} (${ZONE})"
    gcloud container clusters get-credentials "${CLUSTER_NAME}" --zone="${ZONE}" --project="${PROJECT_ID}" >/dev/null 2>&1 || true

    echo "🗑️  Deleting ArgoCD apps, Ingresses, and Services (releases GCP LBs)..."
    kubectl delete application -n argocd --all --timeout=60s 2>/dev/null || true
    kubectl delete ingress -n "${PROJECT_NAME}" --all --timeout=60s 2>/dev/null || true
    kubectl delete svc -n "${PROJECT_NAME}" --all --timeout=60s 2>/dev/null || true
    kubectl delete svc -n monitoring --all --timeout=60s 2>/dev/null || true
    kubectl delete svc -n argocd --all --timeout=60s 2>/dev/null || true

    echo "⏳ Waiting 45s for GCP to delete forwarding rules and firewall rules..."
    sleep 45
else
    echo "ℹ️  Cluster ${CLUSTER_NAME} not found or already deleted. Skipping kubectl cleanup."
fi

# 2. Check for lingering forwarding rules created by GKE Services on this VPC
VPC_NAME="${PROJECT_NAME}-${ENVIRONMENT:-dev}-vpc"
echo "🔍 Checking for lingering forwarding rules referencing ${VPC_NAME}..."
FR_NAMES=$(gcloud compute forwarding-rules list \
    --project="${PROJECT_ID}" \
    --regions="${REGION}" \
    --format="value(name,network)" 2>/dev/null | grep "${VPC_NAME}" | awk '{print $1}' || true)

if [ -n "${FR_NAMES}" ]; then
    for fr in ${FR_NAMES}; do
        echo "   Deleting forwarding rule: ${fr}"
        gcloud compute forwarding-rules delete "${fr}" \
            --region="${REGION}" \
            --project="${PROJECT_ID}" \
            --quiet 2>/dev/null || true
    done
    sleep 10
else
    echo "✅ No lingering regional forwarding rules found."
fi

# 3. Check for GKE auto-created firewall rules referencing this VPC (k8s-fw-*)
echo "🔍 Checking for lingering k8s-fw-* firewall rules on ${VPC_NAME}..."
FW_NAMES=$(gcloud compute firewall-rules list \
    --project="${PROJECT_ID}" \
    --filter="network~/${VPC_NAME}$ AND name~^k8s-" \
    --format="value(name)" 2>/dev/null || true)

if [ -n "${FW_NAMES}" ]; then
    for fw in ${FW_NAMES}; do
        echo "   Deleting GKE firewall rule: ${fw}"
        gcloud compute firewall-rules delete "${fw}" \
            --project="${PROJECT_ID}" \
            --quiet 2>/dev/null || true
    done
else
    echo "✅ No lingering k8s-* firewall rules found."
fi

echo ""
echo "✅ ====================================================="
echo "✅  GCP pre-destroy cleanup complete!"
echo "✅  Safe to run Jenkinsfile.infra.delete.gcp or terraform destroy"
echo "✅ ====================================================="
