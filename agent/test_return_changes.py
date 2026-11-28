import unittest
from dataclasses import replace
from datetime import timedelta

from carrier import MockServices
from demo import run_case
from pickup import Case, handle
from pilot import collection_rates
from readiness import Visit, check_visit


class ReturnChanges(unittest.TestCase):
    def test_retired_link(self):
        examples = {
            "withdrawn": ("Never mind, I won't be returning it after all.", "I've decided to keep the item.", "I'll keep it instead.", "Ya no lo voy a devolver."),
            "lost": ("The box was stolen last night.", "The parcel was destroyed in a flood.", "The box was swept down the river.",
                     "We lost the package yesterday.", "El paquete fue robado.", "Mi paquete desapareció anoche.", "I have already thrown the box away."),
        }
        for kind, emails in examples.items():
            for email in emails:
                with self.subTest(email=email):
                    r = run_case("P101", reply=email, slot="B")
                    self.assertEqual(r["state"], "RETURN_WITHDRAWN" if kind == "withdrawn" else "CHECK_POSSESSION")
                    self.assertEqual((r["bookings_created"], r["confirmation_notices_delivered"]), (0, 0))
                    self.assertFalse(r["autonomous_under_24h"])

    def test_possession_check_reissues_offer(self):
        c, services = Case("P101"), MockServices()
        handle(c, services, "", carrier_event=True)
        original = c.offer_number
        handle(c, services, "My box was stolen.")
        handle(c, services, "", selected_slot="A", offer_number=original)
        handle(c, services, "Yes")
        self.assertGreater(c.offer_number, original)
        handle(c, services, "", selected_slot="A", offer_number=original)
        self.assertFalse(services.bookings)
        handle(c, services, "", selected_slot="B", offer_number=c.offer_number)
        self.assertEqual(services.bookings[c.case_id]["slot"], "B")

    def test_disputed_booking_and_clarification(self):
        for message in ("I cannot make it anymore.", "I do not consent to this visit.",
                        "That isn't my booking. I didn't choose Thursday.", "Yo no elegí el jueves.", "That appointment belongs to someone else.",
                        "My shift has changed. I won't be there then."):
            with self.subTest(message=message):
                r = run_case("P101", slot="B", after_booking=message)
                self.assertEqual(r["state"], "HUMAN_REVIEW")
                self.assertTrue(r["booking_reference"] and r["first_resolved_at"] and r["reopened_at"])
                self.assertFalse(r["autonomous_under_24h"])
                self.assertEqual((r["bookings_created"], r["confirmation_notices_delivered"]), (1, 1))
                self.assertIn("12:00", r["turns"][-1]["message"])
        c, tools = Case("P101"), MockServices()
        handle(c, tools, "", carrier_event=True)
        handle(c, tools, "B")
        self.assertEqual(handle(c, tools, "I have another question.")["state"], "BOOKING_QUESTION")
        self.assertEqual(handle(c, tools, "")["state"], "BOOKING_QUESTION")
        tools.now += timedelta(hours=48)
        self.assertEqual(handle(c, tools, "")["state"], "HUMAN_REVIEW")

    def test_clarified_question_closes_at_answer_time(self):
        case, services = Case("P101"), MockServices()
        handle(case, services, "", carrier_event=True)
        handle(case, services, "B")
        first = case.resolved_at
        handle(case, services, "I have another question.")
        services.now += timedelta(minutes=15)
        reply = handle(case, services, "What time are they coming?")
        self.assertEqual(reply["state"], "RESOLVED")
        self.assertEqual(case.resolved_at, services.now)
        self.assertEqual(case.first_resolved_at, first)
        self.assertEqual(len(services.bookings), 1)

    def test_help_does_not_change_custody(self):
        for claim, end in (("Nobody came to collect my return.", "Could you give me a hand?"),
                           ("The driver didn't come.", "Please help."),
                           ("Nadie vino a recoger mi devolución.", "¿Qué hago ahora?"),
                           ("Nadie vino a recoger mi paquete.", "¿Me podéis ayudar?"),
                           ("The pickup didn't happen.", "We would appreciate some assistance.")):
            self.assertEqual(run_case("P101", text=claim+" "+end)["state"], "OFFERED")
        self.assertEqual(run_case("P102", text="The pickup didn't happen.")["state"], "WAITING_CARRIER")
        self.assertEqual(run_case("P101", text="Nobody came. Please help. My parcel was stolen.")["state"], "CHECK_POSSESSION")

    def test_time_questions_and_contacts(self):
        for email, wording in (("Wednesday if the driver comes after 11.", "narrower"),
                               ("Could they come on Saturday instead?", "hasn't offered"),
                               ("What about Friday?", "hasn't offered")):
            with self.subTest(email=email):
                r = run_case("P101", reply=email)
                self.assertIn(wording, r["turns"][-1]["message"])
                self.assertEqual((r["inbound_emails"], r["shoppers_seeking_help"], r["repeat_shopper_help_contacts"],
                                  r["bookings_created"], r["staffed_contacts"]), (2, 1, 1, 0, 0))
        r = run_case("P101", slot="B", after_booking="What time are they coming?")
        self.assertTrue(r["autonomous_under_24h"])
        self.assertNotIn("?", r["turns"][-1]["message"])
        r = run_case("P103", advance_minutes=30)
        self.assertIn("19:00", r["turns"][0]["message"])
        self.assertEqual(r["turns"][-1]["tool_calls"][-1]["tool"], "support.send_review_update")

    def test_dispatch_receipt_and_quote(self):
        v = Visit("change_requested", booking_ref="PU-1", receipt_ref="PU-1", chosen_window="Friday morning",
                  carrier_window="Friday morning", original_released=True)
        self.assertEqual(check_visit(Visit("collected")).action, "handoff")
        self.assertEqual(check_visit(Visit("change_requested", chosen_window="Friday")).action, "handoff")
        for value in ("false", "true", 1, None):
            self.assertEqual(check_visit(replace(v, original_released=value)).action, "handoff")
        mismatch = check_visit(replace(v, carrier_window="Friday evening"))
        self.assertIn("cancelled", mismatch.reply)
        self.assertNotIn("still go ahead", mismatch.reply)
        self.assertEqual(check_visit(replace(v, receipt_ref="other")).action, "handoff")
        v = Visit("scheduled", issue="unavailable", booking_ref="PU-1", receipt_ref="PU-1",
                  offered_window="Monday morning", shopper_fee_cents=0, fee_approved=True)
        self.assertIn("Monday morning", check_visit(v).reply)
        for delta in ({"shopper_fee_cents": False}, {"shopper_fee_cents": 200}, {"receipt_ref": "wrong"},
                      {"fee_approved": False}, {"offered_window": ""}):
            self.assertEqual(check_visit(replace(v, **delta)).action, "check_alternatives")

    def test_first_visit_and_original_window(self):
        def time(day, hour):
            return f"2026-11-{day}T{hour}:00:00+01:00"
        data = {"scheduled": [{"return_id": k, "group": "pilot", "visits_complete": True, "start": time(25, 12), "end": time(25, 16)}
                              for k in ("moved", "second", "missing", "unmatched")],
                "arrivals": [{"return_id": k, "visit_id": v, "at": t} for k, v, t in
                             (("moved", "v1", time(26, 12)), ("second", "v2", time(25, 12)),
                              ("second", "v3", time(25, 14)))],
                "scans": [{"return_id": k, "visit_id": v, "at": t} for k, v, t in
                          (("moved", "v1", time(26, 13)), ("moved", "v1", time(26, 13)),
                           ("second", "v3", time(25, 15)), ("unmatched", "v9", time(25, 13)))]}
        row = collection_rates(data)["pilot"]
        self.assertEqual((row["scheduled"], row["first_visit"], row["original_window"], row["unverified"]), (4, 1, 1, 2))

        data["scheduled"][0]["visits_complete"] = False
        revised = collection_rates(data)["pilot"]
        self.assertEqual((revised["first_visit"], revised["original_window"], revised["first_visit_unknown"]), (0, 1, 3))
