"""0.13: weekly report, cohort and goal texts, session logbook, goal weight."""

from __future__ import annotations

import unittest
from datetime import date, timedelta

import stub_ha

coord = stub_ha.setup()
OpenGymState = coord.OpenGymState
logic = coord.logic

TODAY = date(2026, 12, 10)  # Thursday
MONDAY = TODAY - timedelta(days=TODAY.weekday())


def doc():
    return OpenGymState({
        "routines": [{"id": "p", "name": "Push", "ex": [{"id": "0025", "sets": 3}]}],
        "week": {"1": "p", "3": "p", "5": "p"},  # Mon, Wed, Fri
        "bodyweight": [{"d": (MONDAY - timedelta(days=2)).isoformat(), "w": 81.0},
                       {"d": (MONDAY + timedelta(days=2)).isoformat(), "w": 80.6}],
        "workouts": [
            {"d": (MONDAY - timedelta(days=5)).isoformat(), "vol": 9000, "entries": []},
            {"d": MONDAY.isoformat(), "name": "Push", "vol": 6000, "prs": ["0025"],
             "entries": [{"id": "0025", "sets": [{"w": 80, "r": 8, "done": True}] * 3}]},
            {"d": (MONDAY + timedelta(days=1)).isoformat(), "name": "Extra", "vol": 5000, "entries": []},
        ],
    })


class WeeklyReport(unittest.TestCase):
    def test_this_week(self):
        r = doc().weekly_report(TODAY)
        self.assertEqual((r["workouts"], r["planned"], r["working_sets"]), (2, 3, 3))
        self.assertEqual(r["missed_days"], [(MONDAY + timedelta(days=2)).isoformat()])  # Wednesday, no workout
        self.assertEqual(r["volume_change_pct"], 22)
        self.assertEqual(r["weight_change"], -0.4)
        self.assertEqual(r["best_workout"]["name"], "Push")
        self.assertEqual(logic.weekly_report_text(r, "de"),
                         "Diese Woche: 2 Trainings (Plan: 3), 11 t Volumen (+22 %), 1 Rekord: Barbell Bench Press. "
                         "Wochenserie: 2. Gewicht 80,6 kg (−0,4). 1 geplantes Training ausgelassen.")

    def test_older_week_and_empty(self):
        r = doc().weekly_report(TODAY, -3)
        self.assertEqual(logic.weekly_report_text(r, "en"), f"Week of {r['week_start']}: no workout yet. 3 were planned.")

    def test_planned_sessions(self):
        self.assertEqual(doc().planned_sessions(TODAY), 3)
        self.assertEqual(OpenGymState({}).planned_sessions(TODAY), 0)


class Texts(unittest.TestCase):
    def test_cohort(self):
        self.assertIsNone(logic.cohort_reason({"ok": True}))
        self.assertEqual(logic.cohort_reason({"ok": False, "enabled": False}), "off")
        self.assertEqual(logic.cohort_reason({"ok": False, "enabled": True, "sharing": True}), "too_few")
        self.assertTrue(logic.cohort_text({"ok": False, "enabled": True, "sharing": True}, "de").startswith("Für einen Vergleich"))
        self.assertEqual(logic.cohort_text({"ok": True, "people": 5}, "en"), "Compared with 5 people.")
        self.assertEqual(logic.cohort_text(None, "en"), "The Coach is not set up on your openGym instance.")

    def test_goal(self):
        self.assertEqual(logic.goal_text(1, 3, "de"), "1 von 3 Trainings geschafft, noch 2 diese Woche.")
        self.assertEqual(logic.goal_text(4, 3, "en"), "Weekly goal reached: 4 of 3 workouts.")
        self.assertTrue(logic.goal_text(0, 0, "de").startswith("Du hast kein Wochenziel"))

    def test_session_logbook(self):
        self.assertEqual(logic.session_logbook_message(True, {"name": "Push"}, "de"), "hat ein Training gestartet (Push)")
        self.assertEqual(logic.session_logbook_message(False, {"name": "Push", "duration_min": 54}, "en"),
                         "finished the workout (Push) after 54 min")

    def test_goal_weight(self):
        self.assertEqual(logic.set_goal_weight({}, 77.46)["targetW"], 77.5)
        self.assertIsNone(logic.set_goal_weight({"targetW": 78}, None)["targetW"])

    def test_ms_to_dt(self):
        self.assertEqual(logic.ms_to_dt(1_700_000_000_000).year, 2023)
        for bad in (None, "x", 0, -5, True, 1e30):
            self.assertIsNone(logic.ms_to_dt(bad))


if __name__ == "__main__":
    unittest.main()


class StatisticsDigest(unittest.TestCase):
    """0.13.2: a unit or language change re-imports the statistics."""

    def test_digest_follows_unit_and_language(self):
        base = {"bodyweight": [{"d": "2026-12-01", "w": 80}], "workouts": []}
        kg, lb = OpenGymState(dict(base)), OpenGymState({**base, "unit": "lb"})
        self.assertNotEqual(kg.history_digest(), lb.history_digest())
        de = OpenGymState(dict(base))
        de.lang = "de"
        self.assertNotEqual(kg.history_digest(), de.history_digest())
        self.assertEqual(kg.history_digest(), OpenGymState(dict(base)).history_digest())


class CodeReviewFixes(unittest.TestCase):
    """0.13.2: findings of the full code review."""

    def test_numeric_routine_ids(self):
        s = OpenGymState({"routines": [{"id": 1712345678, "name": "Push", "ex": []}], "week": {"2": 1712345678}})
        tuesday = TODAY - timedelta(days=TODAY.weekday() - 1)
        self.assertEqual((s.routine_for(tuesday) or {}).get("name"), "Push")

    def test_detail_best_1rm_counts_primaries_only(self):
        s = OpenGymState({"workouts": [{"d": TODAY.isoformat(), "entries": [
            {"id": "0025", "sets": [{"w": 100, "r": 5, "done": True}]}]}]})  # bench: chest primary, triceps secondary
        self.assertIsNone(s.muscle_detail("triceps", TODAY)["best_1rm"])
        self.assertIsNotNone(s.muscle_detail("chest", TODAY)["best_1rm"])

    def test_fatigue_uses_the_real_time(self):
        from datetime import datetime
        doc = {"workouts": [{"d": TODAY.isoformat(), "entries": [{"id": "0025", "sets": [{"w": 80, "r": 8, "done": True}] * 6}]}]}
        end_of_day = OpenGymState(doc).fatigue(TODAY)["chest"]
        s = OpenGymState(doc)
        s.clock = lambda: datetime.combine(TODAY, datetime.min.time()).replace(hour=13)
        self.assertGreater(s.fatigue(TODAY)["chest"], end_of_day)  # one hour old, not twelve

    def test_goal_weight_in_settings_too(self):
        doc = logic.set_goal_weight({"settings": {"targetW": 80}}, None)
        self.assertIsNone(doc["targetW"])
        self.assertIsNone(doc["settings"]["targetW"])
        self.assertIsNone(OpenGymState(doc).goal_weight())

    def test_unknown_coach_job_state(self):
        self.assertEqual(logic.coach_summary({"job": {"state": "claimed"}})["state"], "running")
        self.assertEqual(logic.coach_summary({"job": {"state": "queued"}})["state"], "queued")

    def test_goal_status_both_directions(self):
        self.assertEqual(logic.goal_status(68, 75), "gain")
        self.assertEqual(logic.goal_status(82, 75), "lose")
        self.assertEqual(logic.goal_status(75.03, 75), "reached")
        self.assertIsNone(logic.goal_status(None, 75))
