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
