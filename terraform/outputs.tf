output "service_url" {
  description = "Deployed Cloud Run service URL."
  value       = google_cloud_run_v2_service.golden_hour.uri
}

output "runtime_service_account" {
  description = "Least-privilege service account email for the Golden Hour runtime."
  value       = google_service_account.agent_runtime.email
}

output "session_database_connection" {
  description = "Cloud SQL PostgreSQL connection name for persistent sessions."
  value       = google_sql_database_instance.sessions.connection_name
}
