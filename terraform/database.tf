resource "google_sql_database_instance" "sessions" {
  name                = "${var.service_name}-sessions"
  database_version    = "POSTGRES_16"
  region              = var.region
  deletion_protection = false

  settings {
    tier = "db-f1-micro"

    backup_configuration {
      enabled = true
    }
  }

  depends_on = [google_project_service.required_apis]
}

resource "google_sql_database" "sessions_db" {
  name     = "golden_hour_sessions"
  instance = google_sql_database_instance.sessions.name
}
