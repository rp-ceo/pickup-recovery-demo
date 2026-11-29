import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "review" / "live"))

from inbox import LiveInbox
from pickup import handle
from reader import Reader
from visit import BeforeVisit


class PickupReplies(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reader = Reader()

    def test_parcel_sent(self):
        for report in ("Thursday would be fine, but my sister just took the box to the post office.",
                       "I already sent the package back by post yesterday.",
                       "I could do Wednesday, except my flatmate mailed our return back this morning.",
                       "I'm not sure whether my sister took the box to the locker."):
            with self.subTest(report=report):
                inbox = LiveInbox(self.reader)
                version = inbox.case.offer_number
                turn = inbox.respond(report)
                self.assertFalse(turn["offer"])
                handle(inbox.case, inbox.tools, "", selected_slot="B", offer_number=version)
                retry = inbox.respond("Option B please.")
                self.assertEqual(retry["bookings"], 0)
                self.assertFalse(retry["impact"]["resolved"])
                self.assertFalse(retry["impact"]["notified"])

    def test_waiting_and_windows(self):
        for message, slots, word in (
                ("Do I still need to wait at home today?", "AB", "You can leave"),
                ("Can they come any time except Thursday?", "A", "Wed"),
                ("Do not book Thursday. Can I do Wednesday instead?", "A", "Wed"),
                ("Thursday afternoon would work if there's no fee.", "B", "pay nothing"),
                ("Wednesday works as long as it's free.", "A", "pay nothing")):
            with self.subTest(message=message):
                inbox = LiveInbox(self.reader)
                turn = inbox.respond(message)
                self.assertEqual(list(turn["offer"]), list(slots))
                self.assertIn(word, turn["body"])
                self.assertEqual((turn["bookings"], turn["impact"]["handoffs"]), (0, 0))
                self.assertEqual(inbox.respond("Option " + slots[0])["bookings"], 1)

    def test_price_can_change(self):
        inbox = LiveInbox(self.reader)
        inbox.tools.cases["P101"]["replacement_fee_cents"] = 400
        reply = inbox.respond("Wednesday works as long as it's free.")
        self.assertEqual(reply["bookings"], 0)
        self.assertNotIn("pay nothing", reply["body"])

    def test_wait_requires_confirmed_miss(self):
        inbox = LiveInbox(self.reader)
        inbox.tools.cases["P101"]["status"] = "unknown"
        reply = inbox.respond("Do I still need to wait at home today?")
        self.assertNotIn("You can leave", reply["body"])
        self.assertFalse(reply["offer"])

    def test_entry_note(self):
        for text, note in (("Flat 4B. The buzzer says Bennett.", "18 Market Street, Flat 4B. Buzzer: Bennett"),
                           ("Unit 6C, our intercom reads De Luca.", "18 Market Street, Flat 6C. Buzzer: De Luca")):
            case = BeforeVisit(self.reader)
            case.open()
            prompt = case.respond(text)
            self.assertIn(note, prompt["body"])
            self.assertEqual(case.dispatch.note, "")
            saved = case.respond("Please save it")
            self.assertEqual(saved["calls"][0]["result"], {"booking": "HOME-18", "note": note})
