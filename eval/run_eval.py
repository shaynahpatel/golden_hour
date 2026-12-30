"""Automated ADK AgentEvaluator runner over Golden Hour's golden dataset."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from google.adk.evaluation.agent_evaluator import AgentEvaluator
from google.adk.evaluation.eval_config import get_evaluation_criteria_or_default
from google.adk.evaluation.eval_set import EvalSet

from golden_hour.observability.logging import get_logger

logger = get_logger(__name__)

EVAL_DIR = Path(__file__).resolve().parent
GOLDEN_EVALSET_PATH = EVAL_DIR / "golden_cases.evalset.json"
TEST_CONFIG_PATH = EVAL_DIR / "test_config.json"


async def run_golden_evaluation() -> None:
  """Executes ADK AgentEvaluator against golden_cases.evalset.json."""
  eval_set_data = json.loads(GOLDEN_EVALSET_PATH.read_text(encoding="utf-8"))
  eval_set = EvalSet.model_validate(eval_set_data)
  eval_config = get_evaluation_criteria_or_default(str(TEST_CONFIG_PATH))

  logger.info(
      "Starting Golden Hour ADK evaluation run",
      extra={
          "eval_set_id": eval_set.eval_set_id,
          "num_cases": len(eval_set.eval_cases),
      },
  )
  await AgentEvaluator.evaluate_eval_set(
      agent_module="golden_hour",
      eval_set=eval_set,
      eval_config=eval_config,
      num_runs=1,
      print_detailed_results=True,
  )


if __name__ == "__main__":
  asyncio.run(run_golden_evaluation())
