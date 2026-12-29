# =============================================================
#  GCP ARTIFACT REGISTRY MODULE — Docker Image Repository
# =============================================================
#  Stores both backend and frontend images under:
#    <location>-docker.pkg.dev/<project_id>/<project_name>/dcmusic-backend:<tag>
#    <location>-docker.pkg.dev/<project_id>/<project_name>/dcmusic-frontend:<tag>
# =============================================================

resource "google_artifact_registry_repository" "docker" {
  project       = var.project_id
  location      = var.location
  repository_id = var.project_name
  description   = "Docker images for DC Music (${var.environment})"
  format        = "DOCKER"
  labels        = var.labels
}
