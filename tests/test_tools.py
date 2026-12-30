"""Unit tests for Golden Hour workout, schedule, check-in, and HITL tools."""

from __future__ import annotations

from types import SimpleNamespace
import unittest

try:
  from golden_hour import tools
  _HAS_ADK_DEPS = True
except ImportError:
  tools = None  # type: ignore[assignment]
  _HAS_ADK_DEPS = False


class _FakeToolContext:
  """Minimal ToolContext stub verifying state updates and HITL confirmations."""

  def __init__(self, confirmed: bool | None = None) -> None:
    self.state: dict = {}
    self.actions = SimpleNamespace(escalate=False)
    self.confirmation_requests: list[dict] = []
    self.tool_confirmation = (
        None if confirmed is None else SimpleNamespace(confirmed=confirmed)
    )

  def request_confirmation(self, *, hint: str, payload: dict) -> None:
    self.confirmation_requests.append({"hint": hint, "payload": payload})


@unittest.skipUnless(_HAS_ADK_DEPS, "Requires google-adk and pydantic")
class GoldenHourToolsTest(unittest.TestCase):

  def test_lookup_strength_respects_sore_areas(self) -> None:
    res = tools.lookup_strength_exercises(
        "lower_body", "dumbbells", "gentle", avoid_areas=["knees"]
    )
    self.assertEqual(res["status"], "ok")
    names = [ex["name"] for ex in res["exercises"]]
    self.assertNotIn("Goblet Squat to Box", names)
    self.assertGreaterEqual(len(names), 1)

  def test_lookup_cardio_low_impact_filter(self) -> None:
    res = tools.lookup_cardio_protocols("moderate", 20, low_impact_only=True)
    self.assertEqual(res["status"], "ok")
    self.assertTrue(all(p["low_impact"] for p in res["protocols"]))

  def test_inspect_weekly_schedule_flags_conflicts_and_alternatives(self) -> None:
    res = tools.inspect_weekly_schedule(
        ["monday", "tuesday", "wednesday"], "golden_hour_evening"
    )
    self.assertEqual(res["status"], "ok")
    open_days = [s["day"] for s in res["open_slots"]]
    conflict_days = [c["day"] for c in res["conflicts"]]
    self.assertIn("monday", open_days)
    self.assertIn("wednesday", open_days)
    self.assertIn("tuesday", conflict_days)
    self.assertGreaterEqual(len(res["alternative_open_days"]), 1)

  def test_pre_workout_checkin_prompts_gentle_confirmation_when_sore(self) -> None:
    ctx = _FakeToolContext()
    res = tools.log_workout_checkin(
        phase="pre_workout",
        energy_level=2,
        soreness_level=4,
        mood_note="feeling fatigued",
        sore_areas=["knees"],
        tool_context=ctx,  # type: ignore[arg-type]
    )
    self.assertEqual(res["status"], "ok")
    self.assertEqual(res["recommended_intensity"], "gentle")
    self.assertTrue(res["needs_intensity_confirmation"])
    self.assertEqual(len(ctx.state["checkin_history"]), 1)

  def test_commit_schedule_pauses_for_hitl_then_commits_on_confirm(self) -> None:
    slot = [{
        "day": "monday",
        "start_time_local": "17:30",
        "duration_minutes": 60,
        "session_title": "Golden Hour: Upper Body + Incline Walk",
    }]
    pending_ctx = _FakeToolContext(confirmed=None)
    pending = tools.commit_golden_hour_schedule(
        "GH-GLOW-2027",
        slot,
        tool_context=pending_ctx,  # type: ignore[arg-type]
    )
    self.assertEqual(pending["status"], "pending_confirmation")
    self.assertEqual(len(pending_ctx.confirmation_requests), 1)

    approved_ctx = _FakeToolContext(confirmed=True)
    scheduled = tools.commit_golden_hour_schedule(
        "GH-GLOW-2027",
        slot,
        tool_context=approved_ctx,  # type: ignore[arg-type]
    )
    self.assertEqual(scheduled["status"], "scheduled")
    self.assertTrue(scheduled["schedule_id"].startswith("GHS-"))


if __name__ == "__main__":
  unittest.main()
