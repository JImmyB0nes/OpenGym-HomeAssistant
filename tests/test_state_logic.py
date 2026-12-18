from __future__ import annotations

import unittest
from datetime import date, timedelta

import stub_ha

coord = stub_ha.setup()
OpenGymState = coord.OpenGymState

SUNDAY = date(2026, 11, 22)
MONDAY = SUNDAY - timedelta(days=SUNDAY.weekday())

def sample_state() -> OpenGymState:
    return OpenGymState({
        "unit": "kg",
        "workouts": [
            {"d": (MONDAY + timedelta(days=1)).isoformat(), "vol": 100,
             "entries": [{"id": "1010", "sets": [
                 {"w": 100, "r": 5, "done": True}, {"w": 100, "r": 5, "done": True}]}]},
            {"d": (MONDAY + timedelta(days=3)).isoformat(), "vol": 50,
             "entries": [{"id": "1012", "sets": [
                 {"w": 40, "r": 8, "done": True},
                 {"w": 40, "r": 8, "done": True, "warmup": True}]}]},
        ],
        "routines": [{"id": "r1", "name": "Push", "emoji": "💪",
                      "ex": [{"id": "1012", "sets": 3}]}],
        "week": {1: "r1"},
    })


class WeekSets(unittest.TestCase):
    def test_current_week(self):
        ws = sample_state().week_sets(SUNDAY)
        self.assertEqual(ws["gluteal"], 2.0)
        self.assertEqual(ws["quadriceps"], 0.8)
        self.assertEqual(ws["deltoids"], 1.0)
        self.assertEqual(ws["triceps"], 0.4)

    def test_previous_week_is_empty(self):
        self.assertEqual(sample_state().week_sets(SUNDAY, -1), {})

    def test_side_sets_count_once(self):
        state = OpenGymState({"workouts": [{"d": MONDAY.isoformat(), "entries": [
            {"id": "1012", "sets": [{"sides": {"L": {"done": True}, "R": {"done": False}}}]}]}]})
        self.assertEqual(state.week_sets(SUNDAY)["deltoids"], 1.0)


class Fatigue(unittest.TestCase):
    def test_decays_with_half_life(self):
        state = sample_state()
        fat = state.fatigue(SUNDAY)
        expected = 0.25 * 0.5 ** 2.5
        self.assertAlmostEqual(fat["gluteal"], expected, delta=0.01)

    def test_never_trained_absent(self):
        self.assertNotIn("tibialis", sample_state().fatigue(SUNDAY))

    def test_state_buckets(self):
        s = sample_state()
        self.assertEqual(s.fatigue_state(0.1), "ready")
        self.assertEqual(s.fatigue_state(0.3), "recovering")
        self.assertEqual(s.fatigue_state(0.9), "fatigued")

    def test_session_cap(self):
        state = OpenGymState({"workouts": [{"d": SUNDAY.isoformat(), "entries": [
            {"id": "1012", "sets": [{"w": 40, "r": 8, "done": True}] * 20}]}]})
        self.assertLessEqual(state.fatigue(SUNDAY)["deltoids"], 12 / 8)


class Plan(unittest.TestCase):
    def test_next_session_and_planned_muscles(self):
        state = sample_state()
        nxt = state.next_session(SUNDAY)
        self.assertIsNotNone(nxt)
        self.assertEqual(nxt[1], SUNDAY + timedelta(days=1))
        planned = state.planned_muscles(SUNDAY)
        self.assertEqual(planned["deltoids"], 3.0)
        self.assertEqual(planned["triceps"], 1.2)

    def test_rest_week(self):
        state = OpenGymState({"workouts": [], "routines": {}, "week": {}})
        self.assertIsNone(state.next_session(SUNDAY))
        self.assertEqual(state.planned_muscles(SUNDAY), {})

    def test_planned_week_shape(self):
        pw = sample_state().planned_week(SUNDAY)
        self.assertEqual(len(pw), 7)
        self.assertEqual(pw[0]["name"], "Push")
        self.assertEqual(pw[0]["date"], MONDAY.isoformat())
        self.assertIsNone(pw[6]["name"])


class History(unittest.TestCase):
    def test_twelve_weeks(self):
        hist = sample_state().week_history(SUNDAY)
        self.assertEqual(len(hist), 12)
        self.assertEqual(hist[-1]["workouts"], 2)
        self.assertEqual(hist[-1]["sets"], 9.4)
        self.assertEqual(hist[-1]["muscles"]["gluteal"], 2.0)
        self.assertEqual(hist[0]["week_start"], "2026-08-31")

    def test_trends(self):
        trends = sample_state().muscle_trends(SUNDAY)
        self.assertEqual(len(trends["gluteal"]), 12)
        self.assertEqual(trends["gluteal"][-1], 116.7)
        self.assertIsNone(trends["gluteal"][0])

    def test_day_view(self):
        dv = sample_state().day_view(SUNDAY, days=3)
        self.assertEqual(len(dv), 3)
        self.assertIsNone(dv[0]["done"])
        self.assertEqual(dv[0]["planned"], "Push")
        self.assertEqual(dv[1]["done"]["name"], "Workout")


class Detail(unittest.TestCase):
    def test_detail_fields(self):
        d = sample_state().muscle_detail("gluteal", SUNDAY)
        self.assertEqual(d["week_sets"], 2.0)
        self.assertEqual(d["target"], [4, 16])
        self.assertEqual(d["best_1rm"], 116.7)
        self.assertEqual(d["fatigue_state"], "ready")
        self.assertTrue(d["last_trained"])
        self.assertTrue(all(not k.isdigit() or len(k) > 3 for k in d["exercises"]))

    def test_muscle_days(self):
        days = sample_state().muscle_days(SUNDAY)
        self.assertEqual(days["gluteal"], 5)
        self.assertEqual(days["calves"], 5)
        self.assertEqual(days["biceps"], 999)

    def test_streak_and_counts(self):
        s = sample_state()
        self.assertEqual(s.week_count(SUNDAY), 2)
        self.assertEqual(s.week_volume(SUNDAY), 150)
        self.assertEqual(s.streak(SUNDAY), 0)


class WeekStartSetting(unittest.TestCase):
    WEDNESDAY = date(2026, 11, 18)

    @staticmethod
    def state_with(week_start):
        raw = {"unit": "kg", "workouts": [
            {"d": "2026-11-15", "vol": 10,
             "entries": [{"id": "1010", "sets": [{"w": 50, "r": 5, "done": True}]}]},
        ]}
        if week_start is not None:
            raw["weekStart"] = week_start
        return OpenGymState(raw)

    def test_monday_by_default(self):
        s = self.state_with(None)
        self.assertEqual(s.week_start(self.WEDNESDAY), date(2026, 11, 16))
        self.assertEqual(s.week_volume(self.WEDNESDAY), 0)

    def test_sunday_honored_everywhere(self):
        s = self.state_with(0)
        self.assertEqual(s.week_start(self.WEDNESDAY), date(2026, 11, 15))
        self.assertEqual(s.week_volume(self.WEDNESDAY), 10)
        self.assertEqual(s.week_count(self.WEDNESDAY), 1)
        self.assertEqual(s.week_sets(self.WEDNESDAY)["gluteal"], 1.0)
        self.assertTrue(s.week_streak(self.WEDNESDAY)["this_week_done"])

    def test_settings_source(self):
        raw = self.state_with(None).raw | {"settings": {"weekStart": 0}}
        s = OpenGymState(raw)
        self.assertEqual(s.week_start(self.WEDNESDAY), date(2026, 11, 15))


class HistoryDigest(unittest.TestCase):
    def test_stable_and_moves(self):
        s = sample_state()
        self.assertEqual(s.history_digest(), s.history_digest())
        before = s.history_digest()
        s.workouts.append(
            {"d": SUNDAY.isoformat(), "vol": 1,
             "entries": [{"id": "1012", "sets": [{"w": 40, "r": 8, "done": True}]}]}
        )
        self.assertNotEqual(s.history_digest(), before)

    def test_settings_only_change_is_invisible(self):
        s = sample_state()
        before = s.history_digest()
        s.raw["restSec"] = 999
        self.assertEqual(s.history_digest(), before)


if __name__ == "__main__":
    unittest.main()


class DetailWeeklyExercises(unittest.TestCase):
    def test_exercises_only_count_the_current_week(self):
        state = OpenGymState({
            "workouts": [
                {"d": (MONDAY - timedelta(days=30)).isoformat(), "entries": [
                    {"id": "0025", "sets": [{"w": 50, "r": 10, "done": True}] * 4}]},
                {"d": (MONDAY + timedelta(days=1)).isoformat(), "entries": [
                    {"id": "0025", "sets": [{"w": 50, "r": 10, "done": True}] * 3}]},
                {"d": (MONDAY + timedelta(days=9)).isoformat(), "entries": [
                    {"id": "0025", "sets": [{"w": 50, "r": 10, "done": True}] * 5}]},
            ],
        })
        detail = state.muscle_detail("chest", SUNDAY)
        self.assertEqual(detail["week_sets"], 3.0)
        self.assertEqual(detail["exercises"], {"Barbell Bench Press": 3.0})
        previous = state.muscle_detail("chest", SUNDAY - timedelta(days=7))
        self.assertEqual(previous["exercises"], {})


class MalformedState(unittest.TestCase):
    CASES = {
        "workouts dict": {"workouts": {"a": 1}},
        "workout not dict": {"workouts": ["x"]},
        "week bad key": {"week": {"mon": "r1"}},
        "routines dict": {"routines": {"r": 1}},
        "bodyweight str entries": {"bodyweight": ["x"]},
        "entries not list": {"workouts": [{"d": "2026-12-01", "entries": {"a": 1}}]},
        "sets not list": {"workouts": [{"d": "2026-12-01", "entries": [{"id": "0025", "sets": 3}]}]},
        "dayPlan list": {"dayPlan": ["x"]},
        "mixed": {
            "workouts": [{"d": 5, "vol": "x", "prs": 3, "entries": ["a", {"id": "0025", "sets": [1, {"done": True, "sides": []}]}]}],
            "settings": [], "customEx": {}, "exWeights": [], "muscleTargets": 1, "unit": 5,
            "routines": [{"id": "a", "ex": 5}], "week": {"1": "a"}, "bodyweight": [{"d": 7, "w": 80}],
        },
        "state list": [],
    }

    def test_malformed_documents_do_not_raise(self):
        for name, doc in self.CASES.items():
            with self.subTest(name):
                state = OpenGymState(doc)
                state.week_count(SUNDAY)
                state.week_volume(SUNDAY)
                state.routine_for(SUNDAY)
                state.week_sets(SUNDAY)
                state.last_weighin()
                state.muscle_detail("chest", SUNDAY)
                state.day_view(SUNDAY)
                state.fatigue(SUNDAY)
                state.best_1rm()
                state.pr_map()
                state.weekly_report(SUNDAY)
                state.progress(SUNDAY)
                state.recommendation(SUNDAY)
                state.next_workout(SUNDAY)
                state.muscle_days(SUNDAY)
                state.week_history(SUNDAY)
                state.planned_week(SUNDAY)
                state.history_digest()
                state.custom_ex_count()
                state.muscle_targets()
                state.last_workout_hr()
                state.weight_trend()
                state.pr_timeline()
                state.daily_volume()
                state.daily_weights()
                state.week_streak(SUNDAY)
                state.planned_muscles(SUNDAY)
                state.muscle_trends(SUNDAY)
                state.muscle_last_days(SUNDAY)

    def test_valid_entries_survive_next_to_broken_ones(self):
        state = OpenGymState({
            "workouts": [
                "broken",
                {"d": MONDAY.isoformat(), "vol": 100, "entries": [
                    "broken", {"id": "1010", "sets": [{"w": 100, "r": 5, "done": True}] * 2, }]},
            ],
            "bodyweight": ["broken", {"d": MONDAY.isoformat(), "w": 80}],
        })
        self.assertEqual(state.week_count(SUNDAY), 1)
        self.assertEqual(state.week_sets(SUNDAY)["gluteal"], 2.0)
        self.assertEqual(state.last_weighin()["w"], 80)

    def test_original_document_is_not_modified(self):
        doc = {"workouts": [{"d": "2026-12-01", "entries": {"a": 1}}], "week": {"mon": "r"}}
        OpenGymState(doc)
        self.assertEqual(doc, {"workouts": [{"d": "2026-12-01", "entries": {"a": 1}}], "week": {"mon": "r"}})
