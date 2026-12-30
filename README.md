# Golden Hour — Strength + Cardio Ritual Planner

**Golden Hour** reframes working out from a daily chore into a warm, dedicated hour of self-care—a ritual to disconnect, nourish your body with balanced **strength training + cardio**, protect your recovery, and glow.

Built with the **Google Agent Development Kit (ADK)**, Golden Hour curates strength and cardio blocks in parallel, checks your weekly calendar so sessions land on genuinely open days, checks in on how you're feeling before and after every workout, and pauses for explicit confirmation before touching your schedule.

> **Synthetic Sample Notice:** All exercise libraries, cardio protocols, and weekly calendar fixtures in this repository are 100% synthetic toy data for demonstration.

## Multi-Agent Architecture

```text
User Message (Plan, Pre/Post Check-In, or Schedule Update)
     │
     ▼
golden_hour_concierge (LlmAgent · gemini-2.5-flash-lite)
  ├── Tools: log_workout_checkin, save_ritual_preference, PreloadMemoryTool
  ├── golden_hour_planning_workflow (SequentialAgent)
  │     ├── ritual_research_crew (ParallelAgent)
  │     │     ├── strength_movement_curator (LlmAgent · gemini-2.5-flash · lookup_strength_exercises)
  │     │     ├── cardio_flow_curator (LlmAgent · gemini-2.5-flash · lookup_cardio_protocols)
  │     │     └── schedule_alignment_scout (LlmAgent · gemini-2.5-flash · inspect_weekly_schedule)
  │     └── ritual_design_pipeline (SequentialAgent)
  │           ├── golden_hour_architect (LlmAgent · gemini-2.5-pro · output_schema=GoldenHourPlan)
  │           └── recovery_refinement_loop (LoopAgent · max_iterations=2)
  │                 ├── recovery_and_balance_critic (LlmAgent · gemini-2.5-flash-lite · output_schema=RitualBalanceVerdict)
  │                 └── ritual_plan_refiner (LlmAgent · gemini-2.5-pro · approve_and_exit_refinement_loop · output_key=refiner_note)
  └── schedule_commitment_specialist (LlmAgent · gemini-2.5-flash)
        ├── commit_golden_hour_schedule_tool (HITL confirmation predicate)
        └── clear_golden_hour_schedule_tool (HITL always required)
```

## Production AgentOps Highlights

- **Tool & Interface Design (`golden_hour/tools.py`, `golden_hour/schemas.py`)**
  - Eight domain-specific tools with Google-style docstrings (`Args:` / `Returns:`), Pydantic v2 validation (`Field`, `Enum`, `Literal`), structured `recovery_suggestion` error handling, `ReflectAndRetryToolPlugin`, and `on_tool_error_callback`.
- **Context & Memory (`golden_hour/prompts.py`, `golden_hour/agent.py`, `golden_hour/memory.py`)**
  - Golden Hour brand constitution via `GlobalInstructionPlugin` plus state templating (`{ritual_preferences?}`, `{checkin_history?}`, `{strength_options?}`, `{cardio_options?}`, `{schedule_availability?}`, `{draft_plan?}`).
  - ADK `EventsCompactionConfig` + `ContextCacheConfig` + `include_contents="none"` on stateless planner/critic sub-agents.
  - Persistent sessions via `DatabaseSessionService` (Cloud SQL PostgreSQL) or `VertexAiSessionService`, plus `VertexAiMemoryBankService` and `PreloadMemoryTool`.
  - Non-blocking background memory consolidation via `asyncio.create_task` in `after_agent_callback` and FastAPI `BackgroundTasks` in `agent_engine_app.py`.
- **Orchestration, Guardrails & HITL (`golden_hour/security/guardrails.py`, `golden_hour/tools.py`)**
  - Strategic model routing (`gemini-2.5-flash-lite` for concierge routing and critique, `gemini-2.5-flash` for parallel research and schedule tools, `gemini-2.5-pro` for holistic workout synthesis).
  - `GoldenHourPolicyPlugin` (`BasePlugin`) enforcing prompt-injection defense, wellness safety rules, optional Google Cloud Model Armor screening, tool allowlisting, healthy weekly/duration caps (max 6 sessions/week, <= 90 min/session), and Gemini `SafetySetting` thresholds.
  - Explicit human-in-the-loop stops via `FunctionTool(..., require_confirmation=...)` and `tool_context.request_confirmation(...)` with `ResumabilityConfig(is_resumable=True)` before committing or clearing calendar blocks, plus gentle-intensity confirmation when pre-workout check-ins show high soreness or low energy.
- **Observability & Privacy (`golden_hour/observability/`, `golden_hour/security/pii_redactor.py`)**
  - Structured JSON logging (Cloud Logging compatible + ADK `LoggingPlugin`, zero `print()` calls).
  - Correlated `before_tool_intent_callback` and `after_tool_outcome_callback` capturing planned intent, actual outcome, and latency under a shared `correlation_id`.
  - OpenTelemetry `TracerProvider` + `CloudTraceSpanExporter`, custom tool spans, and `AdkApp(app=app, enable_tracing=True)`.
  - Active PII/health-identifier scrubbing via Cloud DLP (`DlpServiceClient.deidentify_content`) + regex fallback wired across logs, `before_model_callback`, and async memory consolidation.
- **Evaluation, IaC & Secrets (`eval/`, `tests/`, `terraform/`, `cloudbuild.yaml`, `.github/workflows/ci.yml`)**
  - Golden ADK evaluation dataset (`eval/golden_cases.evalset.json`), thresholds (`eval/test_config.json`), `AgentEvaluator` runner (`eval/run_eval.py`), and unit tests (`tests/`).
  - Terraform IaC (`terraform/`) provisioning Cloud Run, Cloud SQL PostgreSQL, Secret Manager, Artifact Registry, GCS, and least-privilege IAM.
  - Zero hardcoded keys; secrets retrieved via `SecretManagerServiceClient.access_secret_version` and Cloud Run `--set-secrets`.

## Quickstart

```bash
cp .env.example .env
pip install -e ".[dev]"

# Run unit tests and golden eval structure checks
pytest -q

# Launch ADK Dev UI with Cloud Trace enabled
adk web . --trace_to_cloud

# Run golden ADK evaluation suite
adk eval golden_hour eval/golden_cases.evalset.json \
  --config_file_path=eval/test_config.json \
  --print_detailed_results
```

## Deployment

### Vertex AI Agent Engine (ADK CLI)

```bash
adk deploy agent_engine \
  --project="${GOOGLE_CLOUD_PROJECT}" \
  --region="${GOOGLE_CLOUD_LOCATION:-us-central1}" \
  --display_name="Golden Hour Exercise Ritual Agent" \
  --trace_to_cloud \
  golden_hour
```

### Terraform + Cloud Build (Cloud Run & Cloud SQL)

```bash
cd terraform
terraform init
terraform apply -var="project_id=${GOOGLE_CLOUD_PROJECT}" -var="region=us-central1"

cd ..
gcloud builds submit --config=cloudbuild.yaml
```
