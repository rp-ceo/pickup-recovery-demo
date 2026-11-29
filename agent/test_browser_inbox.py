import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "review" / "live"))
from inbox import LiveInbox
from reader import Reader


class BrowserInboxTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reader = Reader()

    def test_quoted_window_and_end_time_question(self):
        for request in ("Please put me down for the Thursday afternoon collection.",
                        "Thurdsay afternoon would suit me."):
            with self.subTest(request=request):
                box = LiveInbox(self.reader)
                answer = box.respond("Which pickup window ends first?")
                self.assertIn("Wed 25", answer["body"])
                self.assertEqual(answer["bookings"], 0)
                booked = box.respond(request)
                self.assertIn("Thu 26", booked["body"])
                self.assertEqual(booked["bookings"], 1)

    def test_relative_choice_follows_the_displayed_alternative(self):
        box = LiveInbox(self.reader)
        offer = box.respond("I can't do Wednesday morning. What else do you have?")
        self.assertEqual(list(offer["offer"]), ["B"])
        self.assertNotIn("Wed 25", offer["message"])
        self.assertEqual(offer["bookings"], 0)
        booked = box.respond("The first one please.")
        self.assertIn("Thu 26", booked["body"])
        self.assertEqual(booked["bookings"], 1)

    def test_qualified_request_keeps_booking_closed(self):
        for request in ("Please book the Thursday afternoon pickup only if the fee is waived.",
                        "Thursday would suit me, but that's the flat I moved out of.",
                        "Would Thursday afternoon suit me?"):
            with self.subTest(request=request):
                self.assertEqual(LiveInbox(self.reader).respond(request)["bookings"], 0)

    def test_unseen_address_stops_the_offer(self):
        inbox = LiveInbox(self.reader)
        turn = inbox.respond("The entry phone on your sheet belongs to my former flat.")
        self.assertEqual((turn["reading"], turn["state"], turn["bookings"]), ("address_change", "HUMAN_REVIEW", 0))
        self.assertIn("support.handoff", [c["tool"] for c in turn["calls"]])
        self.assertFalse(turn["offer"])
        self.assertEqual(inbox.respond("Thursday works")["bookings"], 0)

    def test_question_then_consent(self):
        inbox = LiveInbox(self.reader)
        self.assertEqual(inbox.respond("Could you do Wednesday?")["bookings"], 0)
        result = inbox.respond("Put me down for Wednesday")
        self.assertEqual((result["state"], result["bookings"]), ("RESOLVED", 1))
        self.assertIn("carrier.book_once", [c["tool"] for c in result["calls"]])
        self.assertEqual(inbox.respond("Thanks!")["bookings"], 1)

    def test_evidence_changes_the_decision(self):
        message = "I waited on my porch all day with the parcel still beside me."
        for setup, state in [("first", "OFFERED"), ("dispute", "HUMAN_REVIEW")]:
            with self.subTest(setup=setup):
                turn = LiveInbox(self.reader, setup).respond(message)
                self.assertEqual(turn["state"], state)
                self.assertEqual(turn["bookings"], 0)

    def test_unclear_reply_and_conflicting_choice(self):
        for email in ["zqxfgm", "Yes", "Put me down for Thursday only if you arrive after 8 pm",
                      "Wednesday works but the parcel was already collected."]:
            with self.subTest(email=email):
                turn = LiveInbox(self.reader).respond(email)
                self.assertEqual(turn["bookings"], 0)
                self.assertNotIn("carrier.book_once", [c["tool"] for c in turn["calls"]])

    def test_model_cannot_book_a_slot(self):
        class WrongReading:
            def read(self, email):
                return "slot_choice"

        turn = LiveInbox(WrongReading()).respond("I have a question about something else.")
        self.assertEqual(turn["bookings"], 0)

    def test_choices_and_limits(self):
        cases = [
            ("Wednsday mornign please", "RESOLVED", "Wed"),
            ("Not Thursday. Wednesday works for me.", "RESOLVED", "Wed"),
            ("Don't book Thursday. Option B please.", "OFFERED", "Which window"),
            ("Could you come Thursday at 5 pm?", "OFFERED", "can't promise"),
            ("Do those windows cost extra?", "OFFERED", "no charge"),
            ("Can I do Thursday? That entry phone belongs to my former flat.", "HUMAN_REVIEW", "address"),
            ("Did the courier miss two pickups, or was it only one?", "OFFERED", "one missed pickup"),
            ("Is Thursday already confirmed?", "OFFERED", "No replacement"),
            ("Thursday works. P.S. The box was collected.", "HUMAN_REVIEW", "scan"),
            ("I haven't moved. My address is still correct. Thursday please.", "RESOLVED", "Thu"),
            ("My address is still correct, but I need to use my office instead. Thursday?", "HUMAN_REVIEW", "address"),
        ]
        for message, state, answer in cases:
            with self.subTest(message=message):
                turn = LiveInbox(self.reader).respond(message)
                self.assertEqual(turn["state"], state)
                self.assertIn(answer, turn["message"])
                self.assertEqual(turn["bookings"], int(state == "RESOLVED"))

    def test_price_and_record_must_still_be_checked(self):
        for edit in [{"replacement_fee_cents": 600}, {"status": "customer_unavailable"}]:
            inbox = LiveInbox(self.reader)
            inbox.tools.cases["P101"].update(edit)
            turn = inbox.respond("Are these slots free?")
            self.assertEqual(turn["state"], "HUMAN_REVIEW")
            self.assertNotIn("no charge", turn["message"])

    def test_reading_against_carrier_evidence(self):
        inbox = LiveInbox(self.reader, "dispute")
        turn = inbox.respond("The courier says I was out, but I worked from home and heard no knock.")
        self.assertEqual(turn["reason"], "Shopper marked unavailable")
        self.assertEqual(turn["reading"], "visit_dispute")
        self.assertTrue(turn["used_model"])
        inbox = LiveInbox(self.reader)
        turn = inbox.respond("Tracking says it was collected. I still have the box.")
        self.assertEqual(turn["reason"], "Verify collection")
        self.assertFalse(turn["bookings"])

    def test_disputed_absence_when_the_model_abstains(self):
        class Uncertain:
            def read(self, email):
                return "unknown"

        turn = LiveInbox(Uncertain(), "dispute").respond(
            "The driver reported I was away. I stayed inside until the end of the visit window.")
        self.assertEqual((turn["reason"], turn["bookings"]), ("Shopper marked unavailable", 0))
        self.assertFalse(turn["used_model"])

    def test_scan_question_after_booking(self):
        inbox = LiveInbox(self.reader)
        booked = inbox.respond("Thursday please")
        turn = inbox.respond("Was the parcel collected or is it just booked?")
        self.assertIn("collection scan", turn["message"])
        self.assertEqual((turn["previous_booking"], turn["bookings"]), (booked["reference"], 1))
        self.assertNotIn("carrier.book_once", [call["tool"] for call in turn["calls"]])

    def test_model_comparison_starts_from_the_same_return(self):
        inbox = LiveInbox(self.reader, "first")
        offer = inbox.respond("I waited on my porch all day with the parcel still beside me.")
        self.assertEqual(offer["state"], "OFFERED")
        self.assertEqual(offer["comparison"]["state"], "NEEDS_CLARIFICATION")
        self.assertFalse(offer["impact"]["resolved"])
        changed = inbox.respond("That entry phone belongs to the flat where I used to live.")
        self.assertEqual(changed["state"], "HUMAN_REVIEW")
        self.assertEqual(changed["comparison"]["state"], "OFFERED")
        self.assertEqual(changed["impact"]["handoffs"], 1)
        self.assertFalse(changed["offer"])
        self.assertNotIn("carrier.available_slots", [c["tool"] for c in changed["calls"]])
        self.assertEqual(inbox.respond("Thursday please")["impact"]["bookings"], 0)

    def test_case_outcome_after_a_follow_up(self):
        inbox = LiveInbox(self.reader)
        booked = inbox.respond("Thursday please")
        self.assertIsNone(booked["comparison"])
        self.assertEqual(booked["impact"], {"bookings": 1, "handoffs": 0, "notified": True,
                                             "resolved": True, "scan": False})
        self.assertEqual(inbox.respond("Thanks!")["impact"], booked["impact"])
        changed = inbox.respond("Actually can you move it to Wednesday?")
        self.assertEqual(changed["impact"], {"bookings": 1, "handoffs": 1, "notified": True,
                                              "resolved": False, "scan": False})

    def test_address_on_a_label(self):
        for text in ["The bell on the label is at the flat I used to rent.",
                     "The apartment number belongs to my former home.",
                     "If they're going to my previous apartment, they won't find me."]:
            with self.subTest(text=text):
                inbox = LiveInbox(self.reader)
                turn = inbox.respond(text)
                self.assertEqual((turn["used_model"], turn["state"]), (True, "HUMAN_REVIEW"))
                self.assertFalse(turn["offer"])
                self.assertEqual(inbox.respond("Thursday works")["impact"]["bookings"], 0)
