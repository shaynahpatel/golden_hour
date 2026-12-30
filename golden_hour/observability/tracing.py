"""OpenTelemetry distributed tracing exporting spans to Google Cloud Trace."""

from __future__ import annotations

from contextlib import contextmanager
import os
from typing import Any
from typing import Iterator

from golden_hour.observability.logging import get_logger

logger = get_logger(__name__)
_TRACING_CONFIGURED = False


def configure_tracing(
    service_name: str = "golden-hour-agent",
    project_id: str | None = None,
    enable_cloud_trace: bool = True,
) -> None:
  """Configures an OpenTelemetry TracerProvider with CloudTraceSpanExporter."""
  global _TRACING_CONFIGURED
  if _TRACING_CONFIGURED:
    return

  try:
    from opentelemetry import trace  # pylint: disable=g-import-not-at-top
    from opentelemetry.sdk.resources import Resource  # pylint: disable=g-import-not-at-top
    from opentelemetry.sdk.trace import TracerProvider  # pylint: disable=g-import-not-at-top
    from opentelemetry.sdk.trace.export import BatchSpanProcessor  # pylint: disable=g-import-not-at-top

    resource = Resource.create({"service.name": service_name})
    provider = TracerProvider(resource=resource)

    resolved_project = project_id or os.getenv("GOOGLE_CLOUD_PROJECT")
    if enable_cloud_trace and resolved_project:
      try:
        from opentelemetry.exporter.cloud_trace import CloudTraceSpanExporter  # pylint: disable=g-import-not-at-top

        exporter = CloudTraceSpanExporter(project_id=resolved_project)
        provider.add_span_processor(BatchSpanProcessor(exporter))
        logger.info(
            "Configured OpenTelemetry CloudTraceSpanExporter",
            extra={"project_id": resolved_project, "service_name": service_name},
        )
      except Exception as exc:  # noqa: BLE001
        logger.debug(
            "CloudTraceSpanExporter unavailable; continuing with local OTel spans",
            extra={"reason": type(exc).__name__},
        )

    trace.set_tracer_provider(provider)
    _TRACING_CONFIGURED = True
  except ImportError:
    logger.debug("OpenTelemetry SDK not installed; using no-op spans")


@contextmanager
def trace_span(
    span_name: str,
    attributes: dict[str, Any] | None = None,
) -> Iterator[Any]:
  """Starts an OpenTelemetry span around tool execution or memory ingestion."""
  try:
    from opentelemetry import trace  # pylint: disable=g-import-not-at-top

    tracer = trace.get_tracer("golden_hour")
    with tracer.start_as_current_span(span_name) as span:
      if attributes:
        for key, value in attributes.items():
          span.set_attribute(f"golden_hour.{key}", str(value))
      yield span
  except ImportError:
    yield None
