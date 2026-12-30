"""Persistent session/memory backends and async PII-scrubbed consolidation."""

from __future__ import annotations

import asyncio
from typing import Any

from google.adk.memory.base_memory_service import BaseMemoryService
from google.adk.memory.vertex_ai_memory_bank_service import VertexAiMemoryBankService
from google.adk.sessions.base_session_service import BaseSessionService
from google.adk.sessions.database_session_service import DatabaseSessionService
from google.adk.sessions.vertex_ai_session_service import VertexAiSessionService

from golden_hour.config import AppConfig
from golden_hour.observability.logging import get_logger
from golden_hour.observability.tracing import trace_span
from golden_hour.security.pii_redactor import PiiRedactor

logger = get_logger(__name__)

_BACKGROUND_MEMORY_TASKS: set[asyncio.Task[Any]] = set()


def build_session_service(config: AppConfig) -> BaseSessionService:
  """Builds a persistent session service (Vertex AI Agent Engine or SQL DB)."""
  if config.agent_engine_id:
    logger.info(
        "Initializing VertexAiSessionService",
        extra={
            "project_id": config.gcp_project_id,
            "location": config.gcp_location,
            "agent_engine_id": config.agent_engine_id,
        },
    )
    return VertexAiSessionService(
        project=config.gcp_project_id,
        location=config.gcp_location,
        agent_engine_id=config.agent_engine_id,
    )

  db_url = (
      config.database_session_url
      or "sqlite+aiosqlite:///./golden_hour_sessions.db"
  )
  logger.info(
      "Initializing DatabaseSessionService",
      extra={"backend": db_url.split("://", 1)[0]},
  )
  return DatabaseSessionService(db_url=db_url)


def build_memory_service(config: AppConfig) -> BaseMemoryService | None:
  """Builds a persistent VertexAiMemoryBankService when deployed to Agent Engine."""
  if not config.agent_engine_id:
    logger.info(
        "AGENT_ENGINE_ID not set; VertexAiMemoryBankService activates on Agent"
        " Engine deployment"
    )
    return None

  logger.info(
      "Initializing VertexAiMemoryBankService",
      extra={
          "project_id": config.gcp_project_id,
          "location": config.gcp_location,
          "agent_engine_id": config.agent_engine_id,
      },
  )
  return VertexAiMemoryBankService(
      project=config.gcp_project_id,
      location=config.gcp_location,
      agent_engine_id=config.agent_engine_id,
  )


def scrub_session_events_for_memory(
    session: Any,
    redactor: PiiRedactor,
) -> Any:
  """Scrubs PII from session event text before long-term memory persistence."""
  events = getattr(session, "events", None) or []
  for event in events:
    content = getattr(event, "content", None)
    parts = getattr(content, "parts", None) or []
    for part in parts:
      raw_text = getattr(part, "text", None)
      if raw_text:
        part.text = redactor.redact_text(raw_text)
  return session


async def consolidate_session_memory(
    memory_service: BaseMemoryService,
    session: Any,
    redactor: PiiRedactor,
) -> None:
  """Scrubs PII and persists session check-ins/preferences off the user turn."""
  with trace_span(
      "memory.consolidate_session",
      {"session_id": getattr(session, "id", "unknown")},
  ):
    try:
      scrubbed_session = scrub_session_events_for_memory(session, redactor)
      await memory_service.add_session_to_memory(scrubbed_session)
      logger.info(
          "Completed async memory consolidation",
          extra={
              "event_type": "memory_consolidation_outcome",
              "session_id": getattr(session, "id", "unknown"),
              "status": "ok",
          },
      )
    except Exception as exc:  # noqa: BLE001
      logger.warning(
          "Async memory consolidation failed",
          extra={
              "event_type": "memory_consolidation_outcome",
              "session_id": getattr(session, "id", "unknown"),
              "status": "error",
              "error": str(exc),
          },
      )


def schedule_async_memory_consolidation(
    memory_service: BaseMemoryService | None,
    session: Any,
    redactor: PiiRedactor,
) -> asyncio.Task[Any] | None:
  """Offloads memory consolidation using asyncio.create_task."""
  if memory_service is None or session is None:
    return None
  try:
    loop = asyncio.get_running_loop()
  except RuntimeError:
    logger.debug("No active event loop; skipping background memory task")
    return None

  task = loop.create_task(
      consolidate_session_memory(memory_service, session, redactor)
  )
  _BACKGROUND_MEMORY_TASKS.add(task)
  task.add_done_callback(_BACKGROUND_MEMORY_TASKS.discard)
  return task
