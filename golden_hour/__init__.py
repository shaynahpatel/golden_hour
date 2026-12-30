"""Golden Hour — a warm, restorative strength + cardio ADK ritual concierge."""

from __future__ import annotations

from typing import Any

__all__ = ["app", "root_agent"]


def __getattr__(name: str) -> Any:
  """Lazily exposes ``app`` and ``root_agent`` for ADK CLI discovery."""
  if name in {"app", "root_agent"}:
    from golden_hour import agent  # pylint: disable=g-import-not-at-top

    return getattr(agent, name)
  raise AttributeError(f"module 'golden_hour' has no attribute {name!r}")
