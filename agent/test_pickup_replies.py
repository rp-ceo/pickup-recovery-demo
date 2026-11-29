import sys
import unittest
from datetime import datetime, timedelta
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

    def test_leaving_home(self):
        for email, answer in [
                ("I need to pop out for groceries. Is it OK to leave now?", "You can leave home"),
                ("Are they actually coming today?", "No replacement is booked"),
                ("I’m stuck indoors running late for work. Any ETA on the driver?", "No replacement is booked"),
                ("¿Aún tengo que quedarme en casa?", "Puedes salir")]:
            with self.subTest(email=email):
                inbox = LiveInbox(self.reader, "first")
                turn = inbox.respond(email)
                self.assertIn(answer, turn["body"])
                self.assertEqual((set(turn["offer"]), turn["bookings"], turn["impact"]["handoffs"]), ({"A", "B"}, 0, 0))
                self.assertIn("carrier.lookup", [c["tool"] for c in turn["calls"]])
                self.assertEqual(inbox.respond("Option B")["bookings"], 1)

    def test_waiting_for_dispatch(self):
        inbox = LiveInbox(self.reader, "silent")
        turn = inbox.respond("Is it all right if I head out?")
        self.assertIn("19:00 CET", turn["body"])
        inbox.tools.now += timedelta(minutes=12)
        again = inbox.respond("Has anyone heard back yet? Should I keep waiting?")
        self.assertIn("19:00 CET", again["body"])
        self.assertEqual(again["state"], "WAITING_CARRIER")
        self.assertFalse(again["offer"])
        self.assertNotIn("You can leave", again["body"])
        self.assertEqual(sum(c["tool"] == "carrier.ask_for_update" for c in inbox.tools.calls), 1)

    def test_waiting_after_booking(self):
        inbox = LiveInbox(self.reader)
        booked = inbox.respond("Thursday is fine for me.")
        answer = inbox.respond("Am I free to go now?")
        self.assertIn(booked["reference"], answer["body"])
        self.assertIn("during the booked window", answer["body"])
        self.assertEqual((answer["state"], answer["bookings"], answer["impact"]["handoffs"]), ("RESOLVED", 1, 0))
        inbox.tools.now = inbox.tools.local_time(datetime.fromisoformat(inbox.case.accepted_start))
        during = inbox.respond("Do I still have to stay at home?")
        self.assertIn("precise arrival time", during["body"])
        inbox.tools.now += timedelta(hours=4)
        after = inbox.respond("Is anybody still coming?")
        self.assertIn("16:30 CET", after["body"])
        self.assertEqual((after["state"], after["bookings"]), ("HUMAN_REVIEW", 1))

    def test_handover_instructions(self):
        inbox = LiveInbox(self.reader)
        question = inbox.respond("Can I leave my parcel with reception while I'm out?")
        self.assertIn("keep it with you", question["body"])
        report = inbox.respond("My sister left the parcel with our concierge yesterday. Can I head out now?")
        self.assertFalse(report["offer"])
        self.assertFalse(inbox.respond("Thursday works for me")["bookings"])
        spanish = LiveInbox(self.reader)
        report = spanish.respond("Al final ya se lo di al conductor. ¿Puedo irme?")
        self.assertFalse(report["offer"])
        self.assertFalse(spanish.respond("El jueves me va bien")["bookings"])

    def test_driver_still_on_the_way(self):
        inbox = LiveInbox(self.reader)
        self.assertIn("No replacement is booked", inbox.respond("Do you know if the driver is still coming?")["body"])
        conflict = inbox.respond("Can I step out? The driver just called to say he is on his way.")
        self.assertEqual(conflict["state"], "HUMAN_REVIEW")
        self.assertNotIn("You can leave", conflict["body"])
        self.assertFalse(conflict["offer"])
        for update in ("I just heard from the courier. She's still coming today. Can I go out?",
                       "El conductor acaba de escribirme que está a cinco minutos. ¿Puedo salir?",
                       "El repartidor me acaba de llamar. Dice que está de camino. ¿Puedo salir?"):
            with self.subTest(update=update):
                turn = LiveInbox(self.reader).respond(update)
                self.assertEqual(turn["state"], "HUMAN_REVIEW")
                self.assertFalse(turn["offer"])
        question = LiveInbox(self.reader).respond("¿Sabes si el conductor está de camino? ¿Puedo irme ya?")
        self.assertIn("Puedes salir", question["body"])

    def test_future_window(self):
        inbox = LiveInbox(self.reader)
        for question in ("Can I step out during Thursday's window?", "¿Puedo salir durante la franja del jueves?"):
            with self.subTest(question=question):
                turn = inbox.respond(question)
                self.assertEqual(turn["answer"], "replacement_window")
                self.assertEqual((len(turn["offer"]), turn["bookings"]), (2, 0))
                self.assertNotIn("You can leave home", turn["body"])
                self.assertNotIn("Puedes salir", turn["body"])

    def test_waiting_before_the_visit(self):
        case = BeforeVisit(self.reader)
        case.open()
        case.respond("Flat 4B")
        turn = case.respond("Should I still wait at home?")
        self.assertIn("still scheduled", turn["body"])
        self.assertIn("4B", turn["body"])
        self.assertEqual([c["tool"] for c in turn["calls"]], ["carrier.get_stop"])
        self.assertFalse(case.dispatch.note)
        case.respond("Yes, save it")
        self.assertIn("4B", case.dispatch.note)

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
