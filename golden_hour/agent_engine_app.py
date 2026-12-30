"""Vertex AI Agent Engine and FastAPI Cloud Run entrypoints for Golden Hour."""

from __future__ import annotations

from typing import Any

from fastapi import BackgroundTasks
from fastapi import FastAPI
from google.genai import types
from pydantic import BaseModel
from pydantic import Field

from golden_hour.agent import app as adk_app
from golden_hour.agent import create_persistent_runner
from golden_hour.config import load_config
from golden_hour.memory import consolidate_session_memory
from golden_hour.observability.logging import get_logger
from golden_hour.observability.tracing import trace_span
from golden_hour.security.pii_redactor import PiiRedactor

logger = get_logger(__name__)


def build_agent_engine_app() -> Any:
  """Wraps Golden Hour for Vertex AI Agent Engine with Cloud Trace enabled."""
  from vertexai.agent_engines import AdkApp  # pylint: disable=g-import-not-at-top

  return AdkApp(app=adk_app, enable_tracing=True)


class ChatRequest(BaseModel):
  """Validated FastAPI chat request schema."""

  user_id: str = Field(..., min_length=1, max_length=64)
  session_id: str = Field(..., min_length=1, max_length=64)
  message: str = Field(..., min_length=1, max_length=4000)


class ChatResponse(BaseModel):
  """Validated FastAPI chat response schema."""

  session_id: str
  reply: str


web_app = FastAPI(title="Golden Hour Exercise Ritual Agent", version="1.0.0")


@web_app.get("/healthz")
async def healthcheck() -> dict[str, str]:
  """Readiness probe for Cloud Run."""
  return {"status": "ok"}


@web_app.post("/chat", response_model=ChatResponse)
async def chat(
    payload: ChatRequest,
    background_tasks: BackgroundTasks,
) -> ChatResponse:
  """Runs one Golden Hour turn and offloads memory consolidation asynchronously."""
  cfg = load_config()
  runner = create_persistent_runner(cfg)
  redactor = PiiRedactor(
      project_id=cfg.gcp_project_id,
      enable_cloud_dlp=cfg.enable_cloud_dlp,
  )

  with trace_span(
      "http.chat",
      {"user_id": payload.user_id, "session_id": payload.session_id},
  ):
    session = await runner.session_service.get_session(
        app_name=cfg.app_name,
        user_id=payload.user_id,
        session_id=payload.session_id,
    )
    if session is None:
      session = await runner.session_service.create_session(
          app_name=cfg.app_name,
          user_id=payload.user_id,
          session_id=payload.session_id,
      )

    user_content = types.Content(
        role="user",
        parts=[types.Part(text=redactor.redact_text(payload.message))],
    )
    final_chunks: list[str] = []
    async for event in runner.run_async(
        user_id=payload.user_id,
        session_id=payload.session_id,
        new_message=user_content,
    ):
      if event.content and event.content.parts:
        for part in event.content.parts:
          if getattr(part, "text", None):
            final_chunks.append(part.text)

    if runner.memory_service is not None:
      updated_session = await runner.session_service.get_session(
          app_name=cfg.app_name,
          user_id=payload.user_id,
          session_id=payload.session_id,
      )
      if updated_session is not None:
        background_tasks.add_task(
            consolidate_session_memory,
            runner.memory_service,
            updated_session,
            redactor,
        )

    reply_text = "\n".join(final_chunks).strip() or "No response generated."
    return ChatResponse(session_id=payload.session_id, reply=reply_text)
