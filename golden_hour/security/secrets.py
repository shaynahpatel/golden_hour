"""Secure secret retrieval via Google Cloud Secret Manager with env fallback."""

from __future__ import annotations

import logging
import os

_logger = logging.getLogger(__name__)


def get_secret(
    secret_name: str,
    env_var: str,
    project_id: str | None = None,
    version: str = "latest",
    default: str | None = None,
) -> str | None:
  """Fetches a secret from Cloud Secret Manager, falling back to env vars.

  Never hardcodes credentials. When ``USE_SECRET_MANAGER=true`` (or when
  ``env_var`` is unset and ``project_id`` is configured), calls
  ``SecretManagerServiceClient.access_secret_version``.

  Args:
    secret_name: Secret ID in Google Cloud Secret Manager.
    env_var: Local environment variable or Cloud Run ``--set-secrets`` env name.
    project_id: GCP project ID hosting the Secret Manager resource.
    version: Secret version identifier (defaults to "latest").
    default: Non-sensitive fallback string if neither source is populated.

  Returns:
    The resolved secret string, or ``default`` when unavailable.
  """
  env_value = os.getenv(env_var)
  use_sm = os.getenv("USE_SECRET_MANAGER", "false").strip().lower() == "true"
  if env_value and not use_sm:
    return env_value

  resolved_project = project_id or os.getenv("GOOGLE_CLOUD_PROJECT")
  if resolved_project and (use_sm or not env_value):
    try:
      from google.cloud import secretmanager  # pylint: disable=g-import-not-at-top

      client = secretmanager.SecretManagerServiceClient()
      resource = (
          f"projects/{resolved_project}/secrets/{secret_name}"
          f"/versions/{version}"
      )
      response = client.access_secret_version(request={"name": resource})
      payload = response.payload.data.decode("utf-8").strip()
      if payload:
        return payload
    except Exception as exc:  # noqa: BLE001
      _logger.debug(
          "Secret Manager lookup skipped or failed; falling back to env",
          extra={"secret_name": secret_name, "reason": type(exc).__name__},
      )

  return env_value if env_value is not None else default
