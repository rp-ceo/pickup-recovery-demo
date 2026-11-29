import json
from copy import deepcopy

from carrier import MockServices
from choices import read_choice
from email_reply import current_reply
from intent import PARCEL_STILL_HERE, VISIT_QUESTIONS, read_intent
from messages import offer_message, plain_spanish, window_label
from pickup import Case, handle
from reader import Reader, has_conflicting_report
from visit import BeforeVisit


class LiveInbox:
    def __init__(self, reader, setup="offered", compare=False):
        record = {"offered": "P101", "first": "P101", "dispute": "P103", "silent": "P102"}[setup]
        self.reader = reader
        self.case = Case(record)
        self.tools = MockServices()
        self.compare = compare
        self.turn = 0
        self.opening = None
        if setup == "offered":
            self.opening = handle(self.case, self.tools, "", carrier_event=True)["message"]

    def respond(self, email):
        if not isinstance(email, str) or not 1 <= len(email.strip()) <= 1200:
            raise ValueError("Enter a message of up to 1,200 characters.")
        message = current_reply(email.strip(), self.case.last_reply)
        suggested = self.reader.read(message) if message else "unknown"
        method = "The workflow handled this turn using the existing case."
        used_model = False
        choice = read_choice(self.case, message)
        if choice.discusses_offer:
            method = "The booking rules checked the wording against the current offer."

        def classify(text):
            nonlocal method, used_model
            explicit = read_intent(text)
            if suggested in {"repeat_miss", "return_mismatch", "partial_collection"} and explicit != suggested:
                method = "The message did not establish a repeat miss or identify a different parcel."
                return explicit
            possible_conflict = explicit in VISIT_QUESTIONS and has_conflicting_report(text, suggested, self.reader)
            if explicit != "unknown" and not possible_conflict:
                method = "The message matched an existing pickup rule."
                return explicit
            method = "The workflow used the model’s reading."
            if suggested == "already_collected" and PARCEL_STILL_HERE.search(plain_spanish(text).replace("’", "'")):
                method = "The shopper still has the parcel. Check what happened before arranging a visit."
                return "unknown"
            if suggested in {"unknown", "other", "time_question", "slot_choice"}:
                method = "The model supplied no instruction the workflow could act on."
                return "unknown"
            used_model = True
            return suggested

        previous_offer = bool(self.case.offered)
        previous_booking = self.case.booking_reference
        start = len(self.tools.calls)
        baseline = deepcopy((self.case, self.tools)) if self.compare or suggested != "unknown" else None
        self.turn += 1
        result = handle(self.case, self.tools, email.strip(), classify=classify, message_id=str(self.turn))
        calls = self.tools.calls[start:]
        task = self.tools.queue.get(self.case.case_id)
        if not used_model and choice.discusses_offer:
            method = "The workflow matched the reply to the current offer."
        comparison = None
        if used_model or self.compare:
            shadow_case, shadow_tools = baseline
            otherwise = handle(shadow_case, shadow_tools, email.strip(), message_id=str(self.turn))
            comparison = {"state": shadow_case.state.value, "message": otherwise["message"]}
        conversation = self.conversation(result["message"])
        return {"comparison": comparison, "impact": self.impact(), "reading": suggested, "method": method, "used_model": used_model, "state": self.case.state.value,
                "selected": choice.slot, "answer": result.get("answer", choice.answer), "had_offer": previous_offer,
                "previous_booking": previous_booking, **conversation,
                "message": result["message"], "calls": calls, "review": task["next_step"] if task else None,
                "reason": task["reason"] if task else None, "window": self.case.accepted_window,
                "bookings": len(self.tools.bookings), "reference": self.case.booking_reference}

    def conversation(self, message):
        slots = self.case.offered if self.case.shown_slots is None else self.case.shown_slots
        options = {key: window_label(self.case.offered[key], self.case.language) for key in slots}
        body = message
        if options:
            instructions = offer_message(self.case, False, True, None)
            if body.endswith(instructions):
                prompt = "¿Qué franja prefieres?" if self.case.language == "es" else "Which window would you like?"
                if self.case.offer_number > 1:
                    codes = [f"{key}/{self.case.offer_number}" for key in options]
                    prompt = ("La oferta anterior ha caducado. Elige una franja aquí o responde " + " o ".join(codes) + "."
                              if self.case.language == "es" else
                              "The old offer is closed. Choose a time below or reply " + " or ".join(codes) + ".")
                body = body[:-len(instructions)].strip() or prompt
        return {"body": body, "offer": options, "revision": self.case.offer_number}

    def impact(self):
        reference = self.case.booking_reference
        return {"bookings": len(self.tools.bookings), "handoffs": int(self.tools.was_handed_off(self.case.case_id)),
                "notified": bool(reference and reference in self.tools.notices),
                "resolved": self.case.state.value == "RESOLVED" and self.case.resolved_at is not None,
                "scan": self.case.collection_scan_observed_at is not None}


class RulesOnly:
    def read(self, text):
        return "unknown"


def start_inbox(rules_only=False):
    global model
    model = RulesOnly() if rules_only else Reader()


def new_case(setup):
    global inbox
    if setup == "before":
        inbox = BeforeVisit(model)
        return json.dumps(inbox.open())
    custom = {"ticket-missed": "first", "ticket-disputed": "dispute", "ticket-silent": "silent"}
    inbox = LiveInbox(model, custom.get(setup, setup), compare=setup in custom)
    return json.dumps({**inbox.conversation(inbox.opening), "message": inbox.opening,
                       "calls": inbox.tools.calls, "impact": inbox.impact()})


def send_email(text):
    return json.dumps(inbox.respond(text), ensure_ascii=False)
