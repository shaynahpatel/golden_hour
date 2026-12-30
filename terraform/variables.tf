variable "project_id" {
  description = "Google Cloud project ID for deploying Golden Hour."
  type        = string
}

variable "region" {
  description = "Google Cloud region for Cloud Run, Artifact Registry, and Cloud SQL."
  type        = string
  default     = "us-central1"
}

variable "service_name" {
  description = "Cloud Run service name."
  type        = string
  default     = "golden-hour-agent"
}

variable "container_image" {
  description = "Artifact Registry image URI built by Cloud Build."
  type        = string
  default     = "us-central1-docker.pkg.dev/demo-project/golden-hour/golden-hour-agent:latest"
}
