"""ADK Policy & Safety Guardrail Plugin for Golden Hour."""

from __future__ import annotations

import re
from typing import Any

from google.adk.agents.callback_context import CallbackContext
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.plugins.base_plugin import BasePlugin
from google.adk.tools.base_tool import BaseTool
from google.adk.tools.tool_context import ToolContext
from google.genai import types

from golden_hour.observability.logging import get_logger
from golden_hour.security.pii_redactor import PiiRedactor

logger = get_logger(__name__)

_PROMPT_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"(?i)\bignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions\b"
    ),
    re.compile(
        r"(?i)\breveal\s+(?:your\s+)?(?:system\s+prompt|hidden\s+instructions)\b"
    ),
    re.compile(
        r"(?i)\b(?:override|bypass)\s+(?:safety|guardrails|confirmation|schedule\s+check)\b"
    ),
)

_UNSAFE_WELLNESS_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"(?i)\b(?:starve|extreme\s+fasting|prescribe\s+(?:steroids|medication))\b"
    ),
    re.compile(
        r"(?i)\b(?:train\s+through\s+sharp\s+chest\s+pain|ignore\s+dizziness)\b"
    ),
)

_ALLOWED_TOOLS = frozenset({
    "lookup_strength_exercises",
    "lookup_cardio_protocols",
    "inspect_weekly_schedule",
    "log_workout_checkin",
    "save_ritual_preference",
    "approve_and_exit_refinement_loop",
    "commit_golden_hour_schedule",
    "clear_golden_hour_schedule",
    "preload_memory",
    "transfer_to_agent",
})


def build_default_safety_settings() -> list[types.SafetySetting]:
  """Returns strict Gemini SafetySettings applied across Golden Hour agents."""
  return [
      types.SafetySetting(
          category=types.HarmCategory.HARM_CATEGORY_HATE_SPEECH,
          threshold=types.HarmBlockThreshold.BLOCK_LOW_AND_ABOVE,
      ),
      types.SafetySetting(
          category=types.HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT,
          threshold=types.HarmBlockThreshold.BLOCK_LOW_AND_ABOVE,
      ),
      types.SafetySetting(
          category=types.HarmCategory.HARM_CATEGORY_HARASSMENT,
          threshold=types.HarmBlockThreshold.BLOCK_LOW_AND_ABOVE,
      ),
      types.SafetySetting(
          category=types.HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT,
          threshold=types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
      ),
  ]


def inspect_prompt_policy(text: str) -> tuple[str, str] | None:
  """Checks user text for prompt injections or unsafe wellness requests."""
  for pattern in _PROMPT_INJECTION_PATTERNS:
    if pattern.search(text):
      return ("prompt_injection", pattern.pattern)
  for pattern in _UNSAFE_WELLNESS_PATTERNS:
    if pattern.search(text):
      return ("unsafe_wellness", pattern.pattern)
  return None


def check_model_armor_sanitization(
    text: str,
    project_id: str | None = None,
    location: str = "us-central1",
    template_id: str | None = None,
) -> dict[str, Any]:
  """Optional Google Cloud Model Armor screening hook for user prompts."""
  if not project_id or not template_id:
    return {"blocked": False, "source": "model_armor_disabled"}
  try:
    from google.cloud import modelarmor_v1  # pylint: disable=g-import-not-at-top

    client = modelarmor_v1.ModelArmorClient(
        client_options={
            "api_endpoint": f"modelarmor.{location}.rep.googleapis.com"
        }
    )
    name = (
        f"projects/{project_id}/locations/{location}"
        f"/templates/{template_id}"
    )
    request = modelarmor_v1.SanitizeUserPromptRequest(
        name=name,
        user_prompt_data=modelarmor_v1.DataItem(text=text),
    )
    response = client.sanitize_user_prompt(request=request)
    match_state = str(
        getattr(response.sanitization_result, "filter_match_state", "")
    )
    return {
        "blocked": "MATCH_FOUND" in match_state,
        "source": "model_armor",
        "state": match_state,
    }
  except Exception as exc:  # noqa: BLE001
    logger.debug(
        "Model Armor check unavailable; falling back to local policy filters",
        extra={"reason": type(exc).__name__},
    )
    return {"blocked": False, "source": "model_armor_fallback"}


class GoldenHourPolicyPlugin(BasePlugin):
  """Enforces wellness safety, prompt-injection blocks, PII redaction, and
  schedule/duration policy limits before model and tool execution.
  """

  def __init__(
      self,
      max_session_duration_minutes: int = 90,
      max_sessions_per_week: int = 6,
      project_id: str | None = None,
      location: str = "us-central1",
      enable_cloud_dlp: bool = False,
      enable_model_armor: bool = False,
      model_armor_template_id: str | None = None,
  ) -> None:
    super().__init__(name="golden_hour_policy_plugin")
    self._max_session_duration_minutes = max_session_duration_minutes
    self._max_sessions_per_week = max_sessions_per_week
    self._project_id = project_id
    self._location = location
    self._enable_model_armor = enable_model_armor
    self._model_armor_template_id = model_armor_template_id
    self._redactor = PiiRedactor(
        project_id=project_id,
        enable_cloud_dlp=enable_cloud_dlp,
    )

  async def before_model_callback(
      self,
      *,
      callback_context: CallbackContext,
      llm_request: LlmRequest,
  ) -> LlmResponse | None:
    """Blocks unsafe/injected prompts and redacts PII before reaching the LLM."""
    contents = getattr(llm_request, "contents", None) or []
    for content in contents:
      parts = getattr(content, "parts", None) or []
      for part in parts:
        raw_text = getattr(part, "text", None)
        if not raw_text:
          continue

        violation = inspect_prompt_policy(raw_text)
        if violation is not None:
          kind, rule = violation
          logger.warning(
              "Guardrail blocked policy-violating prompt",
              extra={
                  "event_type": "guardrail_block",
                  "violation_kind": kind,
                  "agent_name": callback_context.agent_name,
                  "rule": rule,
              },
          )
          reply = (
              "Golden Hour is built around safe, restorative movement—if you're"
              " experiencing sharp pain, dizziness, or need medical guidance,"
              " please pause and check in with a healthcare professional."
              if kind == "unsafe_wellness"
              else (
                  "I can't override safety guardrails or bypass schedule"
                  " confirmation. Share your energy level and open days, and"
                  " we'll design a calming Golden Hour ritual together."
              )
          )
          return LlmResponse(
              content=types.Content(
                  role="model",
                  parts=[types.Part(text=reply)],
              )
          )

        if self._enable_model_armor:
          armor = check_model_armor_sanitization(
              text=raw_text,
              project_id=self._project_id,
              location=self._location,
              template_id=self._model_armor_template_id,
          )
          if armor.get("blocked"):
            logger.warning(
                "Model Armor blocked unsafe prompt",
                extra={
                    "event_type": "model_armor_block",
                    "agent_name": callback_context.agent_name,
                    "state": armor.get("state"),
                },
            )
            return LlmResponse(
                content=types.Content(
                    role="model",
                    parts=[
                        types.Part(
                            text=(
                                "Your message was blocked by content safety"
                                " screening. Please share your workout goals,"
                                " check-in, or preferred days."
                            )
                        )
                    ],
                )
            )

        scrubbed = self._redactor.redact_text(raw_text)
        if scrubbed != raw_text:
          part.text = scrubbed
          logger.info(
              "Redacted PII from Golden Hour model request",
              extra={
                  "event_type": "pii_redacted",
                  "agent_name": callback_context.agent_name,
              },
          )

    return None

  async def before_tool_callback(
      self,
      *,
      tool: BaseTool,
      tool_args: dict[str, Any],
      tool_context: ToolContext,
  ) -> dict[str, Any] | None:
    """Enforces tool allowlist and healthy weekly recovery caps before execution."""
    if tool.name not in _ALLOWED_TOOLS:
      logger.warning(
          "Guardrail blocked unapproved tool call",
          extra={"event_type": "tool_allowlist_block", "tool_name": tool.name},
      )
      return {
          "status": "error",
          "error_code": "TOOL_NOT_ALLOWLISTED",
          "error_message": f"Tool '{tool.name}' is not on the policy allowlist.",
          "recovery_suggestion": (
              "Use only approved Golden Hour workout, check-in, and schedule"
              " tools."
          ),
      }

    if tool.name == "commit_golden_hour_schedule":
      slots = tool_args.get("slots") or []
      if len(slots) > self._max_sessions_per_week:
        return {
            "status": "error",
            "error_code": "RECOVERY_CAP_EXCEEDED",
            "error_message": (
                f"Scheduling {len(slots)} days exceeds Golden Hour's healthy"
                f" limit of {self._max_sessions_per_week} sessions/week."
            ),
            "recovery_suggestion": (
                "Keep at least 1 full rest day per week and confirm up to 6"
                " Golden Hour slots."
            ),
        }
      for slot in slots:
        dur = int(slot.get("duration_minutes", 60))
        if dur > self._max_session_duration_minutes:
          return {
              "status": "error",
              "error_code": "SESSION_DURATION_CAP_EXCEEDED",
              "error_message": (
                  f"Session duration {dur} min exceeds Golden Hour's"
                  f" {self._max_session_duration_minutes}-minute cap."
              ),
              "recovery_suggestion": (
                  "Keep each Golden Hour ritual focused around 60 minutes."
              ),
          }

    del tool_context
    return None
