import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "review" / "live"))
from demo import run_case
from inbox import LiveInbox, RulesOnly
from pickup import handle
from pilot import collection_rates
from reader import Reader
from visit import BeforeVisit


class PickupFollowupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reader = Reader()

    def test_remaining_item_needs_a_verified_label(self):
        messages = (
            "I need someone to pick up only the toaster. The headphones have already gone back.",
            "I already shipped the cushion back. Only the lamp needs collecting.",
            "El teclado ya se devolvió. Solo queda por recoger el monitor.",
            "Solo quiero que recojan el abrigo. Ya he devuelto las botas.",
        )
        for email in messages:
            for button in (True, False):
                with self.subTest(email=email, button=button):
                    inbox = LiveInbox(self.reader)
                    revision = inbox.case.offer_number
                    response = inbox.respond(email)
                    self.assertEqual(response["reason"], "Partial collection")
                    if email.startswith(("El teclado", "Solo quiero")):
                        self.assertIn("etiqueta", response["body"])
                    self.assertEqual(response["offer"], {})
                    self.assertIn("support.handoff", [c["tool"] for c in response["calls"]])
                    if button:
                        handle(inbox.case, inbox.tools, "", selected_slot="B", offer_number=revision)
                    else:
                        inbox.respond("Opción B")
                    self.assertFalse(inbox.tools.bookings)

    def test_pickup_as_alternative_to_post(self):
        for email in ("I don't want to return this by post. Could the driver collect it instead?",
                      "No quiero devolverlo por correo. Prefiero recogida a domicilio."):
            with self.subTest(email=email):
                inbox = LiveInbox(self.reader)
                response = inbox.respond(email)
                self.assertEqual(set(response["offer"]), {"A", "B"})
                self.assertIsNone(response["reason"])
                self.assertFalse(inbox.tools.bookings)
                self.assertEqual(inbox.respond("Option B")["bookings"], 1)

    def test_conditional_slot_is_a_price_question(self):
        for email in ("Only the second one if it is free.", "Solo la segunda si es gratis."):
            inbox = LiveInbox(self.reader)
            inbox.respond("¿Me vais a cobrar por otra recogida?")
            result = inbox.respond(email)
            self.assertEqual(result["answer"], "conditional_cost")
            self.assertIn("12:00", result["body"])
            self.assertIn("?", result["body"])
            self.assertEqual((result["bookings"], result["reason"]), (0, None))

    def test_visit_answer_follows_carrier_record(self):
        email = "I was home all afternoon. Nobody rang. Is anyone still coming?"
        known = LiveInbox(self.reader, "first").respond(email)
        self.assertIn("can leave", known["body"])
        self.assertEqual(set(known["offer"]), {"A", "B"})
        disputed = LiveInbox(self.reader, "dispute").respond(email)
        self.assertEqual(disputed["reason"], "Shopper marked unavailable")
        silent = LiveInbox(self.reader, "silent").respond(email)
        self.assertIn("19:00", silent["body"])
        self.assertFalse(silent["offer"])

    def test_day_and_consent(self):
        inbox = LiveInbox(self.reader)
        response = inbox.respond("El martes no puedo. ¿Hay algún hueco otro día?")
        self.assertEqual(set(response["offer"]), {"A", "B"})
        self.assertIsNone(response["reason"])
        confirmed = inbox.respond("Thursday works for me, please book it.")
        self.assertEqual((confirmed["bookings"], confirmed["state"]), (1, "RESOLVED"))

    def test_access_note_and_correction(self):
        case = BeforeVisit(self.reader)
        first = case.respond("Piso 3, puerta B. El timbre pone Luna.")
        self.assertIn("¿", first["body"])
        self.assertIn("Luna", case.respond("3B")["body"])
        case.respond("Yes, save it")
        self.assertIn("Flat 3B. Buzzer: Luna", case.dispatch.note)
        case.respond("En realidad es el 4º B, no el 3º B.")
        self.assertIn("Flat 3B.", case.dispatch.note)
        updated = case.respond("Sí, guárdalo")
        self.assertIn("Flat 4B. Buzzer: Luna", case.dispatch.note)
        self.assertIn("confirmado", updated["body"])

    def test_broken_intercom(self):
        case = BeforeVisit(self.reader)
        self.assertFalse(case.respond("The buzzer is broken. Please call me when you arrive.")["calls"])
        case.respond("Flat 8D")
        self.assertFalse(case.dispatch.note)
        case.respond("Yes, save it")
        self.assertIn("Intercom out of order. Phone on arrival if possible.", case.dispatch.note)

    def test_withdrawn_call_request(self):
        case = BeforeVisit(self.reader)
        case.respond("The buzzer is broken. Please call me on arrival.")
        case.respond("Flat 8D")
        case.respond("Actually, don't call me.")
        case.respond("Yes, save it")
        self.assertIn("Intercom out of order.", case.dispatch.note)
        self.assertNotIn("Phone on arrival", case.dispatch.note)

    def test_previsit_handover_supersedes_directions(self):
        for email in ("Ya entregué la caja al mensajero hace media hora.", "The courier already collected it."):
            for previous in ((), ("4C",), ("4C", "Yes, save it")):
                with self.subTest(email=email, previous=previous):
                    case = BeforeVisit(self.reader)
                    for text in previous:
                        case.respond(text)
                    response = case.respond(email)
                    self.assertEqual(response["state"], "REVIEW")
                    self.assertEqual([c["tool"] for c in response["calls"]], ["carrier.get_stop", "support.handoff"])
                    self.assertFalse(case.respond("Yes, save it")["calls"])

    def test_without_model(self):
        response = LiveInbox(RulesOnly()).respond("Thursday works for me, please book it.")
        self.assertEqual(response["bookings"], 1)
        self.assertFalse(response["used_model"])

    def test_inbound_resolution(self):
        self.assertTrue(run_case("P101", slot="B")["inbound_resolved_under_24h"])
        proactive = run_case("P118", scripted=True)
        self.assertTrue(proactive["autonomous_under_24h"])
        self.assertFalse(proactive["inbound_resolved_under_24h"])


class CollectionWindowTests(unittest.TestCase):
    def test_cutoff_and_missing_outcomes(self):
        start = "2026-11-01T08:00:00+01:00"
        end = "2026-11-01T12:00:00+01:00"
        dates = {"on-time": "2026-11-08T06:59:59Z", "edge": "2026-11-08T07:00:00Z",
                 "late": "2026-11-20T09:00:00Z", "unseen": None, "miss": None, "disputed": start}
        scheduled = [{"return_id": k, "group": "A", "visits_complete": True, "start": start, "end": end}
                     for k in dates]
        scheduled.append(dict(scheduled[0], return_id="new", start="2026-11-15T09:00:00Z", end="2026-11-15T13:00:00Z"))
        events = [{"return_id": k, "visit_id": "v1", "at": t} for k, t in dates.items() if t]
        data = {"as_of": "2026-11-21T09:00:00Z", "scheduled": scheduled, "arrivals": events, "scans": events,
                "first_visit_misses": [{"return_id": k, "at": end} for k in ("miss", "disputed")]}
        group = collection_rates(data)["A"]
        self.assertEqual((group["assigned"], group["pending"], group["scheduled"]), (7, 1, 6))
        self.assertEqual((group["first_visit"], group["confirmed_first_misses"], group["first_visit_unknown"]), (1, 1, 4))
        self.assertEqual(group["first_visit_per_100"], 16.67)
        data["as_of"] = start
        self.assertIsNone(collection_rates(data)["A"]["first_visit_per_100"])
