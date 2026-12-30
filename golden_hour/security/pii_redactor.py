"""Active PII redaction via Cloud DLP (SDP) with deterministic regex fallback."""

from __future__ import annotations

import logging
import os
import re
from typing import Any

_logger = logging.getLogger(__name__)

_PII_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "[REDACTED_EMAIL]",
        re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"),
    ),
    (
        "[REDACTED_SSN]",
        re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    ),
    (
        "[REDACTED_PHONE]",
        re.compile(
            r"(?<!\w)(?:\+?1[-.\s]?)?(?:\(\d{3}\)|\d{3})[-.\s]\d{3}[-.\s]\d{4}(?!\w)"
        ),
    ),
    (
        "[REDACTED_DOB]",
        re.compile(
            r"\b(?:dob|date\s+of\s+birth)\s*[:=-]?\s*\d{1,4}[-/]\d{1,2}[-/]\d{1,4}\b",
            re.IGNORECASE,
        ),
    ),
    (
        "[REDACTED_MEDICAL_ID]",
        re.compile(
            r"\b(?:mrn|medical\s*(?:record|id)|patient\s*id)\s*[:#-]?\s*[A-Z0-9\-]{5,16}\b",
            re.IGNORECASE,
        ),
    ),
)

_DLP_INFO_TYPES = (
    "EMAIL_ADDRESS",
    "PHONE_NUMBER",
    "US_SOCIAL_SECURITY_NUMBER",
    "DATE_OF_BIRTH",
    "MEDICAL_RECORD_NUMBER",
)


class PiiRedactor:
  """Scrubs sensitive PII/health identifiers before logs, prompts, or memory."""

  def __init__(
      self,
      project_id: str | None = None,
      enable_cloud_dlp: bool = False,
  ) -> None:
    self._project_id = project_id or os.getenv("GOOGLE_CLOUD_PROJECT")
    self._enable_cloud_dlp = enable_cloud_dlp
    self._dlp_client: Any | None = None

  def _get_dlp_client(self) -> Any | None:
    if not self._enable_cloud_dlp or not self._project_id:
      return None
    if self._dlp_client is None:
      try:
        from google.cloud import dlp_v2  # pylint: disable=g-import-not-at-top

        self._dlp_client = dlp_v2.DlpServiceClient()
      except Exception as exc:  # noqa: BLE001
        _logger.debug(
            "Cloud DLP unavailable; using deterministic regex redaction",
            extra={"reason": type(exc).__name__},
        )
        self._enable_cloud_dlp = False
        return None
    return self._dlp_client

  def redact_text(self, text: str) -> str:
    """Redacts PII via Cloud DLP deidentify_content plus regex defense."""
    if not text:
      return text

    scrubbed = text
    dlp_client = self._get_dlp_client()
    if dlp_client is not None and self._project_id:
      try:
        parent = f"projects/{self._project_id}/locations/global"
        deidentify_config = {
            "info_type_transformations": {
                "transformations": [{
                    "primitive_transformation": {
                        "replace_with_info_type_config": {}
                    }
                }]
            }
        }
        inspect_config = {
            "info_types": [{"name": name} for name in _DLP_INFO_TYPES]
        }
        response = dlp_client.deidentify_content(
            request={
                "parent": parent,
                "deidentify_config": deidentify_config,
                "inspect_config": inspect_config,
                "item": {"value": scrubbed},
            }
        )
        scrubbed = response.item.value
      except Exception as exc:  # noqa: BLE001
        _logger.debug(
            "Cloud DLP deidentify_content failed; falling back to regex",
            extra={"reason": type(exc).__name__},
        )

    for replacement, pattern in _PII_PATTERNS:
      scrubbed = pattern.sub(replacement, scrubbed)
    return scrubbed

  def redact_payload(self, value: Any) -> Any:
    """Recursively scrubs strings across dicts, lists, and tuples."""
    if isinstance(value, str):
      return self.redact_text(value)
    if isinstance(value, dict):
      return {k: self.redact_payload(v) for k, v in value.items()}
    if isinstance(value, list):
      return [self.redact_payload(item) for item in value]
    if isinstance(value, tuple):
      return tuple(self.redact_payload(item) for item in value)
    return value


_DEFAULT_REDACTOR = PiiRedactor(
    enable_cloud_dlp=os.getenv("ENABLE_CLOUD_DLP", "false").lower() == "true"
)


def redact_pii(value: Any) -> Any:
  """Convenience wrapper backed by the shared PiiRedactor."""
  return _DEFAULT_REDACTOR.redact_payload(value)
