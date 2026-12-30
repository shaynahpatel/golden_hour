"""Structured JSON logging compatible with Cloud Logging with active PII scrub."""

from __future__ import annotations

from datetime import datetime
from datetime import timezone
import json
import logging
import os
import sys
from typing import Any

from golden_hour.security.pii_redactor import redact_pii

_STANDARD_RECORD_ATTRS = frozenset({
    "args",
    "asctime",
    "created",
    "exc_info",
    "exc_text",
    "filename",
    "funcName",
    "levelname",
    "levelno",
    "lineno",
    "module",
    "msecs",
    "message",
    "msg",
    "name",
    "pathname",
    "process",
    "processName",
    "relativeCreated",
    "stack_info",
    "thread",
    "threadName",
    "taskName",
})


class StructuredJsonFormatter(logging.Formatter):
  """Formats log records as Cloud-Logging-friendly JSON after scrubbing PII."""

  def format(self, record: logging.LogRecord) -> str:
    payload: dict[str, Any] = {
        "timestamp": datetime.fromtimestamp(
            record.created, tz=timezone.utc
        ).isoformat(),
        "severity": record.levelname,
        "logger": record.name,
        "message": redact_pii(record.getMessage()),
    }
    for key, val in record.__dict__.items():
      if key not in _STANDARD_RECORD_ATTRS and not key.startswith("_"):
        payload[key] = redact_pii(val)

    if record.exc_info:
      payload["exception"] = redact_pii(self.formatException(record.exc_info))

    return json.dumps(payload, default=str, ensure_ascii=False)


def configure_logging(
    level: str | None = None,
    enable_cloud_logging: bool = False,
) -> None:
  """Initializes structured JSON logging (and optional Cloud Logging client)."""
  log_level = (level or os.getenv("LOG_LEVEL", "INFO")).upper()
  root = logging.getLogger()
  root.setLevel(getattr(logging, log_level, logging.INFO))

  if enable_cloud_logging:
    try:
      import google.cloud.logging as cloud_logging  # pylint: disable=g-import-not-at-top

      client = cloud_logging.Client()
      client.setup_logging(log_level=getattr(logging, log_level, logging.INFO))
    except Exception:  # noqa: BLE001
      pass

  has_json_handler = any(
      isinstance(getattr(h, "formatter", None), StructuredJsonFormatter)
      for h in root.handlers
  )
  if not has_json_handler:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(StructuredJsonFormatter())
    root.handlers = [handler]


def get_logger(name: str) -> logging.Logger:
  """Returns a logger configured for structured JSON output."""
  configure_logging(
      enable_cloud_logging=os.getenv("ENABLE_CLOUD_LOGGING", "false").lower()
      == "true"
  )
  return logging.getLogger(name)
