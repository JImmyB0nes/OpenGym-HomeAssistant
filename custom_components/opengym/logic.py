"""Pure helpers (no Home Assistant imports) for state edits and derived values.

Everything here works on plain dicts so it can be unit-tested without HA and
re-applied to a fresh document after a 409 conflict (see
`OpenGymRuntime.async_mutate_state`).

Shapes follow openGym's `api/openapi.yaml` (State, Presence, CoachProposal,
IntegrationConnection) and the app's own readers:
- `dayPlan`   ISO date -> routine id or "rest" (wins over `week`)
- `dayNotes`  ISO date -> {tag?, text?, _ts}   (frontend/src/lib/day-notes.js)
- coach scalar changes as in frontend/src/lib/coach.js (currentValue / CHANGE_APPLY)
"""

from __future__ import annotations

import copy
import re
from datetime import date, timedelta
from typing import Any

# --- plan editing ---------------------------------------------------------------

DAY_NOTE_TAGS = ("sick", "travel", "rest", "injured")
NOTE_MAX = 500  # frontend/src/lib/history.js NOTE_MAX


class PlanEditError(ValueError):
    """A plan edit that cannot be applied (translated in the service layer)."""

    def __init__(self, key: str, **placeholders: Any) -> None:
        super().__init__(key)
        self.key = key
        self.placeholders = {k: str(v) for k, v in placeholders.items()}


def _routines(state: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        str(r["id"]): r
        for r in (state.get("routines") or [])
        if isinstance(r, dict) and "id" in r
    }


def planned_routine_id(state: dict[str, Any], day: date) -> str | None:
    """Routine id planned on `day` (dayPlan override first, then `week`), None for rest."""
    plan = state.get("dayPlan") or {}
    rid = plan.get(day.isoformat()) if isinstance(plan, dict) else None
    if rid is None:
        week = state.get("week") or {}
        # openGym numbers weekdays Sunday=0 .. Saturday=6; a day may hold a list.
        rid = week.get(str((day.weekday() + 1) % 7)) if isinstance(week, dict) else None
        if isinstance(rid, list):
            rid = rid[0] if rid else None
    if not rid or rid == "rest":
        return None
    return str(rid) if str(rid) in _routines(state) else None


def set_rest_day(state: dict[str, Any], day: date) -> dict[str, Any]:
    """Mark `day` as rest via a dayPlan override."""
    plan = dict(state.get("dayPlan") or {})
    plan[day.isoformat()] = "rest"
    state["dayPlan"] = plan
    return state


def clear_day_override(state: dict[str, Any], day: date) -> dict[str, Any]:
    """Drop a dayPlan override so the weekly plan applies again."""
    plan = dict(state.get("dayPlan") or {})
    plan.pop(day.isoformat(), None)
    state["dayPlan"] = plan
    return state


def weekly_routine_id(state: dict[str, Any], day: date) -> str | None:
    """Routine id the weekly plan (`week`, no dayPlan override) puts on `day`."""
    week = state.get("week") or {}
    rid = week.get(str((day.weekday() + 1) % 7)) if isinstance(week, dict) else None
    if isinstance(rid, list):
        rid = rid[0] if rid else None
    if not rid or rid == "rest":
        return None
    return str(rid) if str(rid) in _routines(state) else None


def set_day_routine(state: dict[str, Any], day: date, routine_id: str | None) -> dict[str, Any]:
    """Plan `routine_id` (None = rest) on `day`.

    Matching the weekly plan drops the override instead of writing one, so
    picking "what was planned anyway" leaves the document as the app would.
    """
    if routine_id is not None and str(routine_id) not in _routines(state):
        raise PlanEditError("unknown_routine", routine=routine_id)
    if weekly_routine_id(state, day) == (str(routine_id) if routine_id else None):
        return clear_day_override(state, day)
    plan = dict(state.get("dayPlan") or {})
    plan[day.isoformat()] = str(routine_id) if routine_id else "rest"
    state["dayPlan"] = plan
    return state


def move_day(state: dict[str, Any], from_day: date, to_day: date) -> dict[str, Any]:
    """Move the session planned on `from_day` to `to_day` (from becomes rest)."""
    if from_day == to_day:
        raise PlanEditError("same_day")
    rid = planned_routine_id(state, from_day)
    if rid is None:
        raise PlanEditError("nothing_planned", date=from_day.isoformat())
    plan = dict(state.get("dayPlan") or {})
    plan[to_day.isoformat()] = rid
    plan[from_day.isoformat()] = "rest"
    state["dayPlan"] = plan
    return state


def add_day_note(
    state: dict[str, Any],
    day: date,
    today: date,
    now_ms: int,
    tag: str | None = None,
    text: str | None = None,
) -> dict[str, Any]:
    """Write a day note (excuses the day from nudges); empty note clears it.

    Like the app, only today and earlier days take a note, and a cleared
    note is a stamped empty entry rather than a deleted key.
    """
    if day > today:
        raise PlanEditError("note_future")
    if tag is not None and tag not in DAY_NOTE_TAGS:
        raise PlanEditError("note_tag", tag=tag)
    clean_text = (text or "").strip()[:NOTE_MAX]
    entry: dict[str, Any] = {"_ts": int(now_ms)}
    if tag:
        entry["tag"] = tag
    if clean_text:
        entry["text"] = clean_text
    notes = dict(state.get("dayNotes") or {})
    notes[day.isoformat()] = entry
    state["dayNotes"] = notes
    return state


def set_weighin(
    state: dict[str, Any], day: str, weight: float, unit: str | None = None
) -> dict[str, Any]:
    """Upsert the day's weigh-in (`bodyweight[].w`).

    openGym stores weigh-ins in the profile's unit (`state.unit`). A weight
    given in the other unit is converted; the profile's unit is never
    changed (that is an app setting, not part of a weigh-in).
    """
    profile_unit = "lb" if state.get("unit") == "lb" else "kg"
    value = convert_weight(float(weight), unit or profile_unit, profile_unit)
    entries = [dict(b) for b in (state.get("bodyweight") or []) if isinstance(b, dict)]
    existing = next((b for b in entries if b.get("d") == day), None)
    if existing:
        existing["w"] = value
    else:
        entries.append({"d": day, "w": value})
    entries.sort(key=lambda b: b.get("d") or "")
    state["bodyweight"] = entries
    return state


# --- coach ----------------------------------------------------------------------

# Scalar change types Home Assistant applies itself (mirrors coach.js
# currentValue/CHANGE_APPLY for exactly these). Everything structural
# (add/remove/swap exercise, reorder, week, plan bundles...) stays in the app.
COACH_SCALAR_FIELDS = {
    "sets": "sets", "reps": "reps", "repsMin": "repsMin", "repsMax": "repsMax",
    "sec": "sec", "inc": "inc", "exercise-prog": "prog", "warmup": "warmup",
}
COACH_ROUTINE_FIELDS = {"rename-routine": "name", "routine-prog": "prog"}
COACH_APPLICABLE = set(COACH_SCALAR_FIELDS) | set(COACH_ROUTINE_FIELDS)
COACH_SNAPSHOT_MAX = 3  # coach.js SNAPSHOT_MAX
ROUTINE_NAME_SEEN = 80  # coach.js ROUTINE_NAME_SEEN


def coach_accept_mode(pending: dict[str, Any] | None) -> str | None:
    """How HA can accept the waiting proposal.

    "ack"    debrief: nothing to apply, accepting just records it
    "apply"  review whose every change is a scalar HA can apply
    None     nothing pending, or a plan bundle / structural change (use the app)
    """
    if not isinstance(pending, dict):
        return None
    kind = pending.get("kind")
    if kind == "debrief":
        return "ack"
    if kind == "review":
        changes = pending.get("changes") or []
        if all(isinstance(c, dict) and c.get("type") in COACH_APPLICABLE for c in changes):
            return "apply"
    return None


def _coach_current(state: dict[str, Any], change: dict[str, Any]) -> Any:
    target = change.get("target") or {}
    routine = _routines(state).get(str(target.get("routineId")))
    if routine is None:
        return KeyError
    if change.get("type") == "rename-routine":
        name = routine.get("name")
        return None if name is None else str(name)[:ROUTINE_NAME_SEEN]
    if change.get("type") in COACH_ROUTINE_FIELDS:
        return routine.get(COACH_ROUTINE_FIELDS[change["type"]])
    ex = next((e for e in routine.get("ex") or [] if str(e.get("id")) == str(target.get("exId"))), None)
    if ex is None:
        return KeyError
    return ex.get(COACH_SCALAR_FIELDS[change["type"]])


def apply_coach_changes(
    state: dict[str, Any], pending: dict[str, Any], now_ms: int
) -> tuple[list[str], list[str]]:
    """Apply a review's scalar changes in place; returns (accepted_ids, stale_ids).

    A change is stale (skipped, reported as rejected) when what it names is
    gone or `before` no longer matches the plan, like the app's markStale.
    Before touching anything a {routines, week} snapshot is pushed onto
    `coach.snapshots` (max 3) so the app's "Undo" can revert it.
    """
    accepted: list[str] = []
    stale: list[str] = []
    todo: list[dict[str, Any]] = []
    for change in pending.get("changes") or []:
        cid = str(change.get("id"))
        cur = _coach_current(state, change)
        if cur is KeyError or ("before" in change and cur != change["before"]):
            stale.append(cid)
        else:
            todo.append(change)
    if not todo:
        return accepted, stale
    coach = state.setdefault("coach", {})
    if not isinstance(coach, dict):
        coach = state["coach"] = {}
    snaps = list(coach.get("snapshots") or [])
    snaps.append({
        "at": int(now_ms),
        "proposalId": pending.get("id"),
        "label": (pending.get("summary") or "")[:120],
        "routines": copy.deepcopy(state.get("routines") or []),
        "week": copy.deepcopy(state.get("week") or {}),
    })
    coach["snapshots"] = snaps[-COACH_SNAPSHOT_MAX:]
    routines = _routines(state)
    for change in todo:
        target = change.get("target") or {}
        routine = routines[str(target.get("routineId"))]
        if change["type"] == "rename-routine":
            routine["name"] = str(change.get("after") or routine.get("name") or "")[:80]
        elif change["type"] in COACH_ROUTINE_FIELDS:
            routine[COACH_ROUTINE_FIELDS[change["type"]]] = change.get("after")
        else:
            ex = next(e for e in routine.get("ex") or [] if str(e.get("id")) == str(target.get("exId")))
            ex[COACH_SCALAR_FIELDS[change["type"]]] = change.get("after")
        accepted.append(str(change.get("id")))
    return accepted, stale


def coach_summary(status: dict[str, Any] | None) -> dict[str, Any]:
    """State + attributes for the Coach status sensor from GET /api/coach/status."""
    status = status or {}
    job = status.get("job") or None
    pending = status.get("pending") or None
    last = status.get("last") or None
    if job:
        state = str(job.get("state") or "running")
        if state not in ("queued", "running"):
            state = "running"  # any other job state openGym reports is work in progress
    elif pending:
        state = "proposal"
    else:
        state = "idle"
    changes = (pending or {}).get("changes") or []
    return {
        "state": state,
        "job_kind": (job or {}).get("kind"),
        "proposal_kind": (pending or {}).get("kind"),
        "summary": (pending or {}).get("summary"),
        "changes": len(changes),
        "change_list": [
            {"id": c.get("id"), "type": c.get("type"), "why": c.get("why"),
             "before": c.get("before"), "after": c.get("after")}
            for c in changes[:20] if isinstance(c, dict)
        ],
        "score": (pending or {}).get("score"),
        "highlights": (pending or {}).get("highlights"),
        "expires_at": (pending or {}).get("expiresAt"),
        "accept_mode": coach_accept_mode(pending),
        "last_outcome": (last or {}).get("outcome"),
        "last_kind": (last or {}).get("kind"),
        "last_reading": (last or {}).get("reading"),
        "cap": status.get("cap"),
    }


# --- heart rate -----------------------------------------------------------------

BPM_MIN, BPM_MAX = 25, 250  # frontend/src/lib/heart-rate.js
HR_ZONES = ((1, 0.50), (2, 0.60), (3, 0.70), (4, 0.80), (5, 0.90))


def hr_value(raw: Any) -> dict[str, int] | None:
    """openGym stores HR as {avg, max}; older data may hold a plain number."""
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        v = round(raw)
        return {"avg": v, "max": v} if BPM_MIN <= v <= BPM_MAX else None
    if not isinstance(raw, dict):
        return None
    try:
        avg, mx = round(float(raw.get("avg"))), round(float(raw.get("max", raw.get("avg"))))
    except (TypeError, ValueError):
        return None
    if not (BPM_MIN <= avg <= BPM_MAX and BPM_MIN <= mx <= BPM_MAX) or mx < avg:
        return None
    return {"avg": avg, "max": mx}


def hr_zone(bpm: float | None, max_hr: float) -> int | None:
    """Zone 1-5 by % of max HR (50/60/70/80/90 %); 0 below zone 1."""
    if bpm is None or not max_hr:
        return None
    pct = bpm / max_hr
    zone = 0
    for z, lo in HR_ZONES:
        if pct >= lo:
            zone = z
    return zone


def hr_zone_bounds(max_hr: float) -> dict[str, list[int]]:
    bounds = {}
    for i, (z, lo) in enumerate(HR_ZONES):
        hi = HR_ZONES[i + 1][1] if i + 1 < len(HR_ZONES) else 1.0
        bounds[f"zone_{z}"] = [round(max_hr * lo), round(max_hr * hi)]
    return bounds


def latest_watch_hr(events: list[dict[str, Any]] | None) -> dict[str, Any] | None:
    """Newest heart rate in the watch queue (setDone/setHr `hr`, or `restHr`)."""
    best: dict[str, Any] | None = None
    for i, ev in enumerate(events or []):
        if not isinstance(ev, dict):
            continue
        for key, phase in (("hr", "set"), ("restHr", "rest")):
            hr = hr_value(ev.get(key))
            if not hr:
                continue
            at = ev.get("at") if isinstance(ev.get("at"), (int, float)) else None
            rank = (at or 0, i)
            if best is None or rank >= best["_rank"]:
                best = {**hr, "phase": phase, "at": at, "type": ev.get("type"), "_rank": rank}
    if best:
        best.pop("_rank", None)
    return best


# --- live workout / rest timer --------------------------------------------------


def presence_progress(presence: dict[str, Any] | None) -> dict[str, Any]:
    """Exercise x/y and sets done/total from a Presence snapshot."""
    p = presence or {}

    def _int(key: str) -> int | None:
        v = p.get(key)
        return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None

    ex_idx, ex_total = _int("exIdx"), _int("exTotal")
    done, total = _int("setsDone"), _int("setsTotal")
    return {
        "exercise_index": ex_idx + 1 if ex_idx is not None else None,
        "exercise_total": ex_total,
        "sets_done": done,
        "sets_total": total,
        "progress": round(100 * done / total) if done is not None and total else None,
    }


def clamp_rest_seconds(seconds: float | None, default: float | None) -> int:
    """Seconds for POST /api/push/rest-timer: 1..3600, falling back to restSec / 90."""
    value = seconds if seconds else (default if isinstance(default, (int, float)) and default > 0 else 90)
    return int(max(1, min(3600, round(float(value)))))


# --- stats for the card ---------------------------------------------------------


def week_prs(workouts: list[dict[str, Any]], monday: date, today: date) -> int:
    """Personal records set in workouts of this calendar week (`prs` ids)."""
    count = 0
    for w in workouts:
        d = str(w.get("d") or "")[:10]
        if monday.isoformat() <= d <= today.isoformat():
            count += len(w.get("prs") or [])
    return count


def weight_trend(bodyweight: list[dict[str, Any]], points: int = 12) -> list[dict[str, Any]]:
    """The last `points` weigh-ins as [{d, w}], oldest first."""
    rows = [
        {"d": b.get("d"), "w": float(b["w"])}
        for b in bodyweight
        if isinstance(b, dict) and isinstance(b.get("w"), (int, float)) and b.get("d")
    ]
    rows.sort(key=lambda r: r["d"])
    return rows[-points:]


# --- integrations ---------------------------------------------------------------


def our_connections(
    connections: list[dict[str, Any]], webhook_id: str | None
) -> list[dict[str, Any]]:
    """The webhook connections that point at this HA entry.

    openGym masks `info.url` (`https://ha…/api/webhook/…7f3a`), so match on
    the visible tail of our webhook id, falling back to the default label.
    """
    hooks = [c for c in connections or [] if c.get("provider") == "webhook" or c.get("kind") == "webhook"]
    if webhook_id:
        tail = webhook_id[-4:]
        mine = [c for c in hooks if str((c.get("info") or {}).get("url") or "").endswith(tail)]
        if mine:
            return mine
    return [c for c in hooks if c.get("label") == "Home Assistant"]


def failing_connection(conn: dict[str, Any]) -> bool:
    """A connection that needs attention (deliveries failed for good)."""
    return conn.get("status") == "attention" or int(conn.get("failed") or 0) > 0


# --- routine icons ----------------------------------------------------------------
#
# openGym stores an icon *key* in a routine's `emoji` field (frontend/src/lib/glyphs.js),
# older profiles still an emoji. The app draws its own SVGs for the keys; Home Assistant
# gets the closest Material Design icon instead, so nothing has to be bundled.

GLYPH_MDI: dict[str, str] = {
    # Strength
    "figureStrength": "mdi:weight-lifter",
    "arm": "mdi:arm-flex",
    "abs": "mdi:human",
    "legs": "mdi:walk",
    "pullup": "mdi:human-handsup",
    # Equipment
    "dumbbell": "mdi:dumbbell",
    "barbell": "mdi:weight-lifter",
    "kettlebell": "mdi:kettlebell",
    "plate": "mdi:circle-double",
    "machine": "mdi:cog",
    # Cardio
    "figureRun": "mdi:run",
    "bike": "mdi:bike",
    "swim": "mdi:swim",
    "boxing": "mdi:boxing-glove",
    "timer": "mdi:timer-outline",
    # Recovery
    "stretch": "mdi:yoga",
    "moon": "mdi:weather-night",
    "heart": "mdi:heart-pulse",
    "flame": "mdi:fire",
    "bolt": "mdi:lightning-bolt",
    # the first picker's keys and what old emoji map onto
    "trophy": "mdi:trophy",
    "medal": "mdi:medal",
    "crown": "mdi:crown",
    "flag": "mdi:flag-checkered",
    "star": "mdi:star",
    "target": "mdi:target",
    "shield": "mdi:shield",
}
GLYPH_DEFAULT = "figureStrength"  # glyphs.js DEFAULT_GLYPH: a routine without an icon
GLYPH_FALLBACK_MDI = "mdi:dumbbell"  # a key this version does not know yet

# glyphs.js LEGACY: emoji stored before the icon picker -> icon key
GLYPH_LEGACY: dict[str, str] = {
    "💪": "arm", "🦾": "arm", "🫸": "figureStrength", "🫷": "pullup",
    "🏋️": "dumbbell", "🏋": "dumbbell", "🏋️‍♀️": "dumbbell",
    "🦵": "legs", "🍑": "legs",
    "🔥": "flame", "⚡": "bolt", "💥": "bolt", "🧨": "bolt", "😤": "flame",
    "🏃": "figureRun", "🏃‍♀️": "figureRun", "🚴": "bike", "🏊": "swim",
    "🤸": "stretch", "🧘": "stretch", "🧘‍♀️": "stretch",
    "🥊": "boxing", "🧗": "pullup", "⛰️": "figureRun", "🏔️": "figureRun", "🚀": "bolt",
    "🎯": "target", "🏆": "trophy", "🥇": "medal", "⭐": "star", "🌟": "star",
    "👑": "crown", "🛡️": "shield", "⚔️": "shield", "❤️‍🔥": "heart",
    "🦍": "kettlebell", "🐂": "barbell", "🐻": "kettlebell", "🦁": "boxing",
    "🐺": "figureRun", "🦈": "swim", "🤖": "machine",
}


def routine_glyph(raw: Any) -> str | None:
    """openGym's icon key for a routine's `emoji` value (glyphs.js glyphOf).

    None for a value that is neither a known key nor a known emoji.
    """
    if not raw or not isinstance(raw, str):
        return GLYPH_DEFAULT
    value = raw.strip()
    if value in GLYPH_MDI:
        return value
    if value in GLYPH_LEGACY:
        return GLYPH_LEGACY[value]
    base = [c for c in value if c not in ("\ufe0f", "\u200d")]
    if base and base[0] in GLYPH_LEGACY:
        return GLYPH_LEGACY[base[0]]
    return None


def routine_icon(raw: Any) -> str:
    """Material Design icon for a routine's `emoji` value; never the raw key."""
    key = routine_glyph(raw)
    return GLYPH_MDI.get(key or "", GLYPH_FALLBACK_MDI)


# --- exercise muscles (custom exercises) ---------------------------------------------
#
# Catalogue exercises come pre-computed from openGym's own muscleWeightsOf() (see
# scripts/build_exercise_db.mjs). Custom exercises carry free text or just a body part;
# this mirrors frontend/src/lib/muscles.js for them.

MUSCLE_SLUGS = (
    "trapezius", "deltoids", "chest", "upper-back", "serratus",
    "biceps", "triceps", "forearm",
    "abs", "obliques", "lower-back",
    "gluteal", "quadriceps", "hamstring", "adductors", "hip-flexors",
    "calves", "tibialis",
)
MUSCLE_ALIAS: dict[str, str | None] = {
    "abs": "abs", "pectorals": "chest", "biceps": "biceps", "glutes": "gluteal",
    "delts": "deltoids", "triceps": "triceps", "upper back": "upper-back",
    "lats": "upper-back", "calves": "calves", "quads": "quadriceps",
    "forearms": "forearm", "hamstrings": "hamstring", "spine": "lower-back",
    "traps": "trapezius", "adductors": "adductors", "serratus anterior": "serratus",
    "abductors": "gluteal", "levator scapulae": "trapezius",
    "shoulders": "deltoids", "deltoids": "deltoids", "rear deltoids": "deltoids",
    "rotator cuff": "deltoids", "quadriceps": "quadriceps", "core": "abs",
    "abdominals": "abs", "lower abs": "abs", "chest": "chest", "upper chest": "chest",
    "hip flexors": "hip-flexors", "obliques": "obliques", "lower back": "lower-back",
    "rhomboids": "upper-back", "trapezius": "trapezius", "back": "upper-back",
    "latissimus dorsi": "upper-back", "brachialis": "biceps", "soleus": "calves",
    "shins": "tibialis", "wrists": "forearm", "wrist flexors": "forearm",
    "wrist extensors": "forearm", "grip muscles": "forearm", "groin": "adductors",
    "inner thighs": "adductors",
    "ankles": None, "feet": None, "hands": None, "ankle stabilizers": None,
    "sternocleidomastoid": None,
}
MUSCLES_BY_BODYPART: dict[str, dict[str, float]] = {
    "chest": {"chest": 1},
    "back": {"upper-back": 0.75, "lower-back": 0.25},
    "shoulders": {"deltoids": 1},
    "upper arms": {"biceps": 0.5, "triceps": 0.5},
    "lower arms": {"forearm": 1},
    "waist": {"abs": 0.7, "obliques": 0.3},
    "upper legs": {"quadriceps": 0.4, "hamstring": 0.35, "gluteal": 0.25},
    "lower legs": {"calves": 0.8, "tibialis": 0.2},
    "neck": {"trapezius": 1},
    "full body": {"chest": 0.2, "upper-back": 0.2, "gluteal": 0.2,
                  "quadriceps": 0.2, "hamstring": 0.1, "abs": 0.1},
    "cardio": {},
}
_SECONDARY = 0.4


def _as_list(value: Any) -> list[Any]:
    if isinstance(value, list):
        return value
    return [] if value is None or value == "" else [value]


def canonical_muscle(value: Any) -> str | None:
    name = str(value or "").lower().strip()
    if name in MUSCLE_SLUGS:
        return name
    return MUSCLE_ALIAS.get(name)


def custom_muscle_weights(ex: dict[str, Any]) -> dict[str, float]:
    """muscles.js weightsOf() for a custom exercise or a history snapshot."""
    weights = ex.get("muscleWeights")
    if isinstance(weights, dict):
        snap = {
            slug: float(w) for slug, w in weights.items()
            if slug in MUSCLE_SLUGS and isinstance(w, (int, float)) and 0 < w <= 1
        }
        if snap:
            return snap
    out: dict[str, float] = {}

    def add(name: Any, w: float) -> None:
        if slug := canonical_muscle(name):
            out[slug] = max(out.get(slug, 0.0), w)

    primary = next((ex[k] for k in ("primaries", "primaryMuscles", "primary") if k in ex), None)
    secondary = next((ex[k] for k in ("secondaries", "secondaryMuscles", "secondary") if k in ex), None)
    parts = [*_as_list(primary), *_as_list(secondary)]
    groups = next((ex[k] for k in ("muscleGroups", "muscles", "targetMuscles") if k in ex), None)
    if any(canonical_muscle(v) for v in parts):
        for m in _as_list(primary):
            add(m, 1.0)
        for m in _as_list(secondary):
            add(m, _SECONDARY)
    elif groups:
        for m in _as_list(groups):
            add(m, 1.0)
    else:
        add(ex.get("tg"), 1.0)
        add(ex.get("mg"), _SECONDARY)
        for m in _as_list(ex.get("sm")):
            add(m, _SECONDARY)
    if not out:
        out = dict(MUSCLES_BY_BODYPART.get(str(ex.get("bp") or ""), {}))
    return {k: float(v) for k, v in out.items() if v > 0}


def cap_words(text: str) -> str:
    """format.js capWords: upper-case the first letter of every word."""
    out = []
    prev = ""
    for ch in text:
        out.append(ch.upper() if (prev == "" or prev in " (-/\t\n") and ch.islower() else ch)
        prev = ch
    return "".join(out)


# --- week streak (frontend/src/lib/streak.js) -------------------------------------------

STREAK_FREEZE_EVERY = 4
STREAK_FREEZE_MAX = 2


def week_streak(workout_days: list[date], today: date, week_start: int = 0) -> dict[str, Any]:
    """openGym's week streak: weeks in a row with a workout, with freezes.

    `week_start` is 0 for Monday, 6 for Sunday (date.weekday()). The current
    week without a workout is open: it neither counts nor breaks the run.
    """

    def key(d: date) -> date:
        return d - timedelta(days=(d.weekday() - week_start) % 7)

    cur = key(today)
    trained = {key(d) for d in workout_days if d and key(d) <= cur}
    empty = {"current": 0, "best": 0, "freezes": 0, "this_week_done": False}
    if not trained:
        return empty
    wk = max(min(trained), cur - timedelta(weeks=1500))
    run = best = freezes = earned = 0
    while wk <= cur:
        if wk in trained:
            run += 1
            earned += 1
            if earned % STREAK_FREEZE_EVERY == 0 and freezes < STREAK_FREEZE_MAX:
                freezes += 1
        elif wk != cur:
            if freezes > 0:
                freezes -= 1
            else:
                run = earned = freezes = 0
        best = max(best, run)
        wk += timedelta(weeks=1)
    return {"current": run, "best": best, "freezes": freezes, "this_week_done": cur in trained}


# --- logbook (webhook events as readable lines) -----------------------------------

_LOGBOOK_TEXT = {
    "en": {
        "finished": "finished {name}",
        "finished_stats": "finished {name} ({stats})",
        "volume": "{volume} {unit} volume",
        "sets": "{n} sets",
        "minutes": "{n} min",
        "pr_one": "set a new personal record: {records}",
        "pr_many": "set {n} new personal records: {records}",
        "weighin": "logged a weigh-in: {weight} {unit}",
        "test": " (test)",
        "workout": "a workout",
    },
    "de": {
        "finished": "hat {name} beendet",
        "finished_stats": "hat {name} beendet ({stats})",
        "volume": "{volume} {unit} Volumen",
        "sets": "{n} Sätze",
        "minutes": "{n} min",
        "pr_one": "hat einen neuen Rekord aufgestellt: {records}",
        "pr_many": "hat {n} neue Rekorde aufgestellt: {records}",
        "weighin": "hat eine Wägung eingetragen: {weight} {unit}",
        "test": " (Test)",
        "workout": "ein Workout",
    },
}


def _lang(lang: str | None) -> str:
    return "de" if str(lang or "").lower().startswith("de") else "en"


def _fmt_num(value: Any, lang: str) -> str:
    """1234.5 -> "1,234.5" (en) / "1.234,5" (de); integers without decimals."""
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return str(value)
    text = f"{value:,.1f}".rstrip("0").rstrip(".")
    if lang == "de":
        text = text.replace(",", "\0").replace(".", ",").replace("\0", ".")
    return text


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _obj(value: Any) -> dict[str, Any]:
    """A payload field that should be an object; anything else reads as empty."""
    return value if isinstance(value, dict) else {}


def logbook_message(event_type: str, event_data: dict[str, Any] | None, lang: str | None = "en") -> str:
    """One logbook line for an openGym webhook event (payload v1, docs/INTEGRATIONS.md)."""
    t = _LOGBOOK_TEXT[_lang(lang)]
    lang = _lang(lang)
    data = _obj(_obj(event_data).get("data"))
    suffix = t["test"] if (event_data or {}).get("test") else ""
    if event_type == "workout.finished":
        workout = _obj(data.get("workout"))
        name = workout.get("name") or t["workout"]
        totals = _obj(workout.get("totals"))
        unit = workout.get("unit") or "kg"
        stats = []
        if isinstance(totals.get("volume"), (int, float)) and totals["volume"] > 0:
            stats.append(t["volume"].format(volume=_fmt_num(totals["volume"], lang), unit=unit))
        if isinstance(totals.get("sets"), int) and totals["sets"] > 0:
            stats.append(t["sets"].format(n=totals["sets"]))
        if isinstance(workout.get("durationMin"), (int, float)) and workout["durationMin"] > 0:
            stats.append(t["minutes"].format(n=int(workout["durationMin"])))
        key = "finished_stats" if stats else "finished"
        return t[key].format(name=name, stats=", ".join(stats)) + suffix
    if event_type == "workout.pr":
        unit = data.get("unit") or "kg"
        parts = []
        for record in _list(data.get("records")):
            if not isinstance(record, dict):
                continue
            label = str(record.get("name") or record.get("id") or "?")
            if isinstance(record.get("weight"), (int, float)):
                label += f" {_fmt_num(record['weight'], lang)} {unit}"
                if isinstance(record.get("reps"), (int, float)):
                    label += f" × {int(record['reps'])}"
            parts.append(label)
        if not parts:
            parts.append(str(_obj(data.get("workout")).get("name") or t["workout"]))
        key = "pr_one" if len(parts) == 1 else "pr_many"
        return t[key].format(n=len(parts), records=", ".join(parts[:5])) + suffix
    if event_type == "weighin.logged":
        weighin = _obj(data.get("weighin"))
        return t["weighin"].format(
            weight=_fmt_num(weighin.get("weight"), lang), unit=weighin.get("unit") or "kg"
        ) + suffix
    return event_type + suffix


# --- Assist (voice) answers -----------------------------------------------------

_SPEECH = {
    "en": {
        "no_entry": "openGym is not set up or not reachable right now.",
        "next_today": "Your next workout is {name}, today.",
        "next_tomorrow": "Your next workout is {name}, tomorrow.",
        "next_in": "Your next workout is {name}, in {n} days on {weekday}.",
        "next_none": "No workout is planned for the next two weeks.",
        "next_exercises": " {n} exercises, {sets} sets.",
        "exercise_one": "exercise", "exercise_many": "exercises", "set_one": "set", "set_many": "sets",
        "week": "This week: {n} workouts, {volume} {unit} volume.",
        "week_one": "This week: 1 workout, {volume} {unit} volume.",
        "week_none": "No workout yet this week.",
        "streak": " Week streak: {n}.",
        "weighin": "Logged {weight} {unit}.",
        "weighin_goal": "Logged {weight} {unit}. {delta} {unit} to your goal.",
        "weighin_at_goal": "Logged {weight} {unit}. You are at your goal weight.",
        "weighin_to_gain": "Logged {weight} {unit}. {delta} {unit} to gain to your goal.",
        "bad_weight": "I did not understand the weight.",
        "rest_started": "Rest timer started for {seconds} seconds.",
        "rest_cancelled": "Rest timer stopped.",
        "coach_off": "The Coach is not set up on your openGym instance.",
        "coach_refused": "The Coach can't take this right now: {reason}",
        "coach_thinking": "The Coach is still thinking. The answer will show up as a notification in Home Assistant.",
        "coach_failed": "The Coach could not answer: {reason}",
        "coach_no_question": "What should I ask the Coach?",
        "debrief": "Score {score} out of 10. {summary}",
        "debrief_no_score": "{summary}",
        "recommend": "Ideal today: {muscles}.",
        "recommend_routine": " Your routine {routine} fits.",
        "recommend_rest": "Better take a rest today, {muscles} still need to recover.",
        "recommend_rest_all": "Better take a rest today, your muscles still need to recover.",
        "recommend_free": "Everything is recovered and your weekly targets are met. Train what you like.",
        "and": "and",
        "last_none": "You have not logged a workout yet.",
        "last": "Your last workout was {name} {when}.",
        "today": "today",
        "yesterday": "yesterday",
        "days_ago": "{n} days ago",
        "weekdays": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
    },
    "de": {
        "no_entry": "openGym ist nicht eingerichtet oder gerade nicht erreichbar.",
        "next_today": "Dein nächstes Training ist {name}, heute.",
        "next_tomorrow": "Dein nächstes Training ist {name}, morgen.",
        "next_in": "Dein nächstes Training ist {name}, in {n} Tagen am {weekday}.",
        "next_none": "In den nächsten zwei Wochen ist kein Training geplant.",
        "next_exercises": " {n} Übungen, {sets} Sätze.",
        "exercise_one": "Übung", "exercise_many": "Übungen", "set_one": "Satz", "set_many": "Sätze",
        "week": "Diese Woche: {n} Trainings, {volume} {unit} Volumen.",
        "week_one": "Diese Woche: 1 Training, {volume} {unit} Volumen.",
        "week_none": "Diese Woche hast du noch nicht trainiert.",
        "streak": " Wochenserie: {n}.",
        "weighin": "{weight} {unit} eingetragen.",
        "weighin_goal": "{weight} {unit} eingetragen. Noch {delta} {unit} bis zum Ziel.",
        "weighin_at_goal": "{weight} {unit} eingetragen. Du hast dein Zielgewicht erreicht.",
        "weighin_to_gain": "{weight} {unit} eingetragen. Noch {delta} {unit} zuzunehmen bis zum Ziel.",
        "bad_weight": "Das Gewicht habe ich nicht verstanden.",
        "rest_started": "Pausentimer für {seconds} Sekunden gestartet.",
        "rest_cancelled": "Pausentimer gestoppt.",
        "coach_off": "Der Coach ist auf deiner openGym-Instanz nicht eingerichtet.",
        "coach_refused": "Der Coach kann das gerade nicht übernehmen: {reason}",
        "coach_thinking": "Der Coach denkt noch nach. Die Antwort kommt als Benachrichtigung in Home Assistant.",
        "coach_failed": "Der Coach konnte nicht antworten: {reason}",
        "coach_no_question": "Was soll ich den Coach fragen?",
        "debrief": "{score} von 10 Punkten. {summary}",
        "debrief_no_score": "{summary}",
        "recommend": "Heute ideal: {muscles}.",
        "recommend_routine": " Dazu passt deine Routine {routine}.",
        "recommend_rest": "Heute lieber Pause, {muscles} brauchen noch Erholung.",
        "recommend_rest_all": "Heute lieber Pause, deine Muskeln brauchen noch Erholung.",
        "recommend_free": "Alles ist erholt und deine Wochenziele sind erreicht. Trainier, worauf du Lust hast.",
        "and": "und",
        "last_none": "Du hast noch kein Training eingetragen.",
        "last": "Dein letztes Training war {name}, {when}.",
        "today": "heute",
        "yesterday": "gestern",
        "days_ago": "vor {n} Tagen",
        "weekdays": ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"],
    },
}


def speech(key: str, lang: str | None, **kwargs: Any) -> str:
    """A voice answer in German or English (everything else gets English)."""
    lang = _lang(lang)
    fmt = {k: (_fmt_num(v, lang) if isinstance(v, float) else v) for k, v in kwargs.items()}
    return _SPEECH[lang][key].format(**fmt)


def speech_next(nxt: dict[str, Any] | None, today: date, lang: str | None) -> str:
    """'Your next workout is Push, tomorrow. 5 exercises, 18 sets.'"""
    if not nxt:
        return speech("next_none", lang)
    day = date.fromisoformat(nxt["date"])
    n = (day - today).days
    name = nxt.get("name") or "Workout"
    if n <= 0:
        text = speech("next_today", lang, name=name)
    elif n == 1:
        text = speech("next_tomorrow", lang, name=name)
    else:
        weekday = _SPEECH[_lang(lang)]["weekdays"][day.weekday()]
        text = speech("next_in", lang, name=name, n=n, weekday=weekday)
    exercises = nxt.get("exercises") or []
    if exercises:
        t = _SPEECH[_lang(lang)]
        n, sets = len(exercises), int(nxt.get("total_sets") or 0)
        text += f" {n} {t['exercise_one' if n == 1 else 'exercise_many']}, {sets} {t['set_one' if sets == 1 else 'set_many']}."
    return text


def speech_days_ago(n: int, lang: str | None) -> str:
    if n <= 0:
        return speech("today", lang)
    if n == 1:
        return speech("yesterday", lang)
    return speech("days_ago", lang, n=n)


LB_PER_KG = 2.20462


def convert_weight(value: float, from_unit: str, to_unit: str) -> float:
    """kg <-> lb, rounded to 0.1 like openGym stores weigh-ins."""
    if from_unit == to_unit:
        return round(value, 1)
    if from_unit == "lb" and to_unit == "kg":
        return round(value / LB_PER_KG, 1)
    if from_unit == "kg" and to_unit == "lb":
        return round(value * LB_PER_KG, 1)
    return round(value, 1)


def parse_spoken_number(value: Any) -> float | None:
    """'80,4' / '80.4' / '80 komma 4' / '80 point 4' / '80 kilo' -> 80.4."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    text = str(value or "").strip().lower()
    for word in (" komma ", " comma ", " point ", " punkt "):
        text = text.replace(word, ".")
    text = text.replace(",", ".")
    match = re.search(r"\d+(?:\.\d+)?", text.replace(" ", ""))
    if not match:
        return None
    try:
        return float(match.group(0))
    except ValueError:  # pragma: no cover - the regex only matches numbers
        return None


# --- Coach results ------------------------------------------------------------


def debrief_summary(pending: dict[str, Any] | None) -> dict[str, Any]:
    """The readable part of a debrief proposal (CoachProposal, kind `debrief`)."""
    p = pending or {}

    def _texts(key: str) -> list[str]:
        return [str(x) for x in (p.get(key) or []) if isinstance(x, (str, int, float))][:10]

    workout = p.get("workout") if isinstance(p.get("workout"), dict) else {}
    score = p.get("score")
    return {
        "score": score if isinstance(score, int) and not isinstance(score, bool) else None,
        "summary": str(p.get("summary") or ""),
        "highlights": _texts("highlights"),
        "watch": _texts("watch"),
        "next_time": _texts("nextTime"),
        "workout": workout.get("name") or None,
        "workout_date": workout.get("d") or workout.get("date") or None,
    }


def speech_debrief(result: dict[str, Any], lang: str | None) -> str:
    summary = result.get("summary") or " ".join(result.get("highlights") or [])
    if result.get("score") is not None:
        return speech("debrief", lang, score=result["score"], summary=summary).strip()
    return speech("debrief_no_score", lang, summary=summary).strip()


def coach_refusal_text(code: str | None, message: str | None, lang: str | None) -> str:
    """A voice line for a refused Coach job (409 busy, 429 cap, 403 consent...)."""
    reason = message or code or "?"
    return speech("coach_refused", lang, reason=reason.rstrip("."))


def coach_notification(kind: str, result: dict[str, Any], lang: str | None) -> tuple[str, str]:
    """(title, message) for a persistent notification with a late Coach result."""
    de = _lang(lang) == "de"
    if result.get("status") == "failed":
        title = "openGym Coach"
        return title, speech("coach_failed", lang, reason=result.get("error") or "?")
    if kind == "ask":
        title = "openGym Coach – Antwort" if de else "openGym Coach – answer"
        question = result.get("question")
        body = str(result.get("answer") or "")
        return title, (f"**{question}**\n\n{body}" if question else body)
    title = "openGym Coach – Trainingsauswertung" if de else "openGym Coach – workout debrief"
    parts = [speech_debrief(result, lang)]
    for label_de, label_en, key in (("Stark", "Highlights", "highlights"), ("Im Blick behalten", "Watch", "watch"),
                                    ("Nächstes Mal", "Next time", "next_time")):
        items = result.get(key) or []
        if items:
            parts.append(f"**{label_de if de else label_en}**\n" + "\n".join(f"- {x}" for x in items))
    return title, "\n\n".join(parts)


# --- event entities ------------------------------------------------------------


def event_attributes(og_type: str, event_data: dict[str, Any] | None) -> dict[str, Any]:
    """Flat, automation-friendly attributes for an openGym event (payload v1)."""
    ev = _obj(event_data)
    data = _obj(ev.get("data"))
    out: dict[str, Any] = {"test": bool(ev.get("test"))}
    if og_type == "workout.finished":
        w = _obj(data.get("workout"))
        totals = _obj(w.get("totals"))
        out.update({
            "name": w.get("name"), "date": w.get("date"), "duration_min": w.get("durationMin"),
            "volume": totals.get("volume"), "sets": totals.get("sets"), "reps": totals.get("reps"),
            "exercises": totals.get("exercises"), "unit": w.get("unit"),
            "records": [r.get("name") for r in _list(w.get("records")) if isinstance(r, dict)][:20],
        })
    elif og_type == "workout.pr":
        w = _obj(data.get("workout"))
        out.update({
            "workout": w.get("name"), "date": w.get("date"), "unit": data.get("unit"),
            "records": [
                {"name": r.get("name"), "weight": r.get("weight"), "reps": r.get("reps")}
                for r in _list(data.get("records")) if isinstance(r, dict)
            ][:20],
        })
    elif og_type == "weighin.logged":
        b = _obj(data.get("weighin"))
        out.update({"weight": b.get("weight"), "unit": b.get("unit"), "date": b.get("date")})
    return out


# --- what to train today --------------------------------------------------------

MUSCLE_NAMES = {
    "en": {"chest": "chest", "upper-back": "upper back", "deltoids": "shoulders", "biceps": "biceps",
           "triceps": "triceps", "quadriceps": "quads", "hamstring": "hamstrings", "gluteal": "glutes",
           "calves": "calves", "abs": "core"},
    "de": {"chest": "Brust", "upper-back": "oberer Rücken", "deltoids": "Schultern", "biceps": "Bizeps",
           "triceps": "Trizeps", "quadriceps": "Beinstrecker", "hamstring": "Beinbeuger", "gluteal": "Gesäß",
           "calves": "Waden", "abs": "Bauch"},
}


def muscle_list(slugs: list[str], lang: str | None) -> str:
    """"Brust, Schultern und Trizeps" / "chest, shoulders and triceps"."""
    names = [MUSCLE_NAMES[_lang(lang)].get(s, s) for s in slugs]
    if len(names) <= 1:
        return "".join(names)
    return f"{', '.join(names[:-1])} {_SPEECH[_lang(lang)]['and']} {names[-1]}"


def recommendation_text(rec: dict[str, Any], lang: str | None) -> str:
    """Voice/notification line for OpenGymState.recommendation()."""
    if rec.get("kind") == "rest":
        tired = rec.get("fatigued") or []
        if tired:
            return speech("recommend_rest", lang, muscles=muscle_list(tired[:3], lang))
        return speech("recommend_rest_all", lang)
    if rec.get("kind") == "free":
        return speech("recommend_free", lang)
    text = speech("recommend", lang, muscles=muscle_list(rec.get("muscles") or [], lang))
    if rec.get("routine"):
        text += speech("recommend_routine", lang, routine=rec["routine"])
    return text


def recommendation_state(rec: dict[str, Any], lang: str | None) -> str:
    """Short sensor state: "Rücken, Bizeps und Waden", "Pause" or "Freie Wahl"."""
    de = _lang(lang) == "de"
    if rec.get("kind") == "rest":
        return "Pause" if de else "Rest"
    if rec.get("kind") == "free":
        return "Freie Wahl" if de else "Free choice"
    return muscle_list(rec.get("muscles") or [], lang)[:255]


def coach_logbook_message(kind: str, result: dict[str, Any], lang: str | None) -> str:
    """Logbook line for a Coach result Home Assistant asked for."""
    de = _lang(lang) == "de"
    if result.get("status") == "failed":
        return (f"Coach konnte nicht antworten: {result.get('error')}" if de
                else f"Coach could not answer: {result.get('error')}")
    if kind == "ask":
        answer = " ".join(str(result.get("answer") or "").split())
        if len(answer) > 200:
            answer = answer[:199].rstrip() + "…"
        return f"Coach: {answer}"
    score = result.get("score")
    workout = result.get("workout") or ("das Training" if de else "the workout")
    head = (f"Coach bewertet {workout}" if de else f"Coach rated {workout}")
    head += f": {score}/10" if score is not None else ""
    summary = " ".join(str(result.get("summary") or "").split())
    if len(summary) > 160:
        summary = summary[:159].rstrip() + "…"
    return f"{head} – {summary}" if summary else head


def ms_to_dt(value: Any):
    """openGym epoch milliseconds -> aware UTC datetime (None if not a number)."""
    from datetime import datetime, timezone

    if not isinstance(value, (int, float)) or isinstance(value, bool) or value <= 0:
        return None
    try:
        return datetime.fromtimestamp(value / 1000, tz=timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None


# --- weekly report -------------------------------------------------------------


def weekly_report_text(report: dict[str, Any], lang: str | None) -> str:
    """'Diese Woche: 4 Trainings (Plan: 4), 18,2 t Volumen (+12 %), 2 Rekorde: …'."""
    de = _lang(lang) == "de"
    lang = _lang(lang)
    unit = report.get("unit") or "kg"
    n, planned = report.get("workouts") or 0, report.get("planned") or 0
    offset = report.get("week_offset", 0)
    if offset == 0:
        head = "Diese Woche" if de else "This week"
    elif offset == -1:
        head = "Letzte Woche" if de else "Last week"
    else:
        head = f"Woche ab {report.get('week_start')}" if de else f"Week of {report.get('week_start')}"
    if not n:
        line = f"{head}: noch kein Training." if de else f"{head}: no workout yet."
        if planned:
            line += f" Geplant waren {planned}." if de else f" {planned} were planned."
        return line
    count = (f"{n} Training" if n == 1 else f"{n} Trainings") if de else (f"{n} workout" if n == 1 else f"{n} workouts")
    if planned:
        count += f" (Plan: {planned})" if de else f" (plan: {planned})"
    volume = report.get("volume") or 0
    vol_text = (f"{_fmt_num(round(volume / 1000, 1), lang)} t" if volume >= 10000 and unit == "kg"
                else f"{_fmt_num(round(volume), lang)} {unit}")
    parts = [count, f"{vol_text} {'Volumen' if de else 'volume'}"]
    change = report.get("volume_change_pct")
    if change is not None:
        parts[-1] += f" ({'+' if change > 0 else ''}{change} %)"
    records = [r["name"] for r in report.get("records") or []]
    if records:
        label = ("1 Rekord" if len(records) == 1 else f"{len(records)} Rekorde") if de else (
            "1 record" if len(records) == 1 else f"{len(records)} records")
        parts.append(f"{label}: {', '.join(records[:3])}")
    text = f"{head}: " + ", ".join(parts) + "."
    streak = report.get("week_streak") or 0
    if streak > 1:
        text += f" Wochenserie: {streak}." if de else f" Week streak: {streak}."
    if report.get("weight_change") is not None and report.get("weight_end") is not None:
        delta = report["weight_change"]
        sign = "+" if delta > 0 else ("−" if delta < 0 else "±")
        text += (f" Gewicht {_fmt_num(report['weight_end'], lang)} {unit} ({sign}{_fmt_num(abs(delta), lang)})."
                 if de else f" Weight {_fmt_num(report['weight_end'], lang)} {unit} ({sign}{_fmt_num(abs(delta), lang)}).")
    missed = len(report.get("missed_days") or [])
    if missed:
        text += (f" {missed} geplante{'s' if missed == 1 else ''} Training{'' if missed == 1 else 's'} ausgelassen."
                 if de else f" {missed} planned workout{'' if missed == 1 else 's'} missed.")
    return text


# --- cohort comparison -----------------------------------------------------------


def cohort_reason(cohort: dict[str, Any] | None) -> str | None:
    """Why there is no comparison: off, not_sharing, too_few — None if there is one."""
    c = cohort or {}
    if c.get("ok"):
        return None
    if c.get("enabled") is False:
        return "off"
    if c.get("sharing") is False:
        return "not_sharing"
    return "too_few"


def cohort_text(cohort: dict[str, Any] | None, lang: str | None) -> str:
    """A voice line for the cohort comparison (GET /api/coach/cohort)."""
    de = _lang(lang) == "de"
    lang = _lang(lang)
    reason = cohort_reason(cohort)
    if cohort is None:
        return speech("coach_off", lang)
    if reason == "off":
        return ("Der Vergleich ist auf deiner openGym-Instanz ausgeschaltet." if de
                else "The comparison is switched off on your openGym instance.")
    if reason == "not_sharing":
        return ("Du teilst deine Werte nicht für den Vergleich. Das kannst du im Coach von openGym einschalten." if de
                else "You don't share your numbers for the comparison. You can switch that on in openGym's Coach.")
    if reason == "too_few":
        return ("Für einen Vergleich teilen noch zu wenige ihre Werte." if de
                else "Not enough people share their numbers for a comparison yet.")
    parts = []
    rank = cohort.get("rankPct")
    if isinstance(rank, (int, float)):
        parts.append(f"Du bist stärker als {rank} % der Vergleichsgruppe." if de
                     else f"You are stronger than {rank} % of the group.")
    spw = cohort.get("sessionsPerWeek") or {}
    if isinstance(spw.get("you"), (int, float)) and isinstance(spw.get("median"), (int, float)):
        parts.append(
            f"Du trainierst {_fmt_num(float(spw['you']), lang)}-mal pro Woche, der Median liegt bei {_fmt_num(float(spw['median']), lang)}."
            if de else
            f"You train {_fmt_num(float(spw['you']), lang)} times a week, the median is {_fmt_num(float(spw['median']), lang)}.")
    people = cohort.get("people")
    if isinstance(people, int):
        parts.append(f"Verglichen mit {people} Personen." if de else f"Compared with {people} people.")
    return " ".join(parts) or (
        "Für den Vergleich gibt es noch keine Werte." if de else "There are no numbers to compare yet.")



def set_goal_weight(state: dict[str, Any], weight: float | None) -> dict[str, Any]:
    """openGym's goal weight (`targetW`, flat in the document; null = no goal)."""
    value = round(float(weight), 1) if weight else None
    state["targetW"] = value
    settings = state.get("settings")
    if isinstance(settings, dict) and "targetW" in settings:
        settings["targetW"] = value  # older documents keep it there; the reader falls back to it
    return state



def session_logbook_message(started: bool, data: dict[str, Any], lang: str | None) -> str:
    """'hat ein Training gestartet (Push)' / 'beendete das Training nach 54 min'."""
    de = _lang(lang) == "de"
    name = data.get("name")
    if started:
        text = "hat ein Training gestartet" if de else "started a workout"
        return f"{text} ({name})" if name else text
    minutes = data.get("duration_min")
    text = "hat das Training beendet" if de else "finished the workout"
    if name:
        text += f" ({name})"
    if isinstance(minutes, int) and minutes > 0:
        text += f" nach {minutes} min" if de else f" after {minutes} min"
    return text


def goal_text(done: int, goal: int, lang: str | None) -> str:
    """Voice line for the weekly workout goal."""
    de = _lang(lang) == "de"
    if not goal:
        return ("Du hast kein Wochenziel und keinen Wochenplan." if de
                else "You have no weekly goal and no weekly plan.")
    if done >= goal:
        return (f"Wochenziel erreicht: {done} von {goal} Trainings." if de
                else f"Weekly goal reached: {done} of {goal} workouts.")
    left = goal - done
    if de:
        return f"{done} von {goal} Trainings geschafft, noch {left} diese Woche."
    return f"{done} of {goal} workouts done, {left} to go this week."



GOAL_TOLERANCE = 0.05  # openGym's Home view: |goal - weight| < 0.05 counts as reached


def goal_status(weight: float | None, goal: float | None) -> str | None:
    """'reached', 'lose' or 'gain' like openGym shows it (None without goal/weight)."""
    if weight is None or goal is None:
        return None
    if abs(goal - weight) < GOAL_TOLERANCE:
        return "reached"
    return "gain" if goal > weight else "lose"
