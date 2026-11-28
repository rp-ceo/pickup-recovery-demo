import unittest
from dataclasses import replace

from readiness import Visit, check_visit, example


class FirstVisitTests(unittest.TestCase):
    def test_missing_required_detail(self):
        visit = Visit("scheduled", "the stairwell")
        decision = check_visit(visit)
        self.assertEqual(decision.action, "ask")
        self.assertIn("the stairwell", decision.note)
        self.assertEqual(check_visit(replace(visit, request_sent=True)).action, "await_detail")

    def test_optional_or_complete_address(self):
        for visit in (Visit("scheduled"), Visit("scheduled", "the stairwell", True)):
            with self.subTest(visit=visit):
                self.assertEqual(check_visit(visit).action, "wait")

    def test_carrier_evidence_takes_priority(self):
        for stage, action in [("dispatched", "carrier_ops"), ("route_exception", "carrier_ops"),
                              ("confirmed_miss", "recover"), ("collected", "close"), ("new_status", "check_status")]:
            with self.subTest(stage=stage):
                self.assertEqual(check_visit(Visit(stage, "the stairwell")).action, action)
        self.assertEqual(check_visit(Visit("dispatched")).action, "wait")

    def test_open_request(self):
        followup = example("entrance")["followup"]
        self.assertEqual(followup["updated"]["action"], "wait")
        self.assertEqual(followup["disputed"]["action"], "verify_address")
        self.assertEqual(followup["left"]["action"], "carrier_ops")
        self.assertEqual(followup["pending"]["action"], "await_detail")


class PreventionTests(unittest.TestCase):
    def test_confirmation_needs_the_agreed_time_and_release(self):
        visit = Visit("change_requested", chosen_window="Friday morning", carrier_window="Friday morning",
                      original_released=True)
        self.assertEqual(check_visit(visit).action, "confirm_change")
        for change in ({"original_released": False}, {"chosen_window": ""}, {"carrier_window": "Saturday"}):
            self.assertEqual(check_visit(replace(visit, **change)).action, "verify_change")
        self.assertEqual(check_visit(replace(visit, original_released=False, update_due=True)).action, "handoff")

    def test_delay_and_silence_keep_the_original_visit(self):
        for stage in ("route_exception", "booking_unknown"):
            self.assertNotEqual(check_visit(Visit(stage)).action, "recover")
            self.assertEqual(check_visit(Visit(stage, update_due=True)).action, "handoff")
        self.assertEqual(check_visit(Visit("collected", issue="unavailable")).action, "close")

    def test_all_conversation_choices_reach_a_valid_outcome(self):
        from visit_stories import first_visits
        for name, story in first_visits().items():
            with self.subTest(name=name):
                visited = set()
                def walk(key, path):
                    self.assertNotIn(key, path)
                    node = story["nodes"][key]
                    visited.add(key)
                    self.assertTrue(node["message"] and node["decision"]["title"])
                    for target in node["choices"].values():
                        walk(target, path | {key})
                walk("start", set())
                self.assertEqual(visited, set(story["nodes"]))

    def test_model_can_only_suggest_checks(self):
        from local_model import first_visit_check
        prompt = "Nobody will be home."
        self.assertEqual(first_visit_check(prompt, "local", lambda p: '{"topic":"shopper_schedule"}')["topic"], "shopper_schedule")
        self.assertEqual(first_visit_check(prompt, "local", lambda p: '{"topic":"unclear"}')["topic"], "unclear")
        for raw in ('{"topic":"book"}', '{"topic":"access","book":true}', 'null', 'bad json'):
            self.assertEqual(first_visit_check(prompt, "local", lambda p: raw)["model_status"], "unavailable_or_invalid")
        def offline(payload):
            raise OSError("offline")
        self.assertEqual(first_visit_check(prompt, "local", offline)["model_status"], "unavailable_or_invalid")
