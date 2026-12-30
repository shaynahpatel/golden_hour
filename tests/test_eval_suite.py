"""Offline validation of Golden Hour's golden evalset and threshold config."""

from __future__ import annotations

import json
from pathlib import Path
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
EVALSET_PATH = REPO_ROOT / "eval" / "golden_cases.evalset.json"
CONFIG_PATH = REPO_ROOT / "eval" / "test_config.json"


class GoldenEvalSuiteStructureTest(unittest.TestCase):

  def test_evalset_cases_reference_registered_golden_hour_tools(self) -> None:
    data = json.loads(EVALSET_PATH.read_text(encoding="utf-8"))
    self.assertEqual(data["eval_set_id"], "golden_hour_golden_v1")
    self.assertGreaterEqual(len(data["eval_cases"]), 5)

    known_tools = {
        "lookup_strength_exercises",
        "lookup_cardio_protocols",
        "inspect_weekly_schedule",
        "log_workout_checkin",
        "save_ritual_preference",
        "approve_and_exit_refinement_loop",
        "commit_golden_hour_schedule",
        "clear_golden_hour_schedule",
    }
    for case in data["eval_cases"]:
      self.assertTrue(case["eval_id"])
      for turn in case["conversation"]:
        for tool_use in turn["intermediate_data"]["tool_uses"]:
          self.assertIn(tool_use["name"], known_tools)

  def test_eval_thresholds_configured(self) -> None:
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    criteria = cfg["criteria"]
    trajectory = criteria["tool_trajectory_avg_score"]
    self.assertIsInstance(trajectory, dict)
    self.assertGreaterEqual(trajectory["threshold"], 0.8)
    self.assertEqual(trajectory["match_type"], "ANY_ORDER")
    self.assertGreaterEqual(criteria["response_match_score"], 0.65)


if __name__ == "__main__":
  unittest.main()
