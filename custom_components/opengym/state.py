"""Parsed openGym state document and everything derived from it.

`OpenGymState` wraps one snapshot of `GET /api/data` (workouts, weigh-ins,
routines, the weekly plan) and computes what the entities and cards show:
week volume and streaks, muscle coverage, the fatigue model, 1RM estimates
and progress series. Pure Python, no Home Assistant imports, so it is
cheap to unit-test.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import logging
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any

from . import logic
from .const import (
    EPLEY_K,
    FATIGUE_HALF_LIFE_DEFAULT_H,
    FATIGUE_HALF_LIFE_H,
    FATIGUE_MAX_SETS_PER_SESSION,
    FATIGUE_READY_MAX,
    FATIGUE_RECOVERING_MAX,
    FATIGUE_SCAN_DAYS,
    FATIGUE_SETS_PER_UNIT,
    MAP_SLUGS,
    MUSCLE_TARGETS,
    MUSCLES,
    SECONDARY_WEIGHT,
    _CANON,
)

_LOGGER = logging.getLogger(__name__)


def _load_exercise_db() -> dict[str, dict[str, Any]]:
    """openGym's exercise catalogue: id -> {n, de, bp, muscleWeights}.

    Generated from openGym's catalogue by scripts/build_exercise_db.mjs. Drawing
    ids (EXALIAS) resolve to the exercise they show, like the app does.
    """
    try:
        with gzip.open(Path(__file__).parent / "exercises.json.gz", "rt", encoding="utf-8") as fh:
            raw = json.load(fh)
    except (OSError, ValueError) as err:  # pragma: no cover
        _LOGGER.warning("openGym: exercise catalogue unavailable (%s)", err)
        return {}
    out: dict[str, dict[str, Any]] = {}
    for ex_id, (name, name_de, bp, weights) in (raw.get("ex") or {}).items():
        out[ex_id] = {"n": name, "de": name_de, "bp": bp, "muscleWeights": weights}
    for alias, target in (raw.get("alias") or {}).items():
        if target in out and alias not in out:
            out[alias] = out[target]
    return out


_MUSCLE_MAP = _load_exercise_db()


def _day(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


class OpenGymState:
    """A parsed snapshot of the user's app state."""

    def __init__(self, state: dict[str, Any] | None) -> None:
        self.raw = state or {}
        self.unit: str = self.raw.get("unit", "kg")
        self.workouts: list[dict[str, Any]] = sorted(
            self.raw.get("workouts") or [], key=lambda w: w.get("d") or ""
        )
        self.bodyweight: list[dict[str, Any]] = sorted(
            self.raw.get("bodyweight") or [], key=lambda b: b.get("d") or ""
        )
        self.routines: dict[str, dict[str, Any]] = {
            str(r["id"]): r for r in (self.raw.get("routines") or []) if isinstance(r, dict) and "id" in r
        }
        # weekday 0=Sunday .. 6=Saturday -> routine id (openGym's `week`)
        self.week: dict[int, str] = {
            int(k): v for k, v in (self.raw.get("week") or {}).items()
        }
        self.day_plan: dict[str, str] = self.raw.get("dayPlan") or {}
        # Home Assistant's language, for exercise names (set by the coordinator).
        self.lang: str = "en"
        # Local wall clock (naive), set by the coordinator; None = end of `today`.
        self.clock: Any = None

    # --- workouts ---------------------------------------------------------

    def last_workout(self) -> dict[str, Any] | None:
        return self.workouts[-1] if self.workouts else None

    def workouts_between(self, start: date, end: date) -> list[dict[str, Any]]:
        return [w for w in self.workouts if (_day(w.get("d")) and start <= _day(w.get("d")) <= end)]

    def week_volume(self, today: date) -> float:
        return sum(w.get("vol") or 0 for w in self.workouts_between(self.week_start(today), today))

    def week_count(self, today: date) -> int:
        return len(self.workouts_between(self.week_start(today), today))

    def streak(self, today: date) -> int:
        """Workout days in a row, counting back from today (or yesterday)."""
        days = {_day(w.get("d")) for w in self.workouts}
        days.discard(None)
        if today not in days and (today - timedelta(days=1)) not in days:
            return 0
        cursor = today if today in days else today - timedelta(days=1)
        count = 0
        while cursor in days:
            count += 1
            cursor -= timedelta(days=1)
        return count

    # --- weigh-ins ----------------------------------------------------------

    def last_weighin(self) -> dict[str, Any] | None:
        return self.bodyweight[-1] if self.bodyweight else None

    def goal_weight(self) -> float | None:
        """openGym's goal weight (flat `targetW` setting, also under settings)."""
        settings = self.raw.get("settings") or {}
        for source in (self.raw, settings):
            value = source.get("targetW")
            if isinstance(value, (int, float)) and value > 0:
                return float(value)
        return None

    # --- recency / records --------------------------------------------------

    def last_workout_day(self) -> date | None:
        w = self.last_workout()
        return _day(w.get("d")) if w else None

    @staticmethod
    def _set_1rm(s: dict[str, Any]) -> float | None:
        """Epley estimate of one logged set, the same everywhere (sensor, card,
        statistics). Warm-ups, sets explicitly not done and empty sets count
        for nothing."""
        if not isinstance(s, dict) or s.get("warmup") is True or s.get("phase") == "warmup":
            return None
        if s.get("done") is False:
            return None
        sides = s.get("sides")
        if s.get("done") is None and isinstance(sides, dict) and sides and not any(
            (sides.get(side) or {}).get("done") is True for side in ("L", "R")
        ):
            return None
        w, r = s.get("w"), s.get("r")
        if not isinstance(w, (int, float)) or isinstance(w, bool) or w <= 0:
            return None
        reps = r if isinstance(r, (int, float)) and not isinstance(r, bool) and r > 0 else 0
        return w * (1 + reps / EPLEY_K)

    def best_1rm(self) -> dict[str, float]:
        """Epley 1RM estimate per exercise id, best set wins."""
        best: dict[str, float] = {}
        for workout in self.workouts:
            for entry in workout.get("entries") or []:
                ex_id = str(entry.get("id"))
                for s in entry.get("sets") or []:
                    est = self._set_1rm(s)
                    if not est:
                        continue
                    if est > best.get(ex_id, 0):
                        best[ex_id] = est
        return best

    def custom_ex_count(self) -> int:
        return len(self.raw.get("customEx") or [])

    def pr_map(self) -> dict[str, dict[str, Any]]:
        """Best logged weight per exercise (openGym's `exWeights`)."""
        out: dict[str, dict[str, Any]] = {}
        for ex_id, info in (self.raw.get("exWeights") or {}).items():
            if isinstance(info, dict) and isinstance(info.get("w"), (int, float)):
                out[str(ex_id)] = {
                    "weight": float(info["w"]),
                    "date": info.get("d"),
                }
        return out

    def last_workout_hr(self) -> dict[str, float] | None:
        """Average/max heart rate of the last workout, if any set carried one."""
        w = self.last_workout()
        if not w:
            return None
        # A finished workout may carry the session's HR (lib/heart-rate.js: {avg, max, src, n}).
        session = logic.hr_value(w.get("hr"))
        if session:
            return {"avg": float(session["avg"]), "max": float(session["max"])}
        sets = [
            hr
            for e in w.get("entries") or []
            for s in e.get("sets") or []
            if (hr := logic.hr_value(s.get("hr")))
        ]
        if not sets:
            return None
        return {
            "avg": round(sum(h["avg"] for h in sets) / len(sets), 1),
            "max": float(max(h["max"] for h in sets)),
        }

    def week_prs(self, today: date) -> int:
        return logic.week_prs(self.workouts, self.week_start(today), today)

    def weight_trend(self, points: int = 12) -> list[dict[str, Any]]:
        return logic.weight_trend(self.bodyweight, points)

    def rest_seconds(self) -> float | None:
        """The app's default rest-timer seconds (`restSec`)."""
        for source in (self.raw, self.raw.get("settings") or {}):
            value = source.get("restSec")
            if isinstance(value, (int, float)) and value > 0:
                return float(value)
        return None

    def _custom(self, key: str) -> dict[str, Any] | None:
        for ex in self.raw.get("customEx") or []:
            if isinstance(ex, dict) and str(ex.get("id")) == key:
                return ex
        return None

    def _info(self, ex_id: Any, entry: dict[str, Any] | None = None) -> dict[str, Any] | None:
        """Muscle info for an exercise: catalogue, then custom exercise, then a
        snapshot the history entry carries (deleted custom exercises)."""
        key = str(ex_id)
        if (info := _MUSCLE_MAP.get(key)) is not None:
            return info
        sources = [self._custom(key)]
        if isinstance(entry, dict):
            sources += [entry.get("exercise"), entry.get("muscleSnapshot"), entry]
        for src in sources:
            if isinstance(src, dict) and (weights := logic.custom_muscle_weights(src)):
                return {"n": src.get("n"), "muscleWeights": weights}
        return None

    def exercise_name(self, ex_id: Any, lang: str = "en", entry: dict[str, Any] | None = None) -> str:
        """Display name as openGym shows it: custom name, else the catalogue
        title in the language (German pack where it has one, else English)."""
        key = str(ex_id)
        custom = self._custom(key)
        if custom and custom.get("n"):
            return str(custom["n"])
        info = _MUSCLE_MAP.get(key)
        if info:
            if lang.lower().startswith("de") and info.get("de"):
                return str(info["de"])
            return str(info["n"])
        for src in (entry or {}, (entry or {}).get("exercise") or {}):
            if isinstance(src, dict) and src.get("n"):
                return logic.cap_words(str(src["n"]))
        return f"#{key}" if key and key != "None" else "?"

    def exercise_names(self, ex_id: Any, entry: dict[str, Any] | None = None) -> dict[str, str]:
        return {"en": self.exercise_name(ex_id, "en", entry), "de": self.exercise_name(ex_id, "de", entry)}

    def week_streak(self, today: date) -> dict[str, Any]:
        """openGym's week streak (weeks in a row with a workout, freezes)."""
        days = [d for w in self.workouts if (d := _day(w.get("d")))]
        return logic.week_streak(days, today, 6 if self.sunday_first else 0)

    def next_workout(self, today: date) -> dict[str, Any] | None:
        """The next planned session with its exercises, for the next-workout card."""
        nxt = self.next_session(today)
        if not nxt:
            return None
        routine, day = nxt
        memory = self.raw.get("exWeights") or {}
        exercises = []
        muscles: dict[str, float] = {}
        for ex in routine.get("ex") or []:
            if not isinstance(ex, dict):
                continue
            ex_id = str(ex.get("id"))
            last = memory.get(ex_id) if isinstance(memory, dict) else None
            exercises.append({
                "id": ex_id,
                "name": self.exercise_name(ex_id, self.lang),
                "names": self.exercise_names(ex_id),
                "sets": ex.get("sets"),
                "reps": ex.get("reps"),
                "reps_min": ex.get("repsMin"),
                "reps_max": ex.get("repsMax"),
                "sec": ex.get("sec"),
                "min": ex.get("min"),
                "mode": ex.get("mode") or "reps",
                "weight": ex.get("weight") or ((last or {}).get("w") if isinstance(last, dict) else None),
            })
            info = self._info(ex_id)
            if info:
                for m, w in self._entry_muscles(info).items():
                    if w >= 1.0:
                        muscles[m] = muscles.get(m, 0) + float(ex.get("sets") or 0)
        return {
            "routine_id": routine.get("id"),
            "name": routine.get("name") or "Workout",
            "emoji": routine.get("emoji"),
            "glyph": logic.routine_glyph(routine.get("emoji")),
            "icon": logic.routine_icon(routine.get("emoji")),
            "date": day.isoformat(),
            "days_until": (day - today).days,
            "exercises": exercises,
            "total_sets": sum(int(e["sets"] or 0) for e in exercises if isinstance(e["sets"], (int, float))),
            "muscles": sorted(muscles, key=lambda m: -muscles[m])[:6],
        }

    # --- plan ---------------------------------------------------------------

    def routine_for(self, day: date) -> dict[str, Any] | None:
        planned = self.day_plan.get(day.isoformat())
        if planned is None:
            # openGym numbers weekdays Sunday=0 .. Saturday=6.
            planned = self.week.get((day.weekday() + 1) % 7)
        if isinstance(planned, list):  # newer openGym: a day may hold several routines
            planned = planned[0] if planned else None
        if not planned or planned == "rest":
            return None
        return self.routines.get(str(planned))

    def next_session(self, today: date) -> tuple[dict[str, Any], date] | None:
        """First planned routine from today on, up to 14 days out."""
        for offset in range(15):
            day = today + timedelta(days=offset)
            if routine := self.routine_for(day):
                return routine, day
        return None

    # --- muscle coverage ----------------------------------------------------

    @staticmethod
    def _entry_muscles(info: dict[str, Any]) -> dict[str, float]:
        """Muscle -> weight for one exercise map entry (primaries 1.0, secondaries 0.4)."""
        weights = info.get("muscleWeights")
        if isinstance(weights, dict):
            return {m: float(w) for m, w in weights.items() if isinstance(w, (int, float)) and w > 0}
        out = {m: 1.0 for m in info.get("primaries") or []}
        for m in info.get("secondaries") or []:
            out.setdefault(m, SECONDARY_WEIGHT)
        return out

    @staticmethod
    def _working_sets(sets: list[dict[str, Any]] | None) -> int:
        """Sets actually ticked off, warm-ups left out (openGym's counting)."""
        n = 0
        for s in sets or []:
            if s.get("warmup") is True or s.get("phase") == "warmup":
                continue
            sides = s.get("sides") or {}
            done = s.get("done")
            if done is None and sides:
                # openGym: a set counts done once either side is ticked.
                done = any(
                    (sides.get(side) or {}).get("done") is True for side in ("L", "R")
                )
            if done:
                n += 1
        return n

    @property
    def sunday_first(self) -> bool:
        """openGym's `weekStart` setting: 0 = the week starts on Sunday."""
        week_start = self.raw.get("weekStart")
        if week_start is None:
            week_start = (self.raw.get("settings") or {}).get("weekStart")
        return week_start == 0

    def week_start(self, today: date) -> date:
        if self.sunday_first:
            return today - timedelta(days=(today.weekday() + 1) % 7)
        return today - timedelta(days=today.weekday())

    def week_sets(self, today: date, week_offset: int = 0) -> dict[str, float]:
        """Effective working sets per muscle for a calendar week.

        A set credits each primary muscle with 1.0 and each supporting muscle
        with 0.4 — the same weighting openGym's own muscle map uses.
        `week_offset` -1 is the previous week, 0 the current one.
        """
        monday = self.week_start(today) + timedelta(weeks=week_offset)
        end = monday + timedelta(days=6)
        load: dict[str, float] = {}
        for workout in self.workouts_between(monday, end):
            for entry in workout.get("entries") or []:
                info = self._info(entry.get("id"), entry)
                if not info:
                    continue
                sets = self._working_sets(entry.get("sets"))
                if not sets:
                    continue
                for muscle, weight in self._entry_muscles(info).items():
                    load[muscle] = round(load.get(muscle, 0) + weight * sets, 4)
        return load

    @staticmethod
    def _tracked_slugs(muscle: str) -> set[str]:
        """openGym's slugs that make up one of our entity muscle groups."""
        return {muscle} | {s for s, canon in _CANON.items() if canon == muscle}

    def tracked_week_sets(self, today: date, week_offset: int = 0) -> dict[str, float]:
        """`week_sets` folded onto the 14 groups the entities track.

        openGym's map also carries `serratus`, `obliques`, `hip-flexors` and
        `tibialis`; those have no `weekly_sets_*` entity of their own, so the
        balance total must not count them — otherwise the sum of the sensors
        and the balance state drift apart (fixed in 0.11.4).
        """
        raw = self.week_sets(today, week_offset)
        return {
            muscle: round(sum(raw.get(s, 0) for s in self._tracked_slugs(muscle)), 4)
            for muscle in MUSCLES
        }

    def muscle_last_days(self, today: date) -> dict[str, str | None]:
        """ISO date each muscle was last trained (primaries + weighted secondaries)."""
        last: dict[str, date] = {}
        for workout in reversed(self.workouts):
            day = _day(workout.get("d"))
            if not day:
                continue
            for entry in workout.get("entries") or []:
                info = self._info(entry.get("id"), entry)
                if not info:
                    continue
                for muscle in self._entry_muscles(info):
                    last.setdefault(muscle, day)
            if len(last) >= len(MAP_SLUGS):
                break
        return {m: (d.isoformat() if (d := last.get(m)) else None) for m in MAP_SLUGS}

    def muscle_targets(self) -> dict[str, tuple[int, int]]:
        """Weekly [low, high] set ranges: openGym defaults, user overrides win."""
        out = dict(MUSCLE_TARGETS)
        raw = self.raw.get("muscleTargets") or {}
        for slug, pair in raw.items():
            if isinstance(pair, (list, tuple)) and len(pair) == 2:
                try:
                    lo, hi = int(pair[0]), int(pair[1])
                except (TypeError, ValueError):
                    continue
                if 0 <= lo <= hi <= 40:
                    out[slug] = (lo, hi)
        return out

    def best_muscle_1rm(self) -> dict[str, float]:
        """Best Epley 1RM estimate per muscle (primary credit only)."""
        best: dict[str, float] = {}
        for workout in self.workouts:
            for entry in workout.get("entries") or []:
                info = self._info(entry.get("id"), entry)
                if not info:
                    continue
                for s in entry.get("sets") or []:
                    est = self._set_1rm(s)
                    if not est:
                        continue
                    for muscle, weight in self._entry_muscles(info).items():
                        if weight >= 1.0:
                            best[muscle] = max(best.get(muscle, 0), est)
        return best

    def muscle_days(self, today: date) -> dict[str, int]:
        """Days since each muscle group was last trained (primaries + weighted
        secondaries). Muscles never trained get 999."""
        last: dict[str, date] = {}
        for workout in reversed(self.workouts):
            day = _day(workout.get("d"))
            if not day:
                continue
            for entry in workout.get("entries") or []:
                info = self._info(entry.get("id"), entry)
                if not info:
                    continue
                for muscle in self._entry_muscles(info):
                    last.setdefault(_CANON.get(muscle, muscle), day)
            # Stop once every slug openGym's map knows has a date. Counting
            # len(MUSCLES) instead breaks too early: the map also carries
            # serratus/obliques/hip-flexors/tibialis, so muscles trained only
            # in older sessions were left at 999 (see 0.11.4).
            if len(last) >= len(MAP_SLUGS):
                break
        return {
            muscle: (today - last[muscle]).days if muscle in last else 999
            for muscle in MUSCLES
        }

    # --- fatigue model -------------------------------------------------------
    #
    # Mirrors openGym's frontend/src/lib/recovery.js: stimulus in effective
    # hard sets per muscle (session-capped, secondaries weighted), decaying
    # exponentially with a muscle-specific half-life.

    def _muscle_set_events(
        self, since: date, until: date
    ) -> dict[str, list[tuple[date, float]]]:
        """Per muscle: (day, weighted sets) events of every session in range."""
        events: dict[str, list[tuple[date, float]]] = {}
        for workout in self.workouts_between(since, until):
            day = _day(workout.get("d"))
            if not day:
                continue
            for entry in workout.get("entries") or []:
                info = self._info(entry.get("id"), entry)
                if not info:
                    continue
                sets = self._working_sets(entry.get("sets"))
                if not sets:
                    continue
                sets = min(sets, FATIGUE_MAX_SETS_PER_SESSION)
                for muscle, weight in self._entry_muscles(info).items():
                    events.setdefault(muscle, []).append((day, weight * sets))
        return events

    def fatigue(self, today: date) -> dict[str, float]:
        """Remaining fatigue stimulus per muscle, 0.0–1.0+.

        A muscle's stimulus is the sum of its per-session doses (each capped
        and weighted), each decayed by `0.5 ** (age / half_life)`.
        """
        since = today - timedelta(days=FATIGUE_SCAN_DAYS)
        now = datetime.combine(today, time.max)
        if self.clock is not None:
            current = self.clock()
            if current.date() == today:
                now = current  # a session this morning is hours old now, not a whole day
        out: dict[str, float] = {}
        for muscle, events in self._muscle_set_events(since, today).items():
            half_life = FATIGUE_HALF_LIFE_H.get(muscle, FATIGUE_HALF_LIFE_DEFAULT_H)
            value = 0.0
            for day, dose in events:
                age_h = max(0.0, (now - datetime.combine(day, time(12))).total_seconds() / 3600)
                value += (dose / FATIGUE_SETS_PER_UNIT) * (0.5 ** (age_h / half_life))
            out[muscle] = round(value, 4)
        return out

    @staticmethod
    def fatigue_state(value: float) -> str:
        if value < FATIGUE_READY_MAX:
            return "ready"
        if value <= FATIGUE_RECOVERING_MAX:
            return "recovering"
        return "fatigued"

    def planned_muscles(self, today: date) -> dict[str, float]:
        """Set-weighted muscle load the *next* planned session would bring.

        Lets the card paint the plan ("what would this session hit") over the
        body map without any workout history.
        """
        nxt = self.next_session(today)
        if not nxt:
            return {}
        routine, _day = nxt
        load: dict[str, float] = {}
        for ex in routine.get("ex") or []:
            info = self._info(ex.get("id"), ex)
            if not info:
                continue
            sets = float(ex.get("sets") or 0)
            if sets <= 0:
                continue
            for muscle, weight in self._entry_muscles(info).items():
                load[muscle] = round(load.get(muscle, 0) + weight * sets, 4)
        return load

    def day_view(self, today: date, days: int = 14) -> list[dict[str, Any]]:
        """Per-day plan vs. reality for the week card: planned routine or done workout.

        Starts at this week's Monday so past days of the week show what was
        actually lifted; later days show the plan.
        """
        done: dict[str, dict[str, Any]] = {}
        for workout in self.workouts:
            day = _day(workout.get("d"))
            if not day:
                continue
            name = workout.get("name") or "Workout"
            vol = workout.get("vol") if isinstance(workout.get("vol"), (int, float)) else 0
            sets = sum(len(e.get("sets") or []) for e in workout.get("entries") or [])
            if (prev := done.get(day.isoformat())) is None:
                done[day.isoformat()] = {"name": name, "volume": workout.get("vol"), "sets": sets}
            else:
                # several workouts on one day: one row, everything added up
                if name not in prev["name"].split(" + "):
                    prev["name"] = f"{prev['name']} + {name}"
                prev["volume"] = (prev["volume"] or 0) + vol
                prev["sets"] += sets
        out = []
        for offset in range(days):
            day = self.week_start(today) + timedelta(days=offset)
            routine = self.routine_for(day)
            entry = done.get(day.isoformat())
            out.append(
                {
                    "date": day.isoformat(),
                    "planned": routine.get("name") if routine else None,
                    "emoji": routine.get("emoji") if routine else None,
                    "icon": logic.routine_icon(routine.get("emoji")) if routine else None,
                    "done": entry,
                }
            )
        return out

    def planned_week(self, today: date, days: int = 7) -> list[dict[str, Any]]:
        """Per-day plan for this calendar week: routine name/emoji or rest."""
        out = []
        for offset in range(days):
            day = self.week_start(today) + timedelta(days=offset)
            routine = self.routine_for(day)
            out.append(
                {
                    "date": day.isoformat(),
                    "weekday": day.isoweekday(),
                    "name": routine.get("name") if routine else None,
                    "emoji": routine.get("emoji") if routine else None,
                    "icon": logic.routine_icon(routine.get("emoji")) if routine else None,
                    "exercises": len(routine.get("ex") or []) if routine else 0,
                }
            )
        return out

    def week_history(self, today: date, weeks: int = 12) -> list[dict[str, Any]]:
        """Per-week summary for the streak heatmap: date, sets, workouts, volume."""
        out = []
        for offset in range(weeks - 1, -1, -1):
            monday = self.week_start(today) - timedelta(weeks=offset)
            sunday = monday + timedelta(days=6)
            in_week = self.workouts_between(monday, sunday)
            by_muscle = self.week_sets(today, -offset)
            tracked = self.tracked_week_sets(today, -offset)
            out.append(
                {
                    "week_start": monday.isoformat(),
                    "workouts": len(in_week),
                    # same basis as the muscle-balance state: the 14 tracked groups
                    "sets": round(sum(tracked.values()), 1),
                    "volume": round(sum(w.get("vol") or 0 for w in in_week), 1),
                    "muscles": by_muscle,
                }
            )
        return out

    def muscle_trends(self, today: date, weeks: int = 12) -> dict[str, list[float | None]]:
        """Best 1RM per muscle over the last `weeks` weekly windows (None = no data)."""
        best: dict[str, list[float | None]] = {}
        for muscle in MAP_SLUGS:
            best[muscle] = []
        for offset in range(weeks - 1, -1, -1):
            monday = self.week_start(today) - timedelta(weeks=offset)
            end = monday + timedelta(days=6)
            window_best: dict[str, float] = {}
            for workout in self.workouts_between(monday, end):
                for entry in workout.get("entries") or []:
                    info = self._info(entry.get("id"), entry)
                    if not info:
                        continue
                    for s in entry.get("sets") or []:
                        est = self._set_1rm(s)
                        if not est:
                            continue
                        for muscle, weight in self._entry_muscles(info).items():
                            if weight >= 1.0:
                                window_best[muscle] = max(window_best.get(muscle, 0), est)
            for muscle in best:
                best[muscle].append(round(window_best[muscle], 1) if muscle in window_best else None)
        return best

    def muscle_detail(self, muscle: str, today: date) -> dict[str, Any]:
        """Everything one muscle row/detail panel needs, from the state doc."""
        week = self.week_sets(today)
        trends = self.muscle_trends(today)
        last = self.muscle_last_days(today)
        fatigue_map = self.fatigue(today)
        targets = self.muscle_targets()
        exercises: dict[str, float] = {}
        best = 0.0
        for workout in self.workouts:
            for entry in workout.get("entries") or []:
                info = self._info(entry.get("id"), entry)
                if not info:
                    continue
                weight = self._entry_muscles(info).get(muscle, 0)
                if weight <= 0:
                    continue
                sets = self._working_sets(entry.get("sets"))
                if sets:
                    key = self.exercise_name(entry.get("id"), self.lang, entry)
                    exercises[key] = exercises.get(key, 0) + weight * sets
                if weight >= 1.0:  # primaries only, like best_muscle_1rm and the trend
                    for s in entry.get("sets") or []:
                        if est := self._set_1rm(s):
                            best = max(best, est)
        return {
            "week_sets": round(week.get(muscle, 0), 1),
            "target": list(targets.get(muscle, [0, 0])),
            "last_trained": last.get(muscle),
            "fatigue": fatigue_map.get(muscle, 0.0),
            "fatigue_state": self.fatigue_state(fatigue_map.get(muscle, 0.0)),
            "best_1rm": round(best, 1) if best else None,
            "trend": trends.get(muscle, []),
            "exercises": dict(sorted(exercises.items(), key=lambda kv: -kv[1])),
        }

    # --- progress series (long-term statistics, progress card) ----------------


    def daily_weights(self) -> list[tuple[date, float]]:
        """One body-weight value per day (the day's last weigh-in)."""
        out: dict[date, float] = {}
        for b in self.bodyweight:
            day, w = _day(b.get("d")), b.get("w")
            if day and isinstance(w, (int, float)) and not isinstance(w, bool) and w > 0:
                out[day] = float(w)
        return sorted(out.items())

    def history_digest(self) -> str:
        """Fingerprint of everything the statistics import feeds the recorder.

        A rev bump from settings or a plan edit alone must not re-import the
        whole history; only weigh-ins and workout history are hashed here.
        """
        h = hashlib.sha1()
        # the unit goes into the statistics' metadata, the language into their names
        h.update(f"unit={self.unit};lang={self.lang}\n".encode())
        for series in (self.daily_weights(), self.daily_volume()):
            for day, value in series:
                h.update(f"{day}:{value}\n".encode())
        for ex_id in self.top_exercises():
            for day, value in self.exercise_1rm_series(ex_id):
                h.update(f"{ex_id}:{day}:{value}\n".encode())
        return h.hexdigest()

    def daily_volume(self) -> list[tuple[date, float]]:
        """Lifted volume per training day (several workouts a day add up)."""
        out: dict[date, float] = {}
        for w in self.workouts:
            day = _day(w.get("d"))
            vol = w.get("vol")
            if day and isinstance(vol, (int, float)) and not isinstance(vol, bool):
                out[day] = out.get(day, 0.0) + float(vol)
        return sorted(out.items())

    def exercise_sessions(self) -> dict[str, int]:
        """Exercise id -> number of workouts with at least one weighted set."""
        count: dict[str, int] = {}
        for w in self.workouts:
            seen = set()
            for entry in w.get("entries") or []:
                ex_id = str(entry.get("id"))
                if ex_id in seen or not any(self._set_1rm(s) for s in entry.get("sets") or []):
                    continue
                seen.add(ex_id)
                count[ex_id] = count.get(ex_id, 0) + 1
        return count

    def top_exercises(self, n: int = 8) -> list[str]:
        """The `n` most-trained weighted exercises (most sessions first)."""
        sessions = self.exercise_sessions()
        return sorted(sessions, key=lambda k: (-sessions[k], k))[:n]

    def exercise_1rm_series(self, ex_id: str) -> list[tuple[date, float]]:
        """Best estimated 1RM per training day for one exercise."""
        out: dict[date, float] = {}
        key = str(ex_id)
        for w in self.workouts:
            day = _day(w.get("d"))
            if not day:
                continue
            for entry in w.get("entries") or []:
                if str(entry.get("id")) != key:
                    continue
                for s in entry.get("sets") or []:
                    if (est := self._set_1rm(s)) and est > out.get(day, 0):
                        out[day] = round(est, 1)
        return sorted(out.items())

    def pr_timeline(self, limit: int = 12) -> list[dict[str, Any]]:
        """Workouts that set records, newest first, with the exercises' names."""
        out = []
        for w in reversed(self.workouts):
            prs = w.get("prs") or []
            if not isinstance(prs, list) or not prs:
                continue
            records = []
            for ex_id in prs:
                best = None
                for entry in w.get("entries") or []:
                    if str(entry.get("id")) != str(ex_id):
                        continue
                    for s in entry.get("sets") or []:
                        wt = s.get("w")
                        if self._set_1rm(s) and (best is None or wt > best["weight"]):
                            best = {"weight": wt, "reps": s.get("r")}
                records.append({
                    "id": str(ex_id),
                    "name": self.exercise_name(ex_id, self.lang),
                    "names": self.exercise_names(ex_id),
                    **(best or {}),
                })
            out.append({"date": w.get("d"), "workout": w.get("name") or "Workout", "records": records})
            if len(out) >= limit:
                break
        return out

    def progress(self, today: date, days: int = 365, exercises: int = 8) -> dict[str, Any]:
        """Everything the progress card shows, in one payload."""
        since = today - timedelta(days=days)
        ex_out = []
        sessions = self.exercise_sessions()
        for ex_id in self.top_exercises(exercises):
            series = self.exercise_1rm_series(ex_id)
            recent = [(d, v) for d, v in series if d >= since]
            if not recent:
                continue
            first, last = recent[0][1], recent[-1][1]
            ex_out.append({
                "id": ex_id,
                "name": self.exercise_name(ex_id, self.lang),
                "names": self.exercise_names(ex_id),
                "sessions": sessions.get(ex_id, 0),
                "best": max(v for _, v in series),
                "current": last,
                "change": round(last - first, 1),
                "change_pct": round((last - first) / first * 100, 1) if first else None,
                "series": [{"d": d.isoformat(), "v": v} for d, v in recent],
            })
        weights = [(d, w) for d, w in self.daily_weights() if d >= since]
        return {
            "unit": self.unit,
            "days": days,
            "exercises": ex_out,
            "weight": {
                "goal": self.goal_weight(),
                "current": weights[-1][1] if weights else None,
                "start": weights[0][1] if weights else None,
                "series": [{"d": d.isoformat(), "w": w} for d, w in weights],
            },
            "prs": self.pr_timeline(),
        }

    # --- what to train today ----------------------------------------------------

    def _routine_load(self, routine: dict[str, Any]) -> dict[str, float]:
        """Set-weighted muscle load of one routine (primaries 1.0, secondaries 0.4)."""
        load: dict[str, float] = {}
        for ex in routine.get("ex") or []:
            if not isinstance(ex, dict):
                continue
            info = self._info(ex.get("id"), ex)
            sets = ex.get("sets")
            if not info or not isinstance(sets, (int, float)) or sets <= 0:
                continue
            for muscle, weight in self._entry_muscles(info).items():
                load[muscle] = load.get(muscle, 0.0) + weight * float(sets)
        return load

    def recommendation(self, today: date, top: int = 3) -> dict[str, Any]:
        """Which main muscle groups suit a session today, and the routine for them.

        Only recovered muscles (fatigue model: "ready") qualify. Among those,
        the ones furthest below their weekly set target and the longest
        untrained score highest. `kind` is "train" (muscles below), "rest"
        (nothing has recovered) or "free" (all recovered, all targets met).
        """
        fatigue = self.fatigue(today)
        week = self.week_sets(today)
        targets = self.muscle_targets()
        last = self.muscle_last_days(today)
        scores: dict[str, float] = {}
        ready: list[str] = []
        tired: list[tuple[float, str]] = []
        for muscle, default in MUSCLE_TARGETS.items():
            value = fatigue.get(muscle, 0.0)
            if self.fatigue_state(value) != "ready":
                tired.append((value, muscle))
                continue
            ready.append(muscle)
            low, high = targets.get(muscle, default)
            done = week.get(muscle, 0.0)
            if high <= 0 or done >= high:
                continue  # no target set (0–0), or the week's maximum is reached
            deficit = min(1.0, max(0.0, low - done) / low) if low else 0.0
            day = _day(last.get(muscle))
            idle = 14 if day is None else min(14, max(0, (today - day).days))
            score = round(0.65 * deficit + 0.35 * idle / 14, 3)
            if score > 0:
                scores[muscle] = score
        fatigued = [m for _, m in sorted(tired, reverse=True)]
        base = {"fatigued": fatigued, "scores": scores, "routine": None, "routine_id": None}
        if not ready:
            return {"kind": "rest", "muscles": [], **base}
        if not scores:
            return {"kind": "free", "muscles": [], **base}
        # ties: the bigger weekly target (the bigger muscle group) first
        muscles = sorted(
            scores, key=lambda m: (-scores[m], -targets.get(m, MUSCLE_TARGETS[m])[0], m)
        )[:top]
        best: tuple[float, dict[str, Any]] | None = None
        for routine in self.routines.values():
            load = self._routine_load(routine)
            fit = sum(load.get(m, 0.0) for m in muscles) - 1.5 * sum(load.get(m, 0.0) for m in fatigued)
            if fit > 0 and (best is None or fit > best[0]):
                best = (fit, routine)
        if best:
            base["routine"] = best[1].get("name") or "Workout"
            base["routine_id"] = best[1].get("id")
        return {"kind": "train", "muscles": muscles, **base}

    # --- goals and the weekly report ---------------------------------------------

    def planned_sessions(self, today: date) -> int:
        """Sessions the weekly plan (with day overrides) holds this calendar week."""
        monday = self.week_start(today)
        return sum(1 for i in range(7) if self.routine_for(monday + timedelta(days=i)))

    def weekly_report(self, today: date, week_offset: int = 0) -> dict[str, Any]:
        """Numbers for one calendar week (0 = this week, -1 = last week).

        A running week counts up to `today`; volume and sets are compared with
        the week before.
        """
        monday = self.week_start(today) + timedelta(weeks=week_offset)
        end = min(monday + timedelta(days=6), today)
        workouts = self.workouts_between(monday, end)
        prev = self.workouts_between(monday - timedelta(weeks=1), monday - timedelta(days=1))

        def _vol(items: list[dict[str, Any]]) -> float:
            return round(sum(w.get("vol") or 0 for w in items if isinstance(w.get("vol"), (int, float))), 1)

        volume, prev_volume = _vol(workouts), _vol(prev)
        sets_by_muscle = self.week_sets(today, week_offset)
        working_sets = sum(
            self._working_sets(e.get("sets")) for w in workouts for e in w.get("entries") or []
        )
        pr_ids: list[str] = []
        for w in workouts:
            for ex_id in w.get("prs") or []:
                if str(ex_id) not in pr_ids:
                    pr_ids.append(str(ex_id))
        planned = sum(1 for i in range(7) if self.routine_for(monday + timedelta(days=i)))
        missed = [
            (monday + timedelta(days=i)).isoformat() for i in range(7)
            if monday + timedelta(days=i) < today
            and self.routine_for(monday + timedelta(days=i))
            and not self.workouts_between(monday + timedelta(days=i), monday + timedelta(days=i))
        ]
        weights = [(d, w) for d, w in self.daily_weights() if monday <= d <= end]
        before = [w for d, w in self.daily_weights() if d < monday]
        start_weight = before[-1] if before else (weights[0][1] if weights else None)
        end_weight = weights[-1][1] if weights else None
        best = max(workouts, key=lambda w: w.get("vol") or 0) if workouts else None
        top = sorted(
            ((m, v) for m, v in sets_by_muscle.items() if m in MUSCLE_TARGETS), key=lambda kv: -kv[1]
        )[:3]
        return {
            "week_offset": week_offset,
            "week_start": monday.isoformat(),
            "week_end": (monday + timedelta(days=6)).isoformat(),
            "complete": monday + timedelta(days=6) < today,
            "workouts": len(workouts),
            "workout_days": len({w.get("d") for w in workouts}),
            "planned": planned,
            "missed_days": missed,
            "volume": volume,
            "previous_volume": prev_volume,
            "volume_change_pct": round((volume - prev_volume) / prev_volume * 100) if prev_volume else None,
            "working_sets": working_sets,
            "records": [
                {"id": ex_id, "name": self.exercise_name(ex_id, self.lang)} for ex_id in pr_ids
            ],
            "top_muscles": [m for m, _ in top],
            "best_workout": (
                {"name": best.get("name") or "Workout", "date": best.get("d"), "volume": best.get("vol")}
                if best else None
            ),
            "week_streak": self.week_streak(end).get("current"),
            "weight_start": start_weight,
            "weight_end": end_weight,
            "weight_change": (
                round(end_weight - start_weight, 1)
                if start_weight is not None and end_weight is not None else None
            ),
            "unit": self.unit,
        }
