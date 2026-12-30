"""Domain-specific ADK tools for Golden Hour: strength + cardio curation,
weekly schedule checks, pre/post-workout check-ins, and HITL calendar commits.
"""

from __future__ import annotations

import hashlib
from typing import Any

from google.adk.tools import FunctionTool
from google.adk.tools import ToolContext
from pydantic import ValidationError

from golden_hour.observability.logging import get_logger
from golden_hour.observability.tracing import trace_span
from golden_hour.schemas import CardioLookupRequest
from golden_hour.schemas import CheckInPhase
from golden_hour.schemas import EquipmentProfile
from golden_hour.schemas import IntensityLevel
from golden_hour.schemas import MuscleFocus
from golden_hour.schemas import ScheduleCommitRequest
from golden_hour.schemas import ScheduleInspectionRequest
from golden_hour.schemas import StrengthLookupRequest
from golden_hour.schemas import Weekday
from golden_hour.schemas import WorkoutCheckInRequest

logger = get_logger(__name__)

# 100% synthetic exercise & cardio library for educational demonstration.
_STRENGTH_LIBRARY: dict[MuscleFocus, list[dict[str, Any]]] = {
    MuscleFocus.UPPER_BODY: [
        {
            "name": "Incline Dumbbell Chest Press",
            "equipment": {EquipmentProfile.DUMBBELLS, EquipmentProfile.FULL_GYM},
            "stress_areas": {"shoulders", "wrists"},
            "sets": 3,
            "reps_or_seconds": "10-12 reps",
            "rest_seconds": 60,
            "mindful_cue": "Exhale smoothly as you press; keep shoulder blades softly anchored.",
        },
        {
            "name": "Single-Arm Supported Dumbbell Row",
            "equipment": {EquipmentProfile.DUMBBELLS, EquipmentProfile.FULL_GYM},
            "stress_areas": {"lower_back"},
            "sets": 3,
            "reps_or_seconds": "10 reps/side",
            "rest_seconds": 60,
            "mindful_cue": "Draw elbow toward your hip and pause for a calm breath at the top.",
        },
        {
            "name": "Tempo Push-Ups (Elevated or Floor)",
            "equipment": {
                EquipmentProfile.BODYWEIGHT,
                EquipmentProfile.DUMBBELLS,
                EquipmentProfile.FULL_GYM,
            },
            "stress_areas": {"wrists", "shoulders"},
            "sets": 3,
            "reps_or_seconds": "8-12 reps",
            "rest_seconds": 60,
            "mindful_cue": "Lower for a steady 3-count; elevate hands on a bench if energy is gentle.",
        },
        {
            "name": "Seated Neutral-Grip Overhead Press",
            "equipment": {EquipmentProfile.DUMBBELLS, EquipmentProfile.FULL_GYM},
            "stress_areas": {"shoulders"},
            "sets": 3,
            "reps_or_seconds": "10 reps",
            "rest_seconds": 60,
            "mindful_cue": "Keep ribs stacked over hips and avoid shrugging toward your ears.",
        },
        {
            "name": "Prone Y-T-W Scapular Raises",
            "equipment": {
                EquipmentProfile.BODYWEIGHT,
                EquipmentProfile.DUMBBELLS,
                EquipmentProfile.FULL_GYM,
            },
            "stress_areas": set(),
            "sets": 3,
            "reps_or_seconds": "12 slow reps",
            "rest_seconds": 45,
            "mindful_cue": "Move slowly with light control to open posture after desk work.",
        },
    ],
    MuscleFocus.LOWER_BODY: [
        {
            "name": "Goblet Squat to Box",
            "equipment": {EquipmentProfile.DUMBBELLS, EquipmentProfile.FULL_GYM},
            "stress_areas": {"knees"},
            "sets": 3,
            "reps_or_seconds": "10-12 reps",
            "rest_seconds": 75,
            "mindful_cue": "Sit back with even weight through your feet and stand tall with control.",
        },
        {
            "name": "Dumbbell Romanian Deadlift",
            "equipment": {EquipmentProfile.DUMBBELLS, EquipmentProfile.FULL_GYM},
            "stress_areas": {"hamstrings", "lower_back"},
            "sets": 3,
            "reps_or_seconds": "10 reps",
            "rest_seconds": 75,
            "mindful_cue": "Hinge smoothly from the hips with soft knees and a proud chest.",
        },
        {
            "name": "Glute Bridge March",
            "equipment": {
                EquipmentProfile.BODYWEIGHT,
                EquipmentProfile.DUMBBELLS,
                EquipmentProfile.FULL_GYM,
            },
            "stress_areas": set(),
            "sets": 3,
            "reps_or_seconds": "12 reps/side",
            "rest_seconds": 45,
            "mindful_cue": "Keep hips level and lifted while alternating slow, steady knee drives.",
        },
        {
            "name": "Reverse Lunge with Knee Drive",
            "equipment": {
                EquipmentProfile.BODYWEIGHT,
                EquipmentProfile.DUMBBELLS,
                EquipmentProfile.FULL_GYM,
            },
            "stress_areas": {"knees", "quads"},
            "sets": 3,
            "reps_or_seconds": "8-10 reps/side",
            "rest_seconds": 60,
            "mindful_cue": "Step back softly so your front shin stays stacked and balanced.",
        },
        {
            "name": "Standing Calf Raise (Slow Tempo)",
            "equipment": {
                EquipmentProfile.BODYWEIGHT,
                EquipmentProfile.DUMBBELLS,
                EquipmentProfile.FULL_GYM,
            },
            "stress_areas": {"ankles"},
            "sets": 3,
            "reps_or_seconds": "15 reps",
            "rest_seconds": 45,
            "mindful_cue": "Pause two seconds at the top and lower smoothly with control.",
        },
    ],
    MuscleFocus.FULL_BODY: [
        {
            "name": "Dumbbell Thruster (Squat to Press)",
            "equipment": {EquipmentProfile.DUMBBELLS, EquipmentProfile.FULL_GYM},
            "stress_areas": {"knees", "shoulders"},
            "sets": 3,
            "reps_or_seconds": "10 reps",
            "rest_seconds": 75,
            "mindful_cue": "Use the calm momentum from your legs to float the weights overhead.",
        },
        {
            "name": "Renegade Row (Elevated or Mat)",
            "equipment": {EquipmentProfile.DUMBBELLS, EquipmentProfile.FULL_GYM},
            "stress_areas": {"wrists"},
            "sets": 3,
            "reps_or_seconds": "8 reps/side",
            "rest_seconds": 60,
            "mindful_cue": "Widen your stance for steady hips and breathe evenly on every pull.",
        },
        {
            "name": "Bodyweight Tempo Squat + Reach",
            "equipment": {
                EquipmentProfile.BODYWEIGHT,
                EquipmentProfile.DUMBBELLS,
                EquipmentProfile.FULL_GYM,
            },
            "stress_areas": {"knees"},
            "sets": 3,
            "reps_or_seconds": "12 reps",
            "rest_seconds": 45,
            "mindful_cue": "Sync your inhale on the descent and exhale as you rise and lengthen.",
        },
        {
            "name": "Dead Bug Core Press",
            "equipment": {
                EquipmentProfile.BODYWEIGHT,
                EquipmentProfile.DUMBBELLS,
                EquipmentProfile.FULL_GYM,
            },
            "stress_areas": set(),
            "sets": 3,
            "reps_or_seconds": "10 reps/side",
            "rest_seconds": 45,
            "mindful_cue": "Keep your lower back grounded softly into the mat as limbs extend.",
        },
    ],
    MuscleFocus.CORE_AND_GLUTES: [
        {
            "name": "Weighted Hip Thrust",
            "equipment": {EquipmentProfile.DUMBBELLS, EquipmentProfile.FULL_GYM},
            "stress_areas": set(),
            "sets": 3,
            "reps_or_seconds": "12 reps",
            "rest_seconds": 60,
            "mindful_cue": "Tuck chin lightly and squeeze glutes with a full pause at the top.",
        },
        {
            "name": "Forearm Plank with Slow Hip Taps",
            "equipment": {
                EquipmentProfile.BODYWEIGHT,
                EquipmentProfile.DUMBBELLS,
                EquipmentProfile.FULL_GYM,
            },
            "stress_areas": {"shoulders"},
            "sets": 3,
            "reps_or_seconds": "40 seconds",
            "rest_seconds": 45,
            "mindful_cue": "Lengthen from crown to heels and breathe steadily through your nose.",
        },
        {
            "name": "Pallof Press or Tall-Kneeling Halo",
            "equipment": {EquipmentProfile.DUMBBELLS, EquipmentProfile.FULL_GYM},
            "stress_areas": set(),
            "sets": 3,
            "reps_or_seconds": "10 reps/side",
            "rest_seconds": 45,
            "mindful_cue": "Resist rotation with a calm, braced core throughout each smooth rep.",
        },
        {
            "name": "Side-Lying Clamshell + Leg Lift",
            "equipment": {
                EquipmentProfile.BODYWEIGHT,
                EquipmentProfile.DUMBBELLS,
                EquipmentProfile.FULL_GYM,
            },
            "stress_areas": set(),
            "sets": 3,
            "reps_or_seconds": "15 reps/side",
            "rest_seconds": 30,
            "mindful_cue": "Move slowly without rolling your top hip backward.",
        },
    ],
}

_CARDIO_PROTOCOLS: list[dict[str, Any]] = [
    {
        "protocol_id": "zone2_golden_incline_walk",
        "name": "Sunset Incline Walk (Zone 2)",
        "intensity": IntensityLevel.GENTLE,
        "low_impact": True,
        "recommended_minutes": 20,
        "structure": "5 min easy warm pace + 12 min steady 6-8% incline conversational walk + 3 min flat stroll.",
        "vibe_note": "Restorative, joint-friendly aerobic glow—ideal when soreness is elevated.",
    },
    {
        "protocol_id": "rhythmic_cycling_tempo",
        "name": "Rhythmic Cycling Endurance Flow",
        "intensity": IntensityLevel.MODERATE,
        "low_impact": True,
        "recommended_minutes": 20,
        "structure": "4 min warm spin + 4 rounds of (3 min steady Zone 2-3 climb, 1 min easy float) + 4 min unwind.",
        "vibe_note": "Smooth cardiovascular endurance with zero impact on knees and ankles.",
    },
    {
        "protocol_id": "steady_outdoor_stride",
        "name": "Golden Hour Outdoor Tempo Stride",
        "intensity": IntensityLevel.MODERATE,
        "low_impact": False,
        "recommended_minutes": 20,
        "structure": "5 min brisk walk/jog warm-up + 10 min comfortable-hard tempo run + 5 min cool-down walk.",
        "vibe_note": "Uplifting outdoor conditioning that pairs naturally with upper-body strength.",
    },
    {
        "protocol_id": "spark_intervals_rower_or_bike",
        "name": "Radiant Intervals (Rower or Bike)",
        "intensity": IntensityLevel.ENERGIZED,
        "low_impact": True,
        "recommended_minutes": 18,
        "structure": "4 min easy build + 8 rounds of (45s brisk push / 45s recovery float) + 2 min gentle spin.",
        "vibe_note": "Crisp anaerobic boost that builds stamina without draining the rest of your evening.",
    },
]

# Synthetic weekly calendar commitments (100% toy schedule; no real user data).
_SYNTHETIC_CALENDAR_BUSY: dict[Weekday, dict[str, list[str]]] = {
    Weekday.MONDAY: {
        "morning": ["08:30-09:30 Standup & Sync"],
        "midday": [],
        "golden_hour_evening": [],
    },
    Weekday.TUESDAY: {
        "morning": [],
        "midday": ["12:00-13:00 Lunch Workshop"],
        "golden_hour_evening": ["17:30-18:30 Team Dinner / Social"],
    },
    Weekday.WEDNESDAY: {
        "morning": [],
        "midday": [],
        "golden_hour_evening": [],
    },
    Weekday.THURSDAY: {
        "morning": ["08:00-09:00 Early Errand"],
        "midday": [],
        "golden_hour_evening": [],
    },
    Weekday.FRIDAY: {
        "morning": [],
        "midday": [],
        "golden_hour_evening": ["18:00-20:00 Dinner Plans"],
    },
    Weekday.SATURDAY: {
        "morning": [],
        "midday": [],
        "golden_hour_evening": [],
    },
    Weekday.SUNDAY: {
        "morning": [],
        "midday": [],
        "golden_hour_evening": [],
    },
}

_WINDOW_DEFAULT_START: dict[str, str] = {
    "morning": "07:00",
    "midday": "12:00",
    "golden_hour_evening": "17:30",
}

# Synthetic calendar store for committed Golden Hour blocks.
_COMMITTED_CALENDAR_PLANS: dict[str, dict[str, Any]] = {}


def lookup_strength_exercises(
    muscle_focus: str,
    equipment: str = "dumbbells",
    intensity: str = "moderate",
    avoid_areas: list[str] | None = None,
) -> dict[str, Any]:
  """Curates synthetic strength exercises tailored to focus, gear, and soreness.

  Use this tool during workout planning to retrieve form-cued strength
  movements that match available equipment while protecting sore joints or
  muscles reported in a user's check-in.

  Args:
    muscle_focus: Target muscle split ("upper_body", "lower_body",
      "full_body", or "core_and_glutes").
    equipment: Equipment available ("bodyweight", "dumbbells", or "full_gym").
      Defaults to "dumbbells".
    intensity: Desired effort level ("gentle", "moderate", or "energized").
      Defaults to "moderate".
    avoid_areas: Optional list of sore body areas to avoid loading (e.g.,
      ["knees", "shoulders"]).

  Returns:
    A dictionary with ``status`` ("ok" or "error"). On success, includes
    ``muscle_focus``, ``equipment``, ``intensity``, and ``exercises`` (list of
    sets/reps/rest/cues). On failure, returns ``recovery_suggestion``.
  """
  with trace_span(
      "tool.lookup_strength_exercises",
      {"muscle_focus": muscle_focus, "equipment": equipment},
  ):
    try:
      req = StrengthLookupRequest(
          muscle_focus=MuscleFocus(muscle_focus.strip().lower()),
          equipment=EquipmentProfile(equipment.strip().lower()),
          intensity=IntensityLevel(intensity.strip().lower()),
          avoid_areas=[a.strip().lower() for a in (avoid_areas or []) if a.strip()],
      )
    except (ValidationError, ValueError) as exc:
      return {
          "status": "error",
          "error_code": "INVALID_STRENGTH_LOOKUP",
          "error_message": f"Invalid strength lookup arguments: {exc}",
          "recovery_suggestion": (
              "Use muscle_focus in ['upper_body', 'lower_body', 'full_body',"
              " 'core_and_glutes'], equipment in ['bodyweight', 'dumbbells',"
              " 'full_gym'], and intensity in ['gentle', 'moderate',"
              " 'energized']."
          ),
      }

    avoid_set = set(req.avoid_areas)
    candidates = _STRENGTH_LIBRARY[req.muscle_focus]
    selected = []
    for item in candidates:
      if req.equipment not in item["equipment"]:
        continue
      if avoid_set and (item["stress_areas"] & avoid_set):
        continue
      sets = max(2, item["sets"] - 1) if req.intensity == IntensityLevel.GENTLE else item["sets"]
      if req.intensity == IntensityLevel.ENERGIZED:
        sets = min(4, item["sets"] + 1)
      selected.append({
          "name": item["name"],
          "sets": sets,
          "reps_or_seconds": item["reps_or_seconds"],
          "rest_seconds": item["rest_seconds"],
          "mindful_cue": item["mindful_cue"],
      })

    if not selected:
      return {
          "status": "error",
          "error_code": "NO_SAFE_EXERCISES_MATCHED",
          "error_message": (
              f"No {req.muscle_focus.value} exercises matched equipment="
              f"'{req.equipment.value}' while avoiding {sorted(avoid_set)}."
          ),
          "recovery_suggestion": (
              "Suggest switching muscle_focus to 'core_and_glutes' or"
              " 'upper_body' (or using 'bodyweight' mobility work) to give sore"
              " areas restorative space."
          ),
      }

    return {
        "status": "ok",
        "muscle_focus": req.muscle_focus.value,
        "equipment": req.equipment.value,
        "intensity": req.intensity.value,
        "avoided_areas": sorted(avoid_set),
        "exercises": selected,
    }


def lookup_cardio_protocols(
    intensity: str = "moderate",
    duration_minutes: int = 20,
    low_impact_only: bool = False,
) -> dict[str, Any]:
  """Selects synthetic cardio conditioning blocks matched to energy and impact.

  Use this tool alongside strength curation to pair strength work with a
  complementary cardio protocol that fits smoothly inside a 60-minute Golden
  Hour ritual.

  Args:
    intensity: Target cardio effort ("gentle", "moderate", or "energized").
      Defaults to "moderate".
    duration_minutes: Desired cardio block duration in minutes (10 to 45).
      Defaults to 20.
    low_impact_only: Set True for joint-friendly options (incline walk, bike,
      or rower) when soreness or knee/ankle sensitivity is noted.

  Returns:
    A dictionary with ``status`` ("ok" or "error") and matching ``protocols``
    adjusted to ``duration_minutes``, or ``recovery_suggestion`` on error.
  """
  with trace_span(
      "tool.lookup_cardio_protocols",
      {"intensity": intensity, "duration_minutes": duration_minutes},
  ):
    try:
      req = CardioLookupRequest(
          intensity=IntensityLevel(intensity.strip().lower()),
          duration_minutes=duration_minutes,
          low_impact_only=low_impact_only,
      )
    except (ValidationError, ValueError) as exc:
      return {
          "status": "error",
          "error_code": "INVALID_CARDIO_LOOKUP",
          "error_message": f"Invalid cardio lookup arguments: {exc}",
          "recovery_suggestion": (
              "Provide intensity in ['gentle', 'moderate', 'energized'] and"
              " duration_minutes between 10 and 45."
          ),
      }

    matches = []
    for item in _CARDIO_PROTOCOLS:
      if req.low_impact_only and not item["low_impact"]:
        continue
      if item["intensity"] == req.intensity or (
          req.intensity == IntensityLevel.MODERATE
          and item["intensity"] == IntensityLevel.GENTLE
      ):
        matches.append({
            "protocol_id": item["protocol_id"],
            "name": item["name"],
            "intensity": item["intensity"].value,
            "low_impact": item["low_impact"],
            "duration_minutes": req.duration_minutes,
            "structure": item["structure"],
            "vibe_note": item["vibe_note"],
        })

    if not matches:
      return {
          "status": "error",
          "error_code": "NO_CARDIO_MATCH",
          "error_message": (
              f"No cardio protocol matched intensity='{req.intensity.value}'"
              f" with low_impact_only={req.low_impact_only}."
          ),
          "recovery_suggestion": (
              "Try intensity='gentle' or 'moderate' with low_impact_only=True"
              " for a restorative Golden Hour incline walk or cycling flow."
          ),
      }

    return {
        "status": "ok",
        "intensity": req.intensity.value,
        "duration_minutes": req.duration_minutes,
        "protocols": matches,
    }


def inspect_weekly_schedule(
    preferred_days: list[str],
    preferred_window: str = "golden_hour_evening",
) -> dict[str, Any]:
  """Checks the user's synthetic weekly calendar to verify Golden Hour fit.

  Use this tool before drafting or committing a weekly plan so workout days
  align with genuine open 60-minute windows instead of clashing with existing
  commitments.

  Args:
    preferred_days: List of desired weekdays (e.g., ["monday", "wednesday",
      "friday", "saturday"]).
    preferred_window: Preferred time of day ("morning", "midday", or
      "golden_hour_evening"). Defaults to "golden_hour_evening".

  Returns:
    A dictionary with ``status`` ("ok" or "error"), ``open_slots`` (conflict-
    free days + suggested start times), ``conflicts`` (days with clashes), and
    ``alternative_open_days`` for easy rescheduling.
  """
  with trace_span(
      "tool.inspect_weekly_schedule",
      {"preferred_window": preferred_window, "days_count": len(preferred_days)},
  ):
    try:
      normalized_days = [Weekday(d.strip().lower()) for d in preferred_days]
      req = ScheduleInspectionRequest(
          preferred_days=normalized_days,
          preferred_window=preferred_window.strip().lower(),  # type: ignore[arg-type]
      )
    except (ValidationError, ValueError) as exc:
      return {
          "status": "error",
          "error_code": "INVALID_SCHEDULE_QUERY",
          "error_message": f"Invalid schedule check parameters: {exc}",
          "recovery_suggestion": (
              "Pass 1-6 lowercase weekday names (monday..sunday) and"
              " preferred_window in ['morning', 'midday',"
              " 'golden_hour_evening']."
          ),
      }

    open_slots = []
    conflicts = []
    suggested_start = _WINDOW_DEFAULT_START[req.preferred_window]
    for day in req.preferred_days:
      busy_items = _SYNTHETIC_CALENDAR_BUSY[day][req.preferred_window]
      if busy_items:
        conflicts.append({
            "day": day.value,
            "window": req.preferred_window,
            "existing_events": busy_items,
        })
      else:
        open_slots.append({
            "day": day.value,
            "window": req.preferred_window,
            "suggested_start_time_local": suggested_start,
            "duration_minutes": 60,
        })

    requested_set = set(req.preferred_days)
    alternatives = [
        {
            "day": day.value,
            "window": req.preferred_window,
            "suggested_start_time_local": suggested_start,
        }
        for day in Weekday
        if day not in requested_set
        and not _SYNTHETIC_CALENDAR_BUSY[day][req.preferred_window]
    ]

    return {
        "status": "ok",
        "preferred_window": req.preferred_window,
        "open_slots": open_slots,
        "conflicts": conflicts,
        "alternative_open_days": alternatives,
    }


def log_workout_checkin(
    phase: str,
    energy_level: int,
    soreness_level: int,
    mood_note: str,
    sore_areas: list[str] | None = None,
    tool_context: ToolContext | None = None,
) -> dict[str, Any]:
  """Logs a pre-workout or post-workout feeling check-in and readiness signal.

  Use this tool whenever the user checks in before starting their Golden Hour
  (to tailor intensity and protect sore areas) or afterward (to capture how
  their body and mood feel and guide recovery).

  Args:
    phase: Timing of the check-in ("pre_workout" or "post_workout").
    energy_level: Self-reported energy score from 1 (drained) to 5 (energized).
    soreness_level: Self-reported soreness score from 1 (fresh) to 5 (very sore).
    mood_note: Brief reflection on how the user is feeling.
    sore_areas: Optional list of tight or sore muscle groups (e.g., ["legs"]).
    tool_context: ADK ToolContext used to store check-in history in state.

  Returns:
    A dictionary with ``status`` ("ok" or "error"), ``recommended_intensity``,
    ``needs_intensity_confirmation`` (True if pre-workout fatigue/soreness is
    high so the host asks before pushing), and ``reflection_guidance``.
  """
  with trace_span(
      "tool.log_workout_checkin",
      {"phase": phase, "energy": energy_level, "soreness": soreness_level},
  ):
    try:
      req = WorkoutCheckInRequest(
          phase=CheckInPhase(phase.strip().lower()),
          energy_level=energy_level,
          soreness_level=soreness_level,
          mood_note=mood_note.strip(),
          sore_areas=[a.strip().lower() for a in (sore_areas or []) if a.strip()],
      )
    except (ValidationError, ValueError) as exc:
      return {
          "status": "error",
          "error_code": "INVALID_CHECKIN_INPUT",
          "error_message": f"Check-in input failed validation: {exc}",
          "recovery_suggestion": (
              "Provide phase ('pre_workout' or 'post_workout'), energy_level"
              " 1-5, soreness_level 1-5, and a short mood_note."
          ),
      }

    try:
      if req.energy_level <= 2 or req.soreness_level >= 4:
        recommended = IntensityLevel.GENTLE.value
        needs_confirm = req.phase == CheckInPhase.PRE_WORKOUT
        guidance = (
            "Your body is asking for gentleness today—recommend dialing down to"
            " low-impact Zone 2 movement and lighter mobility-focused strength."
            if req.phase == CheckInPhase.PRE_WORKOUT
            else "Honor that effort with hydration, extra stretching, and a"
            " restorative rest day before heavy lifting."
        )
      elif req.energy_level >= 4 and req.soreness_level <= 2:
        recommended = IntensityLevel.ENERGIZED.value
        needs_confirm = False
        guidance = (
            "You're feeling bright and ready—great day for progressive strength"
            " sets plus a lively cardio finisher."
            if req.phase == CheckInPhase.PRE_WORKOUT
            else "Love that post-Golden Hour glow! Note which exercises felt"
            " strongest so we can build gently next week."
        )
      else:
        recommended = IntensityLevel.MODERATE.value
        needs_confirm = False
        guidance = (
            "Balanced energy today—a steady strength block paired with Zone 2-3"
            " cardio will feel grounding."
            if req.phase == CheckInPhase.PRE_WORKOUT
            else "Wonderful consistency—take 5 quiet minutes to hydrate and"
            " celebrate showing up for yourself."
        )

      entry = {
          "phase": req.phase.value,
          "energy_level": req.energy_level,
          "soreness_level": req.soreness_level,
          "mood_note": req.mood_note,
          "sore_areas": req.sore_areas,
          "recommended_intensity": recommended,
      }
      if tool_context is not None:
        history = list(tool_context.state.get("checkin_history") or [])
        history.append(entry)
        tool_context.state["checkin_history"] = history[-10:]

      return {
          "status": "ok",
          "checkin": entry,
          "recommended_intensity": recommended,
          "needs_intensity_confirmation": needs_confirm,
          "reflection_guidance": guidance,
      }
    except Exception as exc:  # noqa: BLE001
      logger.warning(
          "Failed to store workout check-in",
          extra={"phase": phase, "error": str(exc)},
      )
      return {
          "status": "error",
          "error_code": "CHECKIN_SAVE_FAILED",
          "error_message": f"Could not store check-in: {exc}",
          "recovery_suggestion": (
              "Retry log_workout_checkin once or reflect the user's energy"
              " directly in the current workout adjustment."
          ),
      }


def save_ritual_preference(
    preference_key: str,
    preference_value: str,
    tool_context: ToolContext,
) -> dict[str, Any]:
  """Saves a durable Golden Hour ritual preference into persistent state.

  Use this tool when the user shares their equipment setup, preferred time of
  day, weekly workout frequency, cardio style, or mobility goals.

  Args:
    preference_key: Allowed key ("equipment", "preferred_window",
      "weekly_days_target", "favorite_cardio", or "mobility_note").
    preference_value: Non-empty string describing the user's preference.
    tool_context: ADK ToolContext providing access to persistent session state.

  Returns:
    A dictionary with ``status`` ("ok" or "error") and the updated
    ``ritual_preferences`` dictionary (or ``recovery_suggestion`` on error).
  """
  allowed_keys = {
      "equipment",
      "preferred_window",
      "weekly_days_target",
      "favorite_cardio",
      "mobility_note",
  }
  key = preference_key.strip().lower()
  val = preference_value.strip()
  if key not in allowed_keys or not val:
    return {
        "status": "error",
        "error_code": "INVALID_PREFERENCE_KEY",
        "error_message": (
            f"Unsupported preference '{preference_key}' or empty value."
        ),
        "recovery_suggestion": (
            f"Use one of the valid preference keys: {sorted(allowed_keys)}"
            " with a non-empty value."
        ),
    }

  try:
    prefs = dict(tool_context.state.get("ritual_preferences") or {})
    prefs[key] = val
    tool_context.state["ritual_preferences"] = prefs
    return {"status": "ok", "saved": {key: val}, "ritual_preferences": prefs}
  except Exception as exc:  # noqa: BLE001
    logger.warning(
        "Failed to persist ritual preference",
        extra={"preference_key": key, "error": str(exc)},
    )
    return {
        "status": "error",
        "error_code": "PREFERENCE_SAVE_FAILED",
        "error_message": f"Could not write ritual preference: {exc}",
        "recovery_suggestion": (
            "Retry save_ritual_preference once or carry the preference directly"
            " into this turn's workout plan."
        ),
    }


def approve_and_exit_refinement_loop(
    summary_note: str,
    tool_context: ToolContext,
) -> dict[str, Any]:
  """Marks the Golden Hour plan approved and exits the refinement LoopAgent.

  Call this tool only when ``critique_verdict.approved`` is True. Sets
  ``tool_context.actions.escalate = True`` so ADK exits the loop cleanly.

  Args:
    summary_note: Brief note explaining why the plan passed balance and
      schedule-alignment review.
    tool_context: ADK ToolContext used to signal clean loop termination.

  Returns:
    A dictionary with ``status="approved"`` and ``summary_note`` (or guided
    error payload if escalation fails).
  """
  try:
    tool_context.actions.escalate = True
    return {"status": "approved", "summary_note": summary_note}
  except Exception as exc:  # noqa: BLE001
    return {
        "status": "error",
        "error_code": "LOOP_EXIT_FAILED",
        "error_message": f"Could not exit refinement loop cleanly: {exc}",
        "recovery_suggestion": (
            "Present the approved Golden Hour plan directly to the concierge."
        ),
    }


def requires_schedule_confirmation(
    plan_id: str,
    slots: list[dict[str, Any]],
    overwrite_existing: bool = False,
) -> bool:
  """Policy predicate for ADK HITL confirmation before calendar writes.

  Always requires explicit user confirmation before writing recurring Golden
  Hour calendar blocks or overwriting existing scheduled workouts.
  """
  del plan_id
  return bool(overwrite_existing) or len(slots) >= 1


def commit_golden_hour_schedule(
    plan_id: str,
    slots: list[dict[str, Any]],
    overwrite_existing: bool = False,
    tool_context: ToolContext | None = None,
) -> dict[str, Any]:
  """Commits Golden Hour workout blocks onto the user's weekly schedule.

  This high-stakes calendar-mutating tool is gated by both ADK's
  ``FunctionTool(..., require_confirmation=...)`` hook and an explicit in-tool
  ``tool_context.request_confirmation(...)`` pause so days and times are never
  written until the user confirms they align.

  Args:
    plan_id: Golden Hour plan ID starting with "GH-" (e.g., "GH-GLOW-2027").
    slots: List of slot dicts with ``day``, ``start_time_local`` ("HH:MM"),
      ``duration_minutes``, and ``session_title``.
    overwrite_existing: Whether to replace already-scheduled Golden Hour blocks.
    tool_context: ADK ToolContext for confirmation approval and state storage.

  Returns:
    A dictionary with ``status`` ("scheduled", "pending_confirmation",
    "declined", or "error"), ``schedule_id`` when confirmed, or
    ``recovery_suggestion`` on validation/conflict failure.
  """
  with trace_span(
      "tool.commit_golden_hour_schedule",
      {"plan_id": plan_id, "slot_count": len(slots)},
  ):
    try:
      req = ScheduleCommitRequest(
          plan_id=plan_id,
          slots=slots,  # type: ignore[arg-type]
          overwrite_existing=overwrite_existing,
      )
    except ValidationError as exc:
      return {
          "status": "error",
          "error_code": "INVALID_SCHEDULE_COMMIT",
          "error_message": f"Schedule commit payload failed validation: {exc}",
          "recovery_suggestion": (
              "Ensure plan_id starts with 'GH-', slots has 1-6 entries with"
              " lowercase weekdays and HH:MM start times, and durations are"
              " 20-90 minutes."
          ),
      }

    try:
      if tool_context is not None:
        confirmation = getattr(tool_context, "tool_confirmation", None)
        day_summary = ", ".join(
            f"{s.day.value.title()} at {s.start_time_local} ({s.session_title})"
            for s in req.slots
        )
        if confirmation is None:
          tool_context.request_confirmation(
              hint=(
                  f"Confirm locking Golden Hour plan {req.plan_id} onto your"
                  f" weekly schedule: {day_summary}?"
              ),
              payload=req.model_dump(mode="json"),
          )
          return {
              "status": "pending_confirmation",
              "message": (
                  f"Waiting for your confirmation before reserving Golden Hour"
                  f" on: {day_summary}."
              ),
          }
        if not confirmation.confirmed:
          return {
              "status": "declined",
              "message": (
                  "No calendar blocks were created. Let me know which days or"
                  " times feel better for your week."
              ),
          }

      digest = hashlib.sha256(
          f"{req.plan_id}:{len(req.slots)}:{req.overwrite_existing}".encode(
              "utf-8"
          )
      ).hexdigest()[:8].upper()
      schedule_id = f"GHS-{digest}"
      record = {
          "schedule_id": schedule_id,
          "plan_id": req.plan_id,
          "overwrite_existing": req.overwrite_existing,
          "slots": [s.model_dump(mode="json") for s in req.slots],
          "state": "SCHEDULED",
      }
      _COMMITTED_CALENDAR_PLANS[schedule_id] = record
      if tool_context is not None:
        tool_context.state["committed_schedule"] = record

      return {"status": "scheduled", **record}
    except Exception as exc:  # noqa: BLE001
      logger.warning(
          "Failed to commit Golden Hour schedule",
          extra={"plan_id": plan_id, "error": str(exc)},
      )
      return {
          "status": "error",
          "error_code": "SCHEDULE_COMMIT_FAILED",
          "error_message": f"Could not save Golden Hour schedule: {exc}",
          "recovery_suggestion": (
              "Retry commit_golden_hour_schedule once or verify the requested"
              " days with inspect_weekly_schedule."
          ),
      }


def clear_golden_hour_schedule(
    schedule_id: str,
    reason: str,
    tool_context: ToolContext | None = None,
) -> dict[str, Any]:
  """Clears a committed Golden Hour weekly schedule after explicit confirmation.

  Use this high-stakes destructive tool only when the user wants to remove
  their reserved Golden Hour calendar blocks (for instance, before traveling or
  rebuilding their weekly routine). Always requires human approval.

  Args:
    schedule_id: Existing schedule identifier starting with "GHS-".
    reason: Short user-provided reason for clearing the scheduled blocks.
    tool_context: ADK ToolContext used to verify approval and update state.

  Returns:
    A dictionary with ``status`` ("cleared", "pending_confirmation", "aborted",
    or "error") and ``recovery_suggestion`` if the schedule ID is unknown.
  """
  with trace_span(
      "tool.clear_golden_hour_schedule", {"schedule_id": schedule_id}
  ):
    code = schedule_id.strip().upper()
    if not code.startswith("GHS-") or len(code) < 8:
      return {
          "status": "error",
          "error_code": "INVALID_SCHEDULE_ID",
          "error_message": f"Invalid schedule_id '{schedule_id}'.",
          "recovery_suggestion": (
              "Ask the user to confirm their schedule ID starting with 'GHS-'"
              " (or inspect committed_schedule in session state)."
          ),
      }

    try:
      if tool_context is not None:
        confirmation = getattr(tool_context, "tool_confirmation", None)
        if confirmation is None:
          tool_context.request_confirmation(
              hint=f"Are you sure you want to clear Golden Hour schedule {code}?",
              payload={"schedule_id": code, "reason": reason},
          )
          return {
              "status": "pending_confirmation",
              "message": f"Waiting for explicit approval to clear {code}.",
          }
        if not confirmation.confirmed:
          return {
              "status": "aborted",
              "message": f"Kept Golden Hour schedule {code} on your calendar.",
          }

      record = _COMMITTED_CALENDAR_PLANS.get(code)
      if not record:
        return {
            "status": "error",
            "error_code": "SCHEDULE_NOT_FOUND",
            "error_message": f"No active Golden Hour schedule found for '{code}'.",
            "recovery_suggestion": (
                "Double-check the schedule ID or let the user know no blocks"
                " are currently reserved."
            ),
        }

      record["state"] = "CLEARED"
      record["clear_reason"] = reason.strip() or "User requested"
      if tool_context is not None:
        tool_context.state["committed_schedule"] = None

      return {"status": "cleared", **record}
    except Exception as exc:  # noqa: BLE001
      logger.warning(
          "Failed to clear Golden Hour schedule",
          extra={"schedule_id": code, "error": str(exc)},
      )
      return {
          "status": "error",
          "error_code": "SCHEDULE_CLEAR_FAILED",
          "error_message": f"Could not clear schedule '{code}': {exc}",
          "recovery_suggestion": (
              "Retry clear_golden_hour_schedule once or ask the user to verify"
              " their schedule ID."
          ),
      }


# Wrapped HITL FunctionTool instances enforcing confirmation gates in code.
commit_golden_hour_schedule_tool = FunctionTool(
    commit_golden_hour_schedule,
    require_confirmation=requires_schedule_confirmation,
)

clear_golden_hour_schedule_tool = FunctionTool(
    clear_golden_hour_schedule,
    require_confirmation=True,
)
