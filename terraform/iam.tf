resource "google_service_account" "agent_runtime" {
  account_id   = "golden-hour-sa"
  display_name = "Golden Hour Exercise Ritual Agent Runtime SA"
}

locals {
  agent_roles = toset([
    "roles/aiplatform.user",
    "roles/cloudtrace.agent",
    "roles/logging.logWriter",
    "roles/dlp.user",
    "roles/cloudsql.client",
    "roles/storage.objectUser",
  ])
}

resource "google_project_iam_member" "agent_runtime_roles" {
  for_each = local.agent_roles
  project  = var.project_id
  role     = each.value
  member   = "serviceAccount:${google_service_account.agent_runtime.email}"
}
