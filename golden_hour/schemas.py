"""Strict Pydantic v2 schemas for Golden Hour tools and structured outputs."""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field
from pydantic import field_validator


class MuscleFocus(str, Enum):
  """Supported strength training focus areas."""

  UPPER_BODY = "upper_body"
  LOWER_BODY = "lower_body"
  FULL_BODY = "full_body"
  CORE_AND_GLUTES = "core_and_glutes"


class EquipmentProfile(str, Enum):
  """Available workout equipment tiers."""

  BODYWEIGHT = "bodyweight"
  DUMBBELLS = "dumbbells"
  FULL_GYM = "full_gym"


class IntensityLevel(str, Enum):
  """Workout intensity tiers aligned to user energy and recovery."""

  GENTLE = "gentle"
  MODERATE = "moderate"
  ENERGIZED = "energized"


class CheckInPhase(str, Enum):
  """Timing of a Golden Hour feeling check-in."""

  PRE_WORKOUT = "pre_workout"
  POST_WORKOUT = "post_workout"


class Weekday(str, Enum):
  """Days of the week for Golden Hour calendar alignment."""

  MONDAY = "monday"
  TUESDAY = "tuesday"
  WEDNESDAY = "wednesday"
  THURSDAY = "thursday"
  FRIDAY = "friday"
  SATURDAY = "saturday"
  SUNDAY = "sunday"


class StrengthLookupRequest(BaseModel):
  """Validated input parameters for curating strength exercises."""

  model_config = ConfigDict(extra="forbid")

  muscle_focus: MuscleFocus = Field(
      ...,
      description="Primary strength focus (upper_body, lower_body, full_body, core_and_glutes).",
  )
  equipment: EquipmentProfile = Field(
      default=EquipmentProfile.DUMBBELLS,
      description="Available equipment profile (bodyweight, dumbbells, full_gym).",
  )
  intensity: IntensityLevel = Field(
      default=IntensityLevel.MODERATE,
      description="Target intensity level (gentle, moderate, energized).",
  )
  avoid_areas: list[str] = Field(
      default_factory=list,
      max_length=5,
      description="Optional sore or sensitive areas to protect (e.g. ['knees', 'shoulders']).",
  )


class CardioLookupRequest(BaseModel):
  """Validated input parameters for selecting a cardio conditioning block."""

  model_config = ConfigDict(extra="forbid")

  intensity: IntensityLevel = Field(
      default=IntensityLevel.MODERATE,
      description="Cardio intensity tier (gentle, moderate, energized).",
  )
  duration_minutes: int = Field(
      default=20,
      ge=10,
      le=45,
      description="Cardio block length in minutes (10 to 45).",
  )
  low_impact_only: bool = Field(
      default=False,
      description="When True, returns only joint-friendly low-impact cardio options.",
  )


class ScheduleInspectionRequest(BaseModel):
  """Validated input parameters for checking weekly Golden Hour openings."""

  model_config = ConfigDict(extra="forbid")

  preferred_days: list[Weekday] = Field(
      ...,
      min_length=1,
      max_length=6,
      description="Desired workout days of the week.",
  )
  preferred_window: Literal["morning", "midday", "golden_hour_evening"] = Field(
      default="golden_hour_evening",
      description="Preferred 60-minute window of day.",
  )


class WorkoutCheckInRequest(BaseModel):
  """Validated pre-workout or post-workout reflection check-in."""

  model_config = ConfigDict(extra="forbid")

  phase: CheckInPhase = Field(
      ...,
      description="Whether the check-in is pre_workout or post_workout.",
  )
  energy_level: int = Field(
      ...,
      ge=1,
      le=5,
      description="Self-reported energy from 1 (drained) to 5 (glowing/energized).",
  )
  soreness_level: int = Field(
      ...,
      ge=1,
      le=5,
      description="Self-reported soreness from 1 (fresh) to 5 (very sore).",
  )
  mood_note: str = Field(
      ...,
      min_length=2,
      max_length=240,
      description="Short reflection on how the user is feeling mentally/physically.",
  )
  sore_areas: list[str] = Field(
      default_factory=list,
      max_length=5,
      description="Optional muscle groups feeling tight or sore (e.g. ['hamstrings']).",
  )


class ScheduleSlot(BaseModel):
  """Single 60-minute Golden Hour workout block to commit to the calendar."""

  model_config = ConfigDict(extra="forbid")

  day: Weekday
  start_time_local: str = Field(
      ...,
      pattern=r"^\d{2}:\d{2}$",
      description="24-hour local start time formatted HH:MM (e.g. '17:30').",
  )
  duration_minutes: int = Field(
      default=60,
      ge=20,
      le=90,
      description="Session length in minutes (default 60 for Golden Hour).",
  )
  session_title: str = Field(
      ...,
      min_length=3,
      max_length=80,
      description="Calm, motivating title for the calendar block.",
  )


class ScheduleCommitRequest(BaseModel):
  """Validated input for committing Golden Hour blocks to the user's schedule."""

  model_config = ConfigDict(extra="forbid")

  plan_id: str = Field(
      ...,
      min_length=4,
      max_length=40,
      pattern=r"^GH-[A-Z0-9\-]+$",
      description="Unique Golden Hour plan ID (e.g. GH-WEEK-2027-01).",
  )
  slots: list[ScheduleSlot] = Field(
      ...,
      min_length=1,
      max_length=6,
      description="Weekly Golden Hour calendar blocks to schedule (max 6/week).",
  )
  overwrite_existing: bool = Field(
      default=False,
      description="Whether to replace any already-booked Golden Hour slots.",
  )

  @field_validator("plan_id", mode="before")
  @classmethod
  def _normalize_plan_id(cls, value: str) -> str:
    if not isinstance(value, str):
      raise ValueError("plan_id must be a string.")
    return value.strip().upper()


class ExercisePrescription(BaseModel):
  """Single strength movement inside a Golden Hour session."""

  name: str = Field(..., min_length=2, max_length=80)
  sets: int = Field(..., ge=1, le=6)
  reps_or_seconds: str = Field(..., min_length=2, max_length=32)
  rest_seconds: int = Field(..., ge=15, le=180)
  mindful_cue: str = Field(..., min_length=5, max_length=160)


class GoldenHourSession(BaseModel):
  """Structured 60-minute Golden Hour strength + cardio ritual."""

  day: Weekday
  start_time_local: str = Field(..., pattern=r"^\d{2}:\d{2}$")
  ritual_theme: str = Field(..., min_length=3, max_length=100)
  intensity: IntensityLevel
  warmup_minutes: int = Field(..., ge=5, le=15)
  strength_minutes: int = Field(..., ge=15, le=40)
  cardio_minutes: int = Field(..., ge=10, le=35)
  cooldown_minutes: int = Field(..., ge=5, le=15)
  strength_exercises: list[ExercisePrescription] = Field(
      ..., min_length=2, max_length=8
  )
  cardio_protocol: str = Field(..., min_length=5, max_length=200)
  glow_cooldown_prompt: str = Field(..., min_length=5, max_length=200)


class GoldenHourPlan(BaseModel):
  """Strict structured output schema for the Golden Hour Architect agent."""

  plan_id: str = Field(..., pattern=r"^GH-[A-Z0-9\-]+$")
  weekly_intention: str = Field(..., min_length=5, max_length=240)
  sessions: list[GoldenHourSession] = Field(..., min_length=1, max_length=6)
  pre_workout_checkin_question: str = Field(..., min_length=5, max_length=200)
  post_workout_checkin_question: str = Field(..., min_length=5, max_length=200)


class RitualBalanceVerdict(BaseModel):
  """Strict structured output schema for the Recovery & Balance Critic agent."""

  approved: bool = Field(
      ...,
      description="True only when schedule alignment, 60-min pacing, recovery, and soreness safety all pass.",
  )
  max_session_minutes_found: int = Field(..., ge=0, le=180)
  schedule_aligned: bool = Field(
      ...,
      description="True if every planned session falls on an open user window.",
  )
  issues_found: list[str] = Field(
      default_factory=list,
      description="Concrete recovery, timing, or schedule conflicts to resolve.",
  )
  revision_instructions: str = Field(
      default="",
      description="Actionable rewrite guidance for the Ritual Plan Refiner.",
  )
