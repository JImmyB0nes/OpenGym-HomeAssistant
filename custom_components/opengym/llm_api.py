"""openGym tools for AI conversation agents (Home Assistant's LLM API).

Pick "openGym" under the conversation agent's *Control Home Assistant*
options (next to "Assist" if you like): the model can then look things up
itself — "How did my deadlift develop since summer?", "Which muscles did I
neglect this month?" — instead of only the fixed Assist sentences.
Read-only: the tools never change anything in openGym.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import voluptuous as vol

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import llm
from homeassistant.util import dt as dt_util

from . import logic
from .const import DOMAIN, MAP_SLUGS, MUSCLE_TARGETS

API_ID = DOMAIN
API_PROMPT = (
    "You can read the user's strength-training data from their self-hosted openGym app with the "
    "opengym_* tools. Use them for any question about workouts, exercises, personal records, "
    "muscles, recovery, body weight, goals or what to train. Weights are in the unit the tools "
    "return. 1RM values are Epley estimates. Answer in the user's language and keep it short."
)
MAX_POINTS = 40


@callback
def async_setup_llm_api(hass: HomeAssistant) -> None:
    """Register the openGym API once per Home Assistant instance."""
    if hass.data.get(f"{DOMAIN}_llm_api"):
        return
    try:
        hass.data[f"{DOMAIN}_llm_api"] = llm.async_register_api(hass, OpenGymLLMAPI(hass=hass, id=API_ID, name="openGym"))
    except Exception:  # noqa: BLE001 - an older core or a clash must never break setup
        return


def _state(hass: HomeAssistant):
    """The first loaded openGym entry's state and coordinator."""
    for entry in hass.config_entries.async_entries(DOMAIN):
        runtime = getattr(entry, "runtime_data", None)
        if runtime is not None and runtime.coordinator.data is not None:
            return runtime.coordinator.data, runtime.coordinator
    return None, None


def _sample(points: list[Any], limit: int = MAX_POINTS) -> list[Any]:
    """Thin a long series evenly, always keeping the first and the last point."""
    if len(points) <= limit:
        return points
    step = (len(points) - 1) / (limit - 1)
    return [points[round(i * step)] for i in range(limit)]


class OpenGymLLMAPI(llm.API):
    """The openGym tool set."""

    async def async_get_api_instance(self, llm_context: llm.LLMContext) -> llm.APIInstance:
        return llm.APIInstance(
            api=self,
            api_prompt=API_PROMPT,
            llm_context=llm_context,
            tools=[
                OverviewTool(), WorkoutHistoryTool(), ExerciseProgressTool(),
                MuscleStatusTool(), BodyWeightTool(), WeeklyReportTool(),
            ],
        )


class _OpenGymTool(llm.Tool):
    async def async_call(self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext) -> dict:
        state, coordinator = _state(hass)
        if state is None:
            return {"error": "openGym is not set up or has no data yet"}
        return self._run(state, coordinator, tool_input.tool_args or {}, dt_util.now().date())

    def _run(self, state, coordinator, args: dict, today) -> dict:
        raise NotImplementedError


class OverviewTool(_OpenGymTool):
    name = "opengym_overview"
    description = (
        "Current training status: last workout, this week (workouts, plan, weekly goal, volume), "
        "streaks, the next planned workout, today's training recommendation, body weight and goal."
    )

    def _run(self, state, coordinator, args, today) -> dict:
        last = state.last_workout() or {}
        nxt = state.next_workout(today)
        rec = state.recommendation(today)
        weigh = state.last_weighin() or {}
        return {
            "today": today.isoformat(),
            "unit": state.unit,
            "last_workout": {"name": last.get("name"), "date": last.get("d"), "volume": last.get("vol")} if last else None,
            "days_since_last_workout": (today - state.last_workout_day()).days if state.last_workout_day() else None,
            "this_week": {
                "workouts": state.week_count(today),
                "planned": state.planned_sessions(today),
                "goal": coordinator.weekly_goal(today),
                "volume": round(state.week_volume(today), 1),
            },
            "workout_day_streak": state.streak(today),
            "week_streak": state.week_streak(today).get("current"),
            "next_workout": {
                "name": nxt["name"], "date": nxt["date"],
                "exercises": [e["name"] for e in nxt["exercises"]],
            } if nxt else None,
            "recommendation": {
                "kind": rec["kind"],
                "muscles": [logic.MUSCLE_NAMES["en"].get(m, m) for m in rec["muscles"]],
                "fatigued": [logic.MUSCLE_NAMES["en"].get(m, m) for m in rec["fatigued"]],
                "routine": rec["routine"],
            },
            "body_weight": {"current": weigh.get("w"), "date": weigh.get("d"), "goal": state.goal_weight()},
            "training_now": coordinator.session is not None,
        }


class WorkoutHistoryTool(_OpenGymTool):
    name = "opengym_workout_history"
    description = "Logged workouts of the last N days with their exercises, best set and volume."
    parameters = vol.Schema({
        vol.Optional("days", default=30, description="How many days back (1-365)"): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=365)
        ),
    })

    def _run(self, state, coordinator, args, today) -> dict:
        days = int(args.get("days", 30))
        workouts = state.workouts_between(today - timedelta(days=days), today)[-60:]
        out = []
        for w in workouts:
            exercises = []
            for entry in w.get("entries") or []:
                sets = [s for s in entry.get("sets") or [] if isinstance(s, dict) and state._set_1rm(s)]  # noqa: SLF001
                best = max(sets, key=lambda s: state._set_1rm(s), default=None)  # noqa: SLF001
                exercises.append({
                    "name": state.exercise_name(entry.get("id"), state.lang, entry),
                    "working_sets": state._working_sets(entry.get("sets")),  # noqa: SLF001
                    "best_set": f"{best.get('w')} {state.unit} x {best.get('r') or 1}" if best else None,
                })
            duration = None
            if isinstance(w.get("start"), (int, float)) and isinstance(w.get("end"), (int, float)) and w["end"] > w["start"]:
                duration = round((w["end"] - w["start"]) / 60000)
            out.append({
                "date": w.get("d"), "name": w.get("name"), "volume": w.get("vol"),
                "duration_min": duration, "records": len(w.get("prs") or []), "exercises": exercises,
            })
        return {"unit": state.unit, "days": days, "count": len(out), "workouts": out}


class ExerciseProgressTool(_OpenGymTool):
    name = "opengym_exercise_progress"
    description = (
        "Estimated 1RM over time for one exercise, found by (part of) its name in English or "
        "German, e.g. 'bench press', 'Kniebeuge'. Without a match it lists the trained exercises."
    )
    parameters = vol.Schema({
        vol.Required("exercise", description="Exercise name or part of it"): str,
        vol.Optional("days", default=365, description="How many days back (7-3650)"): vol.All(
            vol.Coerce(int), vol.Range(min=7, max=3650)
        ),
    })

    def _run(self, state, coordinator, args, today) -> dict:
        query = str(args.get("exercise") or "").strip().lower()
        sessions = state.exercise_sessions()
        names = {ex_id: state.exercise_names(ex_id) for ex_id in sessions}
        matches = [
            ex_id for ex_id, n in names.items()
            if query and any(query in str(v).lower() for v in n.values())
        ]
        if not matches:
            known = sorted(sessions, key=lambda k: -sessions[k])[:25]
            return {"error": f"no trained exercise matches '{query}'",
                    "trained_exercises": [state.exercise_name(k, state.lang) for k in known]}
        ex_id = max(matches, key=lambda k: sessions[k])
        since = today - timedelta(days=int(args.get("days", 365)))
        series = [(d, v) for d, v in state.exercise_1rm_series(ex_id) if d >= since]
        all_time = state.exercise_1rm_series(ex_id)
        return {
            "exercise": state.exercise_name(ex_id, state.lang),
            "other_matches": [state.exercise_name(k, state.lang) for k in matches if k != ex_id][:5],
            "unit": state.unit,
            "sessions": sessions[ex_id],
            "best_ever": max((v for _, v in all_time), default=None),
            "first_in_period": series[0][1] if series else None,
            "latest": series[-1][1] if series else None,
            "series": [{"date": d.isoformat(), "one_rm": v} for d, v in _sample(series)],
        }


class MuscleStatusTool(_OpenGymTool):
    name = "opengym_muscle_status"
    description = (
        "Per muscle: working sets this week against the weekly target (null where openGym "
        "sets none, e.g. forearms), recovery (ready/recovering/fatigued) and when it was last trained."
    )

    def _run(self, state, coordinator, args, today) -> dict:
        week = state.week_sets(today)
        targets = state.muscle_targets()
        fatigue = state.fatigue(today)
        last = state.muscle_last_days(today)
        # every muscle of openGym's map, so the rows add up to the week's sets;
        # the ones without a weekly target (forearms, obliques...) carry null
        rows = []
        for m in MAP_SLUGS:
            target = targets.get(m) if m in targets or m in MUSCLE_TARGETS else None
            rows.append({
                "muscle": logic.MUSCLE_NAMES["en"].get(m, m.replace("-", " ")),
                "sets_this_week": round(week.get(m, 0.0), 1),
                "weekly_target": list(target) if target else None,
                "recovery": state.fatigue_state(fatigue.get(m, 0.0)),
                "last_trained": last.get(m),
            })
        return {"muscles": rows}


class BodyWeightTool(_OpenGymTool):
    name = "opengym_body_weight"
    description = "Body-weight readings of the last N days, the goal weight and the change."
    parameters = vol.Schema({
        vol.Optional("days", default=90, description="How many days back (7-3650)"): vol.All(
            vol.Coerce(int), vol.Range(min=7, max=3650)
        ),
    })

    def _run(self, state, coordinator, args, today) -> dict:
        since = today - timedelta(days=int(args.get("days", 90)))
        series = [(d, w) for d, w in state.daily_weights() if d >= since]
        return {
            "unit": state.unit,
            "goal": state.goal_weight(),
            "current": series[-1][1] if series else None,
            "change": round(series[-1][1] - series[0][1], 1) if len(series) > 1 else None,
            "readings": [{"date": d.isoformat(), "weight": w} for d, w in _sample(series)],
        }


class WeeklyReportTool(_OpenGymTool):
    name = "opengym_weekly_report"
    description = "Summary of one calendar week: workouts vs. plan, volume vs. the week before, records, weight."
    parameters = vol.Schema({
        vol.Optional("week_offset", default=0, description="0 = this week, -1 = last week, ..."): vol.All(
            vol.Coerce(int), vol.Range(min=-52, max=0)
        ),
    })

    def _run(self, state, coordinator, args, today) -> dict:
        return state.weekly_report(today, int(args.get("week_offset", 0)))
