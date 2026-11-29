import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "review" / "live"))
from reader import Reader
from visit import BeforeVisit, read_unit


class AddressNoteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reader = Reader()

    def setUp(self):
        self.case = BeforeVisit(self.reader)
        self.opening = self.case.open()

    def test_confirmed_note_matches_the_booking(self):
        self.assertIn("flat number is missing", self.opening["body"])
        self.case.respond("It's flat 7C, thanks!")
        self.assertEqual(self.case.dispatch.note, "")
        result = self.case.respond("Yes, save it")
        self.assertEqual(result["state"], "DONE")
        receipt = result["calls"][0]["result"]
        self.assertEqual(receipt, {"booking": self.case.visit.booking_ref, "note": "18 Market Street, Flat 7C"})
        self.assertIn(receipt["note"], result["body"])
        self.assertFalse(self.case.respond("confirm")["calls"])

    def test_address_correction_replaces_pending_note(self):
        self.case.respond("18 Market Street, flat 4B")
        self.case.respond("Flat 6A")
        self.assertIn("Flat 6A", self.case.respond("confirm")["body"])

    def test_ambiguous_text_revokes_pending_approval(self):
        self.case.respond("4B")
        self.case.respond("maybe 3A or 4B")
        self.assertNotEqual(self.case.respond("yes")["state"], "DONE")
        self.assertEqual(self.case.dispatch.note, "")

    def test_complete_address_then_conversational_consent(self):
        result = self.case.respond("Hello! We live in unit 13D at 18 Market St.")
        self.assertEqual(result["state"], "CONFIRM_UNIT")
        for question in ("Does this affect my window?", "Will my pickup time stay the same?"):
            result = self.case.respond(question)
            self.assertIn("13D", result["body"])
            self.assertFalse(result["calls"])
        self.case.respond("Yes, that’s correct. Please pass it on.")
        self.assertEqual(self.case.dispatch.note, "18 Market Street, Flat 13D")

    def test_qualified_consent_cannot_update_dispatch(self):
        for response in ("Yes, but wait.", "Sure?", "Go ahead only if it's free."):
            case = BeforeVisit(self.reader)
            case.open()
            case.respond("flat 12C")
            case.respond(response)
            self.assertEqual(case.dispatch.note, "")

    def test_another_street_requires_a_coverage_check(self):
        result = self.case.respond("We live at 72 Willow Lane now, unit 6A.")
        self.assertEqual(result["state"], "REVIEW")
        self.assertFalse(result["used_model"])
        self.assertEqual(self.case.dispatch.note, "")

    def test_other_street_and_questions_are_not_flat_numbers(self):
        for text in ("8 River St, flat 4B", "Maybe flat 4B?", "not flat 4B", "flat 4B or 5C"):
            self.assertIsNone(read_unit(text))

    def test_old_address_needs_review(self):
        self.case.respond("Flat 4B")
        result = self.case.respond("That entry phone belongs to the flat where I used to live.")
        self.assertEqual(result["state"], "REVIEW")
        self.assertTrue(result["used_model"])
        self.assertEqual(self.case.support_task["booking"], self.case.visit.booking_ref)
        self.assertEqual(self.case.dispatch.note, "")

    def test_wrong_or_missing_receipt_cannot_confirm_the_note(self):
        for receipt in ({"booking": "OTHER", "note": "18 Market Street, Flat 4B"},
                        {"booking": "HOME-18", "note": ""}):
            case = BeforeVisit(self.reader)
            case.open()
            case.respond("flat 4B")
            with patch.object(case.dispatch, "save", return_value=receipt):
                result = case.respond("confirm")
            self.assertEqual(result["state"], "REVIEW")
            self.assertNotIn("now reads", result["body"])
