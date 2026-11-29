import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "review" / "live"))

from inbox import LiveInbox
from pickup import handle
from reader import Reader
from visit import BeforeVisit


class TicketTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reader = Reader()

    def test_handover_retires_both_booking_channels(self):
        reports = (
            "Thursday would have been great. I posted my parcel at lunchtime instead.",
            "My partner put the package in the locker yesterday evening, so we're all set.",
            "The post office has it. I dropped our box off there before closing.",
            "The courier took our parcel this morning. Is Thursday still on your calendar?",
            "Ya he dejado mi paquete en Correos. ¿Por qué me sale el jueves?",
            "Me iba bien el jueves, pero lo he llevado a la oficina de Correos al salir.",
            "Mi padre le dio la caja al cartero a las once. ¿Hago algo más?",
            "La caja sigue con mi vecina; ahora mismo no la tengo para el jueves.",
            "No estoy seguro de si mi hermano llevó la caja a Correos.",
            "Esta mañana depositamos la caja en la taquilla. ¿Tengo que cancelar la visita?",
        )
        for report in reports:
            for channel in ("button", "email"):
                with self.subTest(report=report, channel=channel):
                    inbox = LiveInbox(self.reader)
                    number = inbox.case.offer_number
                    self.assertFalse(inbox.respond(report)["offer"])
                    if channel == "button":
                        handle(inbox.case, inbox.tools, "", selected_slot="B", offer_number=number)
                    else:
                        inbox.respond("Option B please.")
                    self.assertFalse(inbox.tools.bookings)
                    self.assertIsNone(inbox.case.resolved_at)
                    self.assertFalse(inbox.tools.notices)

    def test_retained_parcel(self):
        result = LiveInbox(self.reader, "first").respond(
            "Spent my entire afternoon watching for the courier. I've still got the parcel.")
        self.assertTrue(result["offer"])
        self.assertIsNone(result["reason"])

    def test_exact_note(self):
        case = BeforeVisit(self.reader)
        reply = case.respond("Same building, flat 7D. Please ring López on the buzzer.")
        self.assertIn("18 Market Street, Flat 7D. Buzzer: López", reply["body"])
        self.assertFalse(case.dispatch.note)
        case.respond("Yes, save it.")
        self.assertEqual(case.dispatch.note, "18 Market Street, Flat 7D. Buzzer: López")

    def test_same_ticket_different_record(self):
        text = "I took the whole day off to wait for someone to fetch this box. It never left my hall."
        for setup, action in (("first", "OFFERED"), ("dispute", "HUMAN_REVIEW")):
            reply = LiveInbox(self.reader, setup, compare=True).respond(text)
            self.assertTrue(reply["used_model"])
            self.assertEqual(reply["state"], action)
            self.assertEqual(reply["comparison"]["state"], "NEEDS_CLARIFICATION")

    def test_rules_can_book(self):
        inbox = LiveInbox(self.reader, compare=True)
        reply = inbox.respond("Thursday is fine for me.")
        self.assertEqual(reply["bookings"], 1)
        self.assertFalse(reply["used_model"])
        self.assertEqual(reply["state"], reply["comparison"]["state"])
