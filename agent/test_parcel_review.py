import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "review" / "live"))

from inbox import LiveInbox
from pickup import handle
from reader import Reader
from visit import BeforeVisit


class Rules:
    def read(self, text):
        return "unknown"


class ParcelReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.readers = (Rules(), Reader())

    def test_wrong_return_retires_the_old_offer(self):
        for reader in self.readers:
            for message in (
                "Sorry, this email is for the shoes. The pickup I missed was for a kettle on another order.",
                "I mixed up my returns. It’s the coat I need collected.",
                "This link is for my boots. The item I meant was the clock.",
                "The email shows the shoes. It's the kettle that needs picking up, though.",
                "Me equivoqué de pedido. Necesito que recojan la cafetera.",
                "Thursday is fine for return P103 instead.",
            ):
                with self.subTest(message=message, mode=type(reader).__name__):
                    inbox = LiveInbox(reader)
                    version = inbox.case.offer_number
                    hold = inbox.respond(message)
                    self.assertEqual(hold["reason"], "Return mismatch")
                    self.assertRegex(hold["body"], "return number|número de devolución|passed P103 to Support")
                    handle(inbox.case, inbox.tools, "", selected_slot="B", offer_number=version)
                    for reply in ("Thursday works", "RMA-772", "Yes", "Option B/1"):
                        result = inbox.respond(reply)
                        self.assertFalse(result["offer"])
                        self.assertEqual(result["bookings"], 0)
                    self.assertEqual(inbox.tools.queue["P101"]["parcels"]["reported_reference"], "RMA-772")
                    self.assertFalse(inbox.tools.notices)
                    self.assertIsNone(inbox.case.resolved_at)

    def test_only_the_verified_remaining_box_gets_a_new_offer(self):
        for reader in self.readers:
            inbox = LiveInbox(reader)
            hold = inbox.respond("There were two boxes. He took the small one and left the big one.")
            details = inbox.tools.queue["P101"]["parcels"]
            self.assertEqual(details, {"collected": "the small one", "remaining": "the big one"})
            self.assertEqual(hold["reason"], "Partial collection")
            for text in ("Yes.", "Yes, I still have the big one.", "Thursday please", "Option B/1"):
                result = inbox.respond(text)
                self.assertFalse(result["offer"])
                self.assertFalse(result["bookings"])
                self.assertIn("parcel number", result["body"])
            fresh = inbox.respond("The label on the big box is PKG-101.")
            self.assertIn("PKG-101", fresh["body"])
            self.assertEqual((len(fresh["offer"]), fresh["revision"]), (2, 2))
            stale = inbox.respond("Option B/1")
            self.assertFalse(stale["bookings"])
            self.assertIn("B/2", stale["body"])
            booked = inbox.respond("Option B/2")
            self.assertEqual((booked["bookings"], booked["impact"]["handoffs"]), (1, 1))
            self.assertEqual(inbox.tools.bookings["P101"]["parcel_reference"], "PKG-101")
            self.assertIn("PKG-101", booked["body"])
            self.assertTrue(booked["impact"]["notified"])

    def test_uncertain_parcel_stays_on_hold(self):
        for replies in (
                ("La pequeña ya se la di al conductor.", "Sí", "La etiqueta es de otra devolución"),
                ("PKG-101 or PKG-105, not sure",),
                ("The one he collected was PKG-101",),
                ("PKG-331", "PKG-101"),
                ("Actually, the courier took the parcel.", "PKG-101")):
            inbox = LiveInbox(self.readers[1])
            inbox.respond("Eran dos cajas. Se llevó la pequeña y dejó la grande.")
            for reply in replies:
                self.assertFalse(inbox.respond(reply)["offer"])
            self.assertFalse(inbox.respond("Option A/1")["bookings"])

    def test_correction_with_a_reference(self):
        inbox = LiveInbox(self.readers[1])
        result = inbox.respond("That's for the wrong RMA. Mine is RMA-778.")
        self.assertIn("RMA-778", result["body"])
        self.assertIn("19:00", result["body"])
        self.assertFalse(inbox.respond("Option B/1")["bookings"])
        self.assertIn("RMA-778", inbox.respond("Thanks.")["body"])

    def test_collection_with_named_items(self):
        for reader in self.readers:
            for message in ("He collected my toaster, but the blender is still here.",
                            "El conductor recogió el paquete azul; aquí queda el rojo.",
                            "Ya recogieron una de las dos cajas. Necesito devolver la otra."):
                inbox = LiveInbox(reader)
                self.assertEqual(inbox.respond(message)["reason"], "Partial collection")
                self.assertFalse(inbox.respond("Yes.")["offer"])
                self.assertFalse(inbox.respond("Option B/1")["bookings"])

    def test_parcel_status_is_rechecked_at_booking(self):
        inbox = LiveInbox(self.readers[1])
        inbox.respond("One of my two boxes was collected. The driver took the small one.")
        fresh = inbox.respond("PKG-101")
        self.assertTrue(fresh["offer"])
        original = inbox.tools.book_once

        def booking(*args):
            inbox.tools.cases["P101"]["pickup_parcel"]["status"] = "collected"
            return original(*args)

        with patch.object(inbox.tools, "book_once", side_effect=booking):
            turn = inbox.respond("Option A/2")
        self.assertFalse(turn["offer"])
        self.assertFalse(turn["bookings"])
        self.assertFalse(inbox.tools.notices)

    def test_price_and_choice_in_both_languages(self):
        for reader in self.readers:
            for question, expected, choice, day in (
                    ("How much is this going to cost me?", "no charge", "Wednesday please.", "Wed"),
                    ("Is the replacement free?", "no charge", "Thursday is fine", "Thu"),
                    ("Does rebooking cost me anything?", "no charge", "Option B", "Thu"),
                    ("¿Cuánto me costará?", "No tendrás que pagar", "Me va bien el miércoles por la mañana, reservadlo por favor.", "Wed"),
                    ("¿Esta recogida es gratis?", "No tendrás que pagar", "Para mí el jueves por la tarde está bien. Resérvalo.", "Thu"),
                    ("¿La nueva visita tiene algún coste?", "No tendrás que pagar", "Genial, reservadme la franja del miércoles por la mañana, por favor.", "Wed")):
                with self.subTest(question=question, mode=type(reader).__name__):
                    inbox = LiveInbox(reader)
                    quoted = inbox.respond(question)
                    self.assertIn(expected, quoted["body"])
                    self.assertEqual((len(quoted["offer"]), quoted["bookings"]), (2, 0))
                    self.assertIn("merchant.check_rebooking_permission", [c["tool"] for c in quoted["calls"]])
                    booked = inbox.respond(choice)
                    self.assertEqual(booked["bookings"], 1)
                    self.assertTrue(booked["window"].startswith(day))

    def test_disputed_or_unapproved_price(self):
        for message in ("I was charged €6. Why?", "Me habéis cobrado 6 euros. ¿Por qué?"):
            inbox = LiveInbox(self.readers[1])
            turn = inbox.respond(message)
            self.assertEqual(inbox.tools.queue["P101"]["owner"], "Merchant Operations")
            self.assertFalse(turn["offer"])
        inbox = LiveInbox(self.readers[1])
        terms = inbox.tools.merchant_policies["demo-store"]
        terms["repeat_charge_payer"] = "carrier"
        self.assertIn("The carrier covers", inbox.respond("Who pays for the pickup?")["body"])
        terms["free_rebooking_approved"] = False
        held = inbox.respond("Is the replacement free?")
        self.assertEqual(held["reason"], "Repeat pickup funding")
        self.assertFalse(held["offer"])

    def test_label_answer_matches_service_policy(self):
        for reader in self.readers:
            for question in ("No printer here. Can the driver scan the QR code on my phone?",
                             "No tengo impresora. ¿Sirve el código QR del móvil?"):
                inbox = LiveInbox(reader)
                turn = inbox.respond(question)
                self.assertEqual(turn["reason"], "Label policy")
                self.assertIn("QR", turn["body"])
                self.assertRegex(turn["body"], "check|comprobar")
                self.assertFalse(turn["offer"])
                self.assertFalse(inbox.respond("Thursday please")["bookings"])
            for method, expect, fragment in (("mobile_qr", True, "accepts the QR"), ("printed_label", False, "printer-free")):
                inbox = LiveInbox(reader)
                inbox.tools.cases["P101"]["label_method"] = method
                turn = inbox.respond("I can't print. Is a QR code enough?")
                self.assertEqual(bool(turn["offer"]), expect)
                self.assertIn(fragment, turn["body"])

    def test_access_request_reaches_dispatch(self):
        for reader in self.readers:
            for message, answer in (("I am deaf and won't hear the doorbell. Could the courier text me when they arrive?", "text you"),
                                    ("¿Podría el repartidor avisarme por SMS al llegar?", "mensaje al llegar")):
                inbox = LiveInbox(reader)
                result = inbox.respond(message)
                self.assertEqual(result["reason"], "Arrival text")
                self.assertIn(answer, result["body"])
                self.assertIn("dispatch", result["review"])
                self.assertNotIn("account", result["body"])
                self.assertFalse(inbox.respond("Option A")["bookings"])

    def test_correction_after_dispatch_acknowledges_a_note(self):
        visit = BeforeVisit(self.readers[1])
        visit.open()
        visit.respond("Flat 4B. The buzzer says Bennett.")
        visit.respond("Yes, save it")
        change = visit.respond("Sorry, actually, flat 4D, not 4B.")
        self.assertEqual(change["state"], "CONFIRM_UNIT")
        self.assertIn("4B", visit.dispatch.note)
        self.assertIn("4D. Buzzer: Bennett", change["body"])
        receipt = visit.respond("Yes, save it")["calls"][0]["result"]
        self.assertEqual((receipt["booking"], receipt["note"]), ("HOME-18", "18 Market Street, Flat 4D. Buzzer: Bennett"))

    def test_concurrent_dispatch_note_is_preserved(self):
        visit = BeforeVisit(self.readers[1])
        visit.open()
        visit.respond("Flat 4B. The buzzer says Bennett.")
        visit.respond("Yes, save it")
        visit.dispatch.note = "18 Market Street, Flat 4B. Buzzer: Jones"
        visit.respond("Sorry, flat 4D, not 4B.")
        result = visit.respond("Yes, save it")
        self.assertEqual(result["state"], "REVIEW")
        self.assertTrue(visit.dispatch.note.endswith("Buzzer: Jones"))
