"""Constants for the openGym integration."""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path
from typing import Final

DOMAIN = "opengym"

MANIFEST_PATH = Path(__file__).parent / "manifest.json"
try:
    INTEGRATION_VERSION: Final[str] = json.loads(
        MANIFEST_PATH.read_text(encoding="utf-8")
    ).get("version", "0.0.0")
except (OSError, ValueError):  # pragma: no cover
    INTEGRATION_VERSION = "0.0.0"

URL_BASE: Final[str] = "/opengym"
JSMODULES: Final[list[dict[str, str]]] = [
    {
        "name": "openGym Muscle Card",
        "filename": "opengym-muscle-card.js",
        "version": INTEGRATION_VERSION,
    }
]

CONF_URL = "url"
CONF_TOKEN = "token"
CONF_SECRET = "secret"
CONF_NAME = "name"
CONF_WEBHOOK_ID = "webhook_id"
CONF_POLL_INTERVAL = "poll_interval"
CONF_AUTO_WEBHOOK = "auto_webhook"

ATTR_EVENT_ID = "event_id"
ATTR_EVENT_TYPE = "event_type"

HEADER_SIGNATURE = "X-OpenGym-Signature"
HEADER_EVENT = "X-OpenGym-Event"
HEADER_DELIVERY = "X-OpenGym-Delivery"

EVENT_TYPES: Final = {
    "workout.finished": "opengym_workout_finished",
    "workout.pr": "opengym_personal_record",
    "weighin.logged": "opengym_weighin_logged",
}

EVENT_COACH_ANSWER: Final = "opengym_coach_answer"
EVENT_COACH_DEBRIEF: Final = "opengym_coach_debrief"
EVENT_WORKOUT_STARTED: Final = "opengym_workout_started"
EVENT_WORKOUT_ENDED: Final = "opengym_workout_ended"
WATCH_SESSION_WINDOW = 10 * 60

SIGNATURE_MAX_AGE = 300

DEFAULT_POLL_INTERVAL = 15
MIN_POLL_INTERVAL = 1
MAX_POLL_INTERVAL = 1440

CONF_REV_INTERVAL = "rev_interval"
DEFAULT_REV_INTERVAL = 30
MAX_REV_INTERVAL = 3600
CONF_MAX_HEART_RATE = "max_heart_rate"
DEFAULT_MAX_HEART_RATE = 190
CONF_ASSIST_SENTENCES = "assist_sentences"
CONF_IMPORT_STATISTICS = "import_statistics"
DEFAULT_ASSIST_SENTENCES = True
DEFAULT_IMPORT_STATISTICS = True

SERVICE_LOG_WEIGHIN = "log_weighin"
SERVICE_TRIGGER_TEST = "trigger_test_event"
SERVICE_GET_WORKOUT_HISTORY = "get_workout_history"
SERVICE_GET_ROUTINES = "get_routines"
SERVICE_START_REST_TIMER = "start_rest_timer"
SERVICE_CANCEL_REST_TIMER = "cancel_rest_timer"
SERVICE_COACH_REVIEW = "coach_review"
SERVICE_SET_REST_DAY = "set_rest_day"
SERVICE_MOVE_DAY = "move_day"
SERVICE_ADD_DAY_NOTE = "add_day_note"
SERVICE_COACH_ASK = "coach_ask"
SERVICE_COACH_DEBRIEF = "coach_debrief"
SERVICE_GET_WEEKLY_REPORT = "get_weekly_report"
TRAINER_INACTIVE_DAYS = 7

CONF_COACH_AUTO_DEBRIEF = "coach_auto_debrief"
DEFAULT_COACH_AUTO_DEBRIEF = False
COACH_WAIT_DEFAULT = 60
COACH_WAIT_VOICE = 25
COACH_POLL_SECONDS = 2
COACH_JOB_TIMEOUT = 15 * 60

MUSCLES: Final[dict[str, str]] = {
    "chest": "Chest",
    "upper-back": "Upper Back",
    "lower-back": "Lower Back",
    "trapezius": "Traps",
    "deltoids": "Shoulders",
    "biceps": "Biceps",
    "triceps": "Triceps",
    "forearms": "Forearms",
    "quadriceps": "Quadriceps",
    "hamstring": "Hamstrings",
    "adductors": "Adductors",
    "calves": "Calves",
    "gluteal": "Glutes",
    "abs": "Core",
}

_CANON: Final[dict[str, str]] = {"forearm": "forearms"}

MUSCLE_TARGETS: Final[dict[str, tuple[int, int]]] = {
    "chest": (10, 20),
    "upper-back": (10, 20),
    "deltoids": (8, 20),
    "biceps": (8, 18),
    "triceps": (6, 16),
    "quadriceps": (8, 18),
    "hamstring": (6, 16),
    "gluteal": (4, 16),
    "calves": (8, 16),
    "abs": (6, 16),
}

MAP_SLUGS: Final[tuple[str, ...]] = (
    "trapezius", "deltoids", "chest", "upper-back", "serratus",
    "biceps", "triceps", "forearm",
    "abs", "obliques", "lower-back",
    "gluteal", "quadriceps", "hamstring", "adductors", "hip-flexors",
    "calves", "tibialis",
)

SECONDARY_WEIGHT: Final[float] = 0.4

RECOVERY_DAYS = 2

FATIGUE_HALF_LIFE_H: Final[dict[str, float]] = {
    "trapezius": 30, "deltoids": 24, "chest": 30, "upper-back": 30,
    "serratus": 24, "biceps": 24, "triceps": 24, "forearm": 24,
    "abs": 24, "obliques": 24, "lower-back": 48, "gluteal": 48,
    "quadriceps": 48, "hamstring": 48, "adductors": 48, "hip-flexors": 24,
    "calves": 48, "tibialis": 24,
}
FATIGUE_HALF_LIFE_DEFAULT_H: Final[float] = 30

FATIGUE_SETS_PER_UNIT: Final[float] = 8.0
FATIGUE_MAX_SETS_PER_SESSION: Final[int] = 12
FATIGUE_SCAN_DAYS: Final[int] = 30

FATIGUE_READY_MAX: Final[float] = 0.25
FATIGUE_RECOVERING_MAX: Final[float] = 0.5

EPLEY_K = 30

SCAN_INTERVAL = timedelta(minutes=DEFAULT_POLL_INTERVAL)
