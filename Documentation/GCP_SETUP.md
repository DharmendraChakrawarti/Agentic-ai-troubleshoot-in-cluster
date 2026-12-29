# DC Music — GCP Deployment Guide (GKE + Cloud SQL + Artifact Registry)

Deploy **DC Music** cleanly on **Google Cloud Platform** using Terraform, GKE Standard, private-IP Cloud SQL (MySQL 8.0), Artifact Registry, ArgoCD GitOps, and the Prometheus + Alertmanager + Loki + Promtail + Grafana stack.

---

## Architecture Overview

| Component | GCP Service | Terraform Module |
| :--- | :--- | :--- |
| **Terraform State** | GCS Bucket (versioned, private) | `terraform/gcp/setup-remote-state.sh` |
| **Networking** | Custom VPC + GKE Subnet (secondary Pod/Svc ranges) + Cloud Router/NAT + PSA | `terraform/gcp/modules/vpc` |
| **Security** | VPC Firewall Rules (internal, LB health checks, IAP SSH) | `terraform/gcp/modules/firewall` |
| **Container Registry** | Artifact Registry (Docker) | `terraform/gcp/modules/artifact-registry` |
| **Identity** | Dedicated GKE Node SA + Workload Identity SA | `terraform/gcp/modules/iam` |
| **Kubernetes** | Zonal GKE Standard (private nodes, autoscaling) | `terraform/gcp/modules/gke` |
| **Database** | Cloud SQL MySQL 8.0 (private IP only) | `terraform/gcp/modules/cloudsql` |
| **Spring Profile** | `SPRING_PROFILES_ACTIVE=gcp` | `backend/src/main/resources/application-gcp.properties` |
| **Helm Values** | `values-gcp-dev.yaml` / `values-gcp-prod.yaml` | `helm/dcmusic/` |
| **GitOps Apps** | `dcmusic-gcp-dev.yaml` / `dcmusic-gcp-prod.yaml` | `gitops/apps/` |

---

## Prerequisites

Install these tools on your local machine or Jenkins agent:
- `gcloud` CLI (+ `gke-gcloud-auth-plugin`)
- `terraform >= 1.5.0`
- `kubectl`
- `helm v3`
- `docker`
- `python3`

Authenticate to GCP and select your project:

```bash
gcloud auth login
gcloud auth application-default login
gcloud config set project YOUR_GCP_PROJECT_ID
export GCP_PROJECT_ID="YOUR_GCP_PROJECT_ID"
```

Ensure billing is enabled on the GCP project.

---

## Option A: Manual CLI Deployment

### 1. Create the GCS Remote State Bucket

```bash
cd terraform/gcp
chmod +x setup-remote-state.sh
./setup-remote-state.sh
```

### 2. Provision Infrastructure with Terraform

```bash
cp terraform.tfvars.example terraform.tfvars
# Edit terraform.tfvars: set project_id and a strong db_password

terraform init \
  -backend-config="bucket=dcmusic-tf-state-${GCP_PROJECT_ID}" \
  -backend-config="prefix=dev/terraform"

terraform validate
terraform plan -out=tfplan
terraform apply tfplan
```

Note the key outputs:

```bash
terraform output
```

You will need:
- `artifact_registry_url`
- `cloudsql_private_ip`
- `cloudsql_connection_name`
- `kubeconfig_update_command`

### 3. Configure `kubectl` for GKE

```bash
gcloud container clusters get-credentials dcmusic-gke \
  --zone asia-south1-a \
  --project "${GCP_PROJECT_ID}"

kubectl get nodes
```

### 4. Build & Push Docker Images to Artifact Registry

From the repository root:

```bash
AR_BASE="asia-south1-docker.pkg.dev/${GCP_PROJECT_ID}/dcmusic"

gcloud auth configure-docker asia-south1-docker.pkg.dev --quiet

docker build -t "${AR_BASE}/dcmusic-backend:1" -t "${AR_BASE}/dcmusic-backend:latest" ./backend
docker build -t "${AR_BASE}/dcmusic-frontend:1" -t "${AR_BASE}/dcmusic-frontend:latest" ./frontend

docker push "${AR_BASE}/dcmusic-backend:1"
docker push "${AR_BASE}/dcmusic-backend:latest"
docker push "${AR_BASE}/dcmusic-frontend:1"
docker push "${AR_BASE}/dcmusic-frontend:latest"
```

### 5. Create the Database Secret (Out-of-Band)

Replace `CLOUDSQL_PRIVATE_IP` and `YOUR_DB_PASSWORD`:

```bash
CLOUDSQL_IP="$(cd terraform/gcp && terraform output -raw cloudsql_private_ip)"
DB_PASSWORD="YourSecurePassword123!"
JDBC_URL="jdbc:mysql://${CLOUDSQL_IP}:3306/dcmusic_db?useSSL=false&allowPublicKeyRetrieval=true&serverTimezone=UTC&createDatabaseIfNotExist=true"

kubectl create namespace dcmusic --dry-run=client -o yaml | kubectl apply -f -

for secret_name in dcmusic-backend-secret dcmusic-gcp-dev-backend-secret; do
  kubectl create secret generic "${secret_name}" \
    -n dcmusic \
    --from-literal=SPRING_DATASOURCE_URL="${JDBC_URL}" \
    --from-literal=SPRING_DATASOURCE_USERNAME="admin" \
    --from-literal=SPRING_DATASOURCE_PASSWORD="${DB_PASSWORD}" \
    --dry-run=client -o yaml | kubectl apply -f -

  kubectl annotate secret "${secret_name}" -n dcmusic \
    argocd.argoproj.io/prune=false \
    argocd.argoproj.io/compare-options=IgnoreExtraneous \
    helm.sh/resource-policy=keep --overwrite
done
```

### 6. Install Monitoring & ArgoCD

```bash
# Prometheus, Alertmanager, Loki, Promtail, Grafana
# Optional: export SLACK_WEBHOOK_URL="https://hooks.slack.com/services/..."
bash monitoring/install.sh

# ArgoCD (LoadBalancer URL works with GCP external IP automatically)
bash gitops/argocd/install.sh
```

### 7. Deploy DC Music

**Direct Helm (quickest test):**

```bash
helm upgrade --install dcmusic-gcp-dev helm/dcmusic \
  -f helm/dcmusic/values.yaml \
  -f helm/dcmusic/values-gcp-dev.yaml \
  -n dcmusic \
  --create-namespace \
  --set backend.image.repository="${AR_BASE}/dcmusic-backend" \
  --set backend.image.tag="1" \
  --set frontend.image.repository="${AR_BASE}/dcmusic-frontend" \
  --set frontend.image.tag="1" \
  --wait --timeout 300s
```

**Or via ArgoCD GitOps:**
1. Replace `PROJECT_ID` in `helm/dcmusic/values-gcp-dev.yaml` (and commit to `main`).
2. Apply the ArgoCD Application:
   ```bash
   kubectl apply -f gitops/apps/dcmusic-gcp-dev.yaml
   ```

### 8. Verify & Access the App

```bash
kubectl get pods -n dcmusic -o wide
kubectl get svc -n dcmusic
```

Open `http://<FRONTEND_EXTERNAL_IP>` in your browser. Nginx inside the frontend pod proxies `/api/*` internally to `dcmusic-gcp-dev-backend.dcmusic.svc.cluster.local:8080`.

---

## Option B: Jenkins Pipelines (Automated)

Create these credentials in **Jenkins → Manage Jenkins → Credentials**:

| Credential ID | Kind | Value |
| :--- | :--- | :--- |
| `gcp-project-id` | Secret text | Your GCP Project ID |
| `gcp-sa-key` | Secret file | GCP Service Account JSON key |
| `cloudsql-password` | Secret text | Cloud SQL MySQL password |
| `github-token` | Secret text | GitHub PAT (repo write access for GitOps tag updates) |
| `slack-webhook-url` | Secret text | Optional Slack incoming webhook URL |

Recommended IAM roles for the Jenkins Service Account (dev/lab):
- `roles/editor` (or scoped: `compute.admin`, `container.admin`, `cloudsql.admin`, `artifactregistry.admin`, `iam.serviceAccountAdmin`, `resourcemanager.projectIamAdmin`, `storage.admin`, `servicenetworking.networksAdmin`, `serviceusage.serviceUsageAdmin`).

Create 3 Pipeline jobs pointing to:
1. `Jenkinsfile.infra.gcp` — Provisions GCP infra + Monitoring + ArgoCD
2. `Jenkinsfile.gcp` — Builds, scans, pushes to Artifact Registry, updates `values-gcp-dev.yaml`, syncs ArgoCD
3. `Jenkinsfile.infra.delete.gcp` — Safely cleans up LBs/firewall rules and destroys GCP resources

---

## Connecting to Private Cloud SQL from Local Machine

Cloud SQL has **no public IP**. Use **Cloud SQL Auth Proxy** or a temporary IAP VM instead of opening port `3306`:

```bash
# Example using Cloud SQL Auth Proxy
CONNECTION_NAME="$(cd terraform/gcp && terraform output -raw cloudsql_connection_name)"
cloud-sql-proxy --private-ip "${CONNECTION_NAME}"
```

*(Requires network connectivity into the VPC, e.g., via an IAP-accessible bastion VM.)*

---

## Teardown / Cost Cleanup

Always run the pre-destroy cleanup script first so GKE-created LoadBalancers and firewall rules don't block VPC deletion:

```bash
export GCP_PROJECT_ID="YOUR_GCP_PROJECT_ID"
chmod +x scripts/pre-destroy-cleanup-gcp.sh
./scripts/pre-destroy-cleanup-gcp.sh

cd terraform/gcp
terraform destroy -var="project_id=${GCP_PROJECT_ID}"
```

*(The GCS state bucket `gs://dcmusic-tf-state-${GCP_PROJECT_ID}` is preserved intentionally.)*

---

## Approximate Monthly Cost (`asia-south1`, dev defaults)

| Resource | Est. Cost |
| :--- | :--- |
| Zonal GKE control plane (`asia-south1-a`) | **\$0** (1 free zonal cluster per billing account) |
| 2× `e2-medium` nodes (2 vCPU, 4 GiB RAM) | ~\$48/mo (set `use_spot_nodes = true` to cut ~60–80%) |
| Cloud SQL `db-f1-micro` (10 GB SSD) | ~\$9–12/mo |
| Cloud NAT | ~\$1–5/mo (low dev traffic) |
| Artifact Registry | \$0.10/GB/mo (0.5 GB free) |

> Destroy the cluster when idle if you aren't using GCP Free Trial credits.

---

## Common Gotchas

- **Workload Identity error during apply:** Already handled — the `roles/iam.workloadIdentityUser` binding lives in `modules/gke` with `depends_on = [google_container_cluster.main]`.
- **`kubectl` auth plugin missing:** Install `gke-gcloud-auth-plugin` (`gcloud components install gke-gcloud-auth-plugin` or apt package `google-cloud-cli-gke-gcloud-auth-plugin`).
- **Node memory pressure with full monitoring stack:** If `e2-medium` (4 GiB) gets tight with app (3× backend + 3× frontend) + Prometheus + Loki + Grafana + ArgoCD, bump `node_machine_type = "e2-standard-2"` or `node_desired_count = 3` in `terraform.tfvars`.
- **Uploaded audio files (`/app/uploads`):** Currently stored on pod-local `emptyDir`. For persistent audio across pod restarts/replicas, mount a **Filestore/PVC** or migrate uploads to **Cloud Storage (GCS)**.
