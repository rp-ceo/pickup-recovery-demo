import json

from carrier import MockServices
from choices import read_choice
from email_reply import current_reply
from intent import read_intent
from pickup import Case, handle
from reader import Reader


class LiveInbox:
    def __init__(self, reader, setup="offered"):
        record = {"offered": "P101", "first": "P101", "dispute": "P103"}[setup]
        self.reader = reader
        self.case = Case(record)
        self.tools = MockServices()
        self.turn = 0
        if setup == "offered":
            handle(self.case, self.tools, "", carrier_event=True)

    def respond(self, email):
        if not isinstance(email, str) or not 1 <= len(email.strip()) <= 1200:
            raise ValueError("Enter a message of up to 1,200 characters.")
        message = current_reply(email.strip(), self.case.last_reply)
        suggested = self.reader.read(message) if message else "unknown"
        method = "The workflow handled this turn using the existing case."
        choice = read_choice(self.case, message)
        if choice.discusses_offer:
            method = "The booking rules checked the wording against the current offer."

        def classify(text):
            nonlocal method
            explicit = read_intent(text)
            if explicit != "unknown":
                method = "The message matched an existing pickup rule."
                return explicit
            method = "The workflow used the model’s reading."
            if suggested in {"unknown", "other", "time_question", "slot_choice"}:
                method = "The model supplied no instruction the workflow could act on."
                return "unknown"
            return suggested

        start = len(self.tools.calls)
        self.turn += 1
        result = handle(self.case, self.tools, email.strip(), classify=classify, message_id=str(self.turn))
        calls = self.tools.calls[start:]
        task = self.tools.queue.get(self.case.case_id)
        return {"reading": suggested, "method": method, "state": self.case.state.value,
                "message": result["message"], "calls": calls, "review": task["next_step"] if task else None,
                "reason": task["reason"] if task else None, "window": self.case.accepted_window, "offer": self.case.offered,
                "bookings": len(self.tools.bookings), "reference": self.case.booking_reference}


def start_inbox():
    global model
    model = Reader()


def new_case(setup):
    global inbox
    inbox = LiveInbox(model, setup)
    return json.dumps(inbox.case.offered)


def send_email(text):
    return json.dumps(inbox.respond(text), ensure_ascii=False)
