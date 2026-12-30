"""Multi-agent ADK orchestration and App assembly for Golden Hour."""

from __future__ import annotations

from google.adk.agents import LlmAgent
from google.adk.agents import LoopAgent
from google.adk.agents import ParallelAgent
from google.adk.agents import SequentialAgent
from google.adk.agents.context_cache_config import ContextCacheConfig
from google.adk.apps import App
from google.adk.apps import ResumabilityConfig
from google.adk.apps.app import EventsCompactionConfig
from google.adk.plugins.global_instruction_plugin import GlobalInstructionPlugin
from google.adk.plugins.logging_plugin import LoggingPlugin
from google.adk.plugins.reflect_retry_tool_plugin import ReflectAndRetryToolPlugin
from google.adk.runners import Runner
from google.adk.tools.preload_memory_tool import PreloadMemoryTool
from google.genai import types

from golden_hour.config import AppConfig
from golden_hour.config import load_config
from golden_hour.memory import build_memory_service
from golden_hour.memory import build_session_service
from golden_hour.observability.callbacks import after_agent_async_memory_callback
from golden_hour.observability.callbacks import after_tool_outcome_callback
from golden_hour.observability.callbacks import before_tool_intent_callback
from golden_hour.observability.callbacks import on_tool_error_recovery_callback
from golden_hour.observability.logging import configure_logging
from golden_hour.observability.tracing import configure_tracing
from golden_hour.prompts import ARCHITECT_INSTRUCTION
from golden_hour.prompts import CARDIO_CURATOR_INSTRUCTION
from golden_hour.prompts import COMMITMENT_SPECIALIST_INSTRUCTION
from golden_hour.prompts import CONCIERGE_INSTRUCTION
from golden_hour.prompts import CRITIC_INSTRUCTION
from golden_hour.prompts import GLOBAL_CONSTITUTION
from golden_hour.prompts import REFINER_INSTRUCTION
from golden_hour.prompts import SCHEDULE_SCOUT_INSTRUCTION
from golden_hour.prompts import STRENGTH_CURATOR_INSTRUCTION
from golden_hour.schemas import GoldenHourPlan
from golden_hour.schemas import RitualBalanceVerdict
from golden_hour.security.guardrails import GoldenHourPolicyPlugin
from golden_hour.security.guardrails import build_default_safety_settings
from golden_hour.tools import approve_and_exit_refinement_loop
from golden_hour.tools import clear_golden_hour_schedule_tool
from golden_hour.tools import commit_golden_hour_schedule_tool
from golden_hour.tools import inspect_weekly_schedule
from golden_hour.tools import log_workout_checkin
from golden_hour.tools import lookup_cardio_protocols
from golden_hour.tools import lookup_strength_exercises
from golden_hour.tools import save_ritual_preference


def _safety_content_config(temperature: float = 0.2) -> types.GenerateContentConfig:
  return types.GenerateContentConfig(
      temperature=temperature,
      safety_settings=build_default_safety_settings(),
  )


def build_agent_app(config: AppConfig | None = None) -> tuple[LlmAgent, App]:
  """Constructs Golden Hour's multi-agent hierarchy and ADK App container."""
  cfg = config or load_config()
  configure_logging(enable_cloud_logging=cfg.enable_cloud_logging)
  configure_tracing(
      service_name=cfg.app_name,
      project_id=cfg.gcp_project_id,
      enable_cloud_trace=cfg.enable_cloud_trace,
  )

  # 1. Parallel ritual research crew (Flash for concurrent tool execution).
  strength_movement_curator = LlmAgent(
      name="strength_movement_curator",
      model=cfg.models.curator_model,
      description="Curates strength training movements matched to focus, gear, and soreness.",
      instruction=STRENGTH_CURATOR_INSTRUCTION,
      tools=[lookup_strength_exercises],
      output_key="strength_options",
      generate_content_config=_safety_content_config(temperature=0.1),
      before_tool_callback=before_tool_intent_callback,
      after_tool_callback=after_tool_outcome_callback,
      on_tool_error_callback=on_tool_error_recovery_callback,
  )

  cardio_flow_curator = LlmAgent(
      name="cardio_flow_curator",
      model=cfg.models.curator_model,
      description="Selects energizing, joint-conscious cardio protocols to pair with strength.",
      instruction=CARDIO_CURATOR_INSTRUCTION,
      tools=[lookup_cardio_protocols],
      output_key="cardio_options",
      generate_content_config=_safety_content_config(temperature=0.1),
      before_tool_callback=before_tool_intent_callback,
      after_tool_callback=after_tool_outcome_callback,
      on_tool_error_callback=on_tool_error_recovery_callback,
  )

  schedule_alignment_scout = LlmAgent(
      name="schedule_alignment_scout",
      model=cfg.models.curator_model,
      description="Checks the user's weekly schedule to find conflict-free 60-min windows.",
      instruction=SCHEDULE_SCOUT_INSTRUCTION,
      tools=[inspect_weekly_schedule],
      output_key="schedule_availability",
      generate_content_config=_safety_content_config(temperature=0.1),
      before_tool_callback=before_tool_intent_callback,
      after_tool_callback=after_tool_outcome_callback,
      on_tool_error_callback=on_tool_error_recovery_callback,
  )

  ritual_research_crew = ParallelAgent(
      name="ritual_research_crew",
      description=(
          "Runs strength curation, cardio selection, and weekly schedule"
          " alignment in parallel."
      ),
      sub_agents=[
          strength_movement_curator,
          cardio_flow_curator,
          schedule_alignment_scout,
      ],
  )

  # 2. Sequential ritual design + generator-critic recovery refinement loop.
  # Stateless sub-agents use include_contents="none" + explicit state keys
  # to prevent context bloat and enforce strict Pydantic output_schema.
  golden_hour_architect = LlmAgent(
      name="golden_hour_architect",
      model=cfg.models.architect_model,
      description="Designs a balanced 60-minute Golden Hour strength + cardio plan.",
      instruction=ARCHITECT_INSTRUCTION,
      include_contents="none",
      output_schema=GoldenHourPlan,
      output_key="draft_plan",
      generate_content_config=_safety_content_config(temperature=0.3),
  )

  recovery_and_balance_critic = LlmAgent(
      name="recovery_and_balance_critic",
      model=cfg.models.fast_router_model,
      description="Audits schedule fit, 60-min pacing, muscle recovery, and soreness safety.",
      instruction=CRITIC_INSTRUCTION,
      include_contents="none",
      output_schema=RitualBalanceVerdict,
      output_key="critique_verdict",
      generate_content_config=_safety_content_config(temperature=0.0),
  )

  ritual_plan_refiner = LlmAgent(
      name="ritual_plan_refiner",
      model=cfg.models.architect_model,
      description="Applies critic revisions or exits loop cleanly once approved.",
      instruction=REFINER_INSTRUCTION,
      include_contents="none",
      tools=[approve_and_exit_refinement_loop],
      output_key="refiner_note",
      generate_content_config=_safety_content_config(temperature=0.2),
      before_tool_callback=before_tool_intent_callback,
      after_tool_callback=after_tool_outcome_callback,
      on_tool_error_callback=on_tool_error_recovery_callback,
  )

  recovery_refinement_loop = LoopAgent(
      name="recovery_refinement_loop",
      description="Iteratively critiques and refines the Golden Hour ritual until balanced.",
      sub_agents=[recovery_and_balance_critic, ritual_plan_refiner],
      max_iterations=2,
  )

  ritual_design_pipeline = SequentialAgent(
      name="ritual_design_pipeline",
      description="Drafts the Golden Hour plan and verifies recovery and schedule fit.",
      sub_agents=[golden_hour_architect, recovery_refinement_loop],
  )

  # Parent workflow chaining parallel research straight into planning + critique
  # so control never stalls after ParallelAgent completes.
  golden_hour_planning_workflow = SequentialAgent(
      name="golden_hour_planning_workflow",
      description=(
          "Runs parallel strength/cardio/schedule research, then synthesizes"
          " and critiques a balanced 60-minute Golden Hour plan."
      ),
      sub_agents=[ritual_research_crew, ritual_design_pipeline],
  )

  # 3. High-stakes calendar commitment specialist with HITL confirmation stops.
  schedule_commitment_specialist = LlmAgent(
      name="schedule_commitment_specialist",
      model=cfg.models.curator_model,
      description=(
          "Commits or clears Golden Hour weekly calendar blocks only after"
          " explicit user confirmation."
      ),
      instruction=COMMITMENT_SPECIALIST_INSTRUCTION,
      tools=[commit_golden_hour_schedule_tool, clear_golden_hour_schedule_tool],
      generate_content_config=_safety_content_config(temperature=0.0),
      before_tool_callback=before_tool_intent_callback,
      after_tool_callback=after_tool_outcome_callback,
      on_tool_error_callback=on_tool_error_recovery_callback,
  )

  # 4. Root Golden Hour Concierge (Flash-Lite for warm, fast routing & check-ins).
  concierge = LlmAgent(
      name="golden_hour_concierge",
      model=cfg.models.fast_router_model,
      description="Warm Golden Hour ritual host for strength + cardio planning and check-ins.",
      instruction=CONCIERGE_INSTRUCTION,
      tools=[log_workout_checkin, save_ritual_preference, PreloadMemoryTool()],
      sub_agents=[
          golden_hour_planning_workflow,
          schedule_commitment_specialist,
      ],
      generate_content_config=_safety_content_config(temperature=0.3),
      before_tool_callback=before_tool_intent_callback,
      after_tool_callback=after_tool_outcome_callback,
      on_tool_error_callback=on_tool_error_recovery_callback,
      after_agent_callback=after_agent_async_memory_callback,
  )

  # 5. Production ADK App with compaction, context caching, resumability, & plugins.
  adk_app = App(
      name=cfg.app_name,
      root_agent=concierge,
      events_compaction_config=EventsCompactionConfig(
          compaction_interval=5,
          overlap_size=1,
          token_threshold=12000,
          event_retention_size=6,
      ),
      context_cache_config=ContextCacheConfig(
          cache_intervals=10,
          ttl_seconds=1800,
          min_tokens=2048,
      ),
      resumability_config=ResumabilityConfig(is_resumable=True),
      plugins=[
          GlobalInstructionPlugin(global_instruction=GLOBAL_CONSTITUTION),
          GoldenHourPolicyPlugin(
              max_session_duration_minutes=cfg.max_session_duration_minutes,
              max_sessions_per_week=cfg.max_sessions_per_week,
              project_id=cfg.gcp_project_id,
              location=cfg.gcp_location,
              enable_cloud_dlp=cfg.enable_cloud_dlp,
              enable_model_armor=cfg.enable_model_armor,
              model_armor_template_id=cfg.model_armor_template_id,
          ),
          ReflectAndRetryToolPlugin(
              max_retries=2,
              throw_exception_if_retry_exceeded=False,
          ),
          LoggingPlugin(),
      ],
  )
  return concierge, adk_app


def create_persistent_runner(config: AppConfig | None = None) -> Runner:
  """Creates an ADK Runner backed by persistent session and memory services."""
  cfg = config or load_config()
  _, adk_app = build_agent_app(cfg)
  return Runner(
      app=adk_app,
      session_service=build_session_service(cfg),
      memory_service=build_memory_service(cfg),
  )


root_agent, app = build_agent_app()
