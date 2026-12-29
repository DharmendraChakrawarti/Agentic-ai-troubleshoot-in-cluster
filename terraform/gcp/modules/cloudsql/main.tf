# =============================================================
#  GCP CLOUD SQL MODULE — Private IP MySQL 8.0
# =============================================================

resource "google_sql_database_instance" "main" {
  project             = var.project_id
  name                = "${var.project_name}-${var.environment}-mysql"
  database_version    = "MYSQL_8_0"
  region              = var.region
  deletion_protection = var.db_deletion_protection

  settings {
    tier              = var.db_tier
    edition           = "ENTERPRISE"
    availability_type = "ZONAL" # Use REGIONAL for HA in production
    disk_size         = var.db_disk_size_gb
    disk_type         = "PD_SSD"
    disk_autoresize   = true

    ip_configuration {
      ipv4_enabled    = false # Private IP only (not exposed to internet)
      private_network = var.network_id
    }

    backup_configuration {
      enabled            = var.db_backup_enabled
      binary_log_enabled = var.db_backup_enabled
    }

    maintenance_window {
      day          = 7 # Sunday
      hour         = 3 # 03:00 UTC
      update_track = "stable"
    }

    user_labels = var.labels
  }
}

resource "google_sql_database" "app" {
  project   = var.project_id
  name      = var.db_name
  instance  = google_sql_database_instance.main.name
  charset   = "utf8mb4"
  collation = "utf8mb4_unicode_ci"
}

resource "google_sql_user" "app" {
  project  = var.project_id
  name     = var.db_username
  instance = google_sql_database_instance.main.name
  host     = "%"
  password = var.db_password
}
