"""Configuration and strategic model routing for Golden Hour."""

from __future__ import annotations

from dataclasses import dataclass
import os

from golden_hour.security.secrets import get_secret


@dataclass(frozen=True)
class ModelRoutingConfig:
  """Intentional per-role model selection balancing speed, cost, and depth.

  - ``fast_router_model``: Low-latency routing, check-ins, and safety/balance
    critique.
  - ``curator_model``: Parallel tool-calling for strength, cardio, schedule
    scouting, and confirmed calendar commits.
  - ``architect_model``: Holistic multi-day workout synthesis and refinement.
  """

  fast_router_model: str
  curator_model: str
  architect_model: str


@dataclass(frozen=True)
class AppConfig:
  """Runtime settings loaded from environment variables and Secret Manager."""

  app_name: str
  gcp_project_id: str
  gcp_location: str
  agent_engine_id: str | None
  database_session_url: str | None
  enable_cloud_dlp: bool
  enable_cloud_logging: bool
  enable_cloud_trace: bool
  enable_model_armor: bool
  model_armor_template_id: str | None
  max_session_duration_minutes: int
  max_sessions_per_week: int
  models: ModelRoutingConfig


def _as_bool(value: str | None, default: bool = False) -> bool:
  if value is None:
    return default
  return value.strip().lower() in {"1", "true", "yes", "on"}


def load_config() -> AppConfig:
  """Loads Golden Hour runtime config with Cloud Secret Manager support."""
  project_id = os.getenv("GOOGLE_CLOUD_PROJECT", "demo-golden-hour-project")
  location = os.getenv("GOOGLE_CLOUD_LOCATION", "us-central1")
  db_url = get_secret(
      secret_name="golden-hour-db-url",
      env_var="SESSION_DATABASE_URL",
      project_id=project_id,
      default="sqlite+aiosqlite:///./golden_hour_sessions.db",
  )

  return AppConfig(
      app_name=os.getenv("APP_NAME", "golden_hour"),
      gcp_project_id=project_id,
      gcp_location=location,
      agent_engine_id=os.getenv("AGENT_ENGINE_ID") or None,
      database_session_url=db_url,
      enable_cloud_dlp=_as_bool(os.getenv("ENABLE_CLOUD_DLP"), default=False),
      enable_cloud_logging=_as_bool(
          os.getenv("ENABLE_CLOUD_LOGGING"), default=False
      ),
      enable_cloud_trace=_as_bool(
          os.getenv("ENABLE_CLOUD_TRACE"), default=True
      ),
      enable_model_armor=_as_bool(
          os.getenv("ENABLE_MODEL_ARMOR"), default=False
      ),
      model_armor_template_id=os.getenv("MODEL_ARMOR_TEMPLATE_ID") or None,
      max_session_duration_minutes=int(
          os.getenv("MAX_SESSION_DURATION_MINUTES", "90")
      ),
      max_sessions_per_week=int(os.getenv("MAX_SESSIONS_PER_WEEK", "6")),
      models=ModelRoutingConfig(
          fast_router_model=os.getenv(
              "FAST_ROUTER_MODEL", "gemini-2.5-flash-lite"
          ),
          curator_model=os.getenv("CURATOR_MODEL", "gemini-2.5-flash"),
          architect_model=os.getenv("ARCHITECT_MODEL", "gemini-2.5-pro"),
      ),
  )
