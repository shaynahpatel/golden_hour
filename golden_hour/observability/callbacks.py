"""Correlated Intent-vs-Outcome tool logging and async memory callbacks."""

from __future__ import annotations

import time
from typing import Any
import uuid

from google.adk.agents.callback_context import CallbackContext
from google.adk.tools.base_tool import BaseTool
from google.adk.tools.tool_context import ToolContext

from golden_hour.memory import schedule_async_memory_consolidation
from golden_hour.observability.logging import get_logger
from golden_hour.security.pii_redactor import PiiRedactor
from golden_hour.security.pii_redactor import redact_pii

logger = get_logger(__name__)
_INFLIGHT_CALLS: dict[str, tuple[str, float]] = {}


def _context_ids(ctx: Any) -> dict[str, str]:
  inv = getattr(ctx, "_invocation_context", None)
  session = getattr(inv, "session", None) if inv else None
  return {
      "invocation_id": str(getattr(ctx, "invocation_id", "unknown")),
      "agent_name": str(getattr(ctx, "agent_name", "unknown")),
      "session_id": str(getattr(session, "id", "unknown")),
      "user_id": str(getattr(session, "user_id", "unknown")),
  }


def before_tool_intent_callback(
    tool: BaseTool,
    args: dict[str, Any],
    tool_context: ToolContext,
) -> dict[str, Any] | None:
  """Logs planned tool INTENT before execution with a shared correlation ID."""
  correlation_id = uuid.uuid4().hex[:12]
  meta = _context_ids(tool_context)
  call_key = f"{meta['invocation_id']}:{tool.name}"
  _INFLIGHT_CALLS[call_key] = (correlation_id, time.perf_counter())

  logger.info("Planned tool intent before execution", extra={
      "event_type": "tool_intent",
      "correlation_id": correlation_id,
      "tool_name": tool.name,
      "planned_args": redact_pii(args),
      **meta,
  })
  return None


def after_tool_outcome_callback(
    tool: BaseTool,
    args: dict[str, Any],
    tool_context: ToolContext,
    tool_response: dict[str, Any],
) -> dict[str, Any] | None:
  """Logs actual tool OUTCOME and latency correlated with the intent record."""
  del args
  meta = _context_ids(tool_context)
  call_key = f"{meta['invocation_id']}:{tool.name}"
  correlation_id, started = _INFLIGHT_CALLS.pop(
      call_key, (uuid.uuid4().hex[:12], time.perf_counter())
  )
  latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
  outcome_status = (
      tool_response.get("status", "ok")
      if isinstance(tool_response, dict)
      else "ok"
  )

  logger.info("Recorded tool outcome after execution", extra={
      "event_type": "tool_outcome",
      "correlation_id": correlation_id,
      "tool_name": tool.name,
      "outcome_status": outcome_status,
      "latency_ms": latency_ms,
      "result_summary": redact_pii(tool_response),
      **meta,
  })
  return None


def on_tool_error_recovery_callback(
    tool: BaseTool,
    args: dict[str, Any],
    tool_context: ToolContext,
    error: Exception,
) -> dict[str, Any]:
  """Captures unexpected tool exceptions and returns LLM recovery guidance."""
  meta = _context_ids(tool_context)
  call_key = f"{meta['invocation_id']}:{tool.name}"
  correlation_id, started = _INFLIGHT_CALLS.pop(
      call_key, (uuid.uuid4().hex[:12], time.perf_counter())
  )
  latency_ms = round((time.perf_counter() - started) * 1000.0, 2)

  logger.error("Recorded tool outcome after unexpected failure", extra={
      "event_type": "tool_outcome",
      "correlation_id": correlation_id,
      "tool_name": tool.name,
      "outcome_status": "error",
      "latency_ms": latency_ms,
      "error_type": type(error).__name__,
      "planned_args": redact_pii(args),
      **meta,
  })
  return {
      "status": "error",
      "error_code": "UNEXPECTED_TOOL_FAILURE",
      "error_message": f"Tool '{tool.name}' encountered {type(error).__name__}.",
      "recovery_suggestion": (
          "Double-check the tool inputs and retry once, or ask the user to"
          " confirm their workout focus and preferred days."
      ),
  }


def after_agent_async_memory_callback(
    callback_context: CallbackContext,
) -> None:
  """Schedules non-blocking memory consolidation after each agent turn."""
  inv = getattr(callback_context, "_invocation_context", None)
  if inv is None:
    return
  memory_service = getattr(inv, "memory_service", None)
  session = getattr(inv, "session", None)
  schedule_async_memory_consolidation(memory_service, session, PiiRedactor())
