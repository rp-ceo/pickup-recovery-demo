import re
from dataclasses import replace

from intent import read_intent
from readiness import Visit, check_visit


STREET = "18 Market Street"
UNIT = r"(?:flat|apartment|apt\.?|unit)\s*#?\s*(\d{1,4}[a-z]?)"


def read_unit(text):
    bare = text.strip().rstrip(".!").strip()
    bare = re.sub(r"^(?:it['’]s|it is|my (?:flat|apartment) number is|the address is)\s+", "", bare, flags=re.I)
    bare = re.sub(r"[, ]+thanks$", "", bare, flags=re.I).strip()
    value = re.fullmatch(r"\d{1,4}[a-z]?", bare, re.I)
    if value:
        return value.group().upper()
    for pattern in (UNIT, rf"{STREET}\s*,?\s*{UNIT}", rf"{UNIT}\s*,?\s*{STREET}"):
        match = re.fullmatch(pattern, bare, re.I)
        if match:
            return match[1].upper()
    return None


class Dispatch:
    def __init__(self):
        self.booking = "HOME-18"
        self.note = ""

    def inspect(self):
        return {"booking": self.booking, "street": STREET, "flat": self.note, "dispatched": False}

    def save(self, booking, note):
        if booking == self.booking:
            self.note = note
        return {"booking": self.booking, "note": self.note}


class BeforeVisit:
    def __init__(self, reader, dispatch=None):
        self.reader = reader
        self.dispatch = dispatch or Dispatch()
        self.visit = Visit("scheduled", "the flat number", booking_ref=self.dispatch.booking)
        self.pending = None
        self.state = "ASK_UNIT"
        self.support_task = None

    def result(self, body, meaning, action, calls=(), used_model=False, suggestions=()):
        return {"state": self.state, "body": body, "meaning": meaning, "action": action,
                "used_model": used_model, "calls": list(calls), "offer": {},
                "suggestions": suggestions, "before": True}

    def open(self):
        record = self.dispatch.inspect()
        self.visit = replace(self.visit, detail_on_file=bool(record["flat"]),
                             stage="dispatched" if record["dispatched"] else "scheduled")
        decision = check_visit(self.visit)
        calls = [{"tool": "carrier.get_stop", "result": record}]
        if decision.action != "ask":
            self.state = "DONE"
            return self.result(decision.reply or "Your pickup is still scheduled.", decision.title,
                               decision.note, calls)
        return self.result(f"The driver has {record['street']} for your pickup today, but the flat number is missing. Which flat should they ring?",
                           "The booked stop has a street address and no flat number.",
                           "Ask before the driver leaves.", calls, suggestions=[["Flat 4B", "Flat 4B"], ["I’ve moved", "That entry phone belongs to the flat where I used to live."]])

    def respond(self, text):
        if self.state in {"DONE", "REVIEW"}:
            return self.result("The pickup note is already saved." if self.state == "DONE" else
                               "Support is checking this visit. The original address is still on the booking.",
                               "This address check has ended.", "Keep the existing visit.")
        if self.pending and text.strip().casefold() in {"yes", "yes please", "confirm", "save it", "yes, save it"}:
            candidate = replace(self.visit, directions=self.pending, request_sent=False)
            if check_visit(candidate).action != "send_directions":
                raise ValueError("Cannot amend this stop")
            receipt = self.dispatch.save(candidate.booking_ref, candidate.directions)
            self.visit = replace(candidate, receipt_ref=receipt["booking"], saved_directions=receipt["note"],
                                 request_sent=True, update_due=True)
            decision = check_visit(self.visit)
            self.pending = None
            self.state = "DONE" if decision.action == "acknowledge" else "REVIEW"
            calls = [{"tool": "carrier.save_note", "result": receipt}]
            if self.state == "REVIEW":
                self.support_task = {"booking": candidate.booking_ref, "reason": "Verify pickup note"}
                calls.append({"tool": "support.handoff", "result": self.support_task})
            return self.result(decision.reply, "The shopper approved the exact pickup note.",
                               "Keep the same visit. Dispatch saved the note." if self.state == "DONE" else
                               "Ask Support to verify the carrier’s receipt.",
                               calls)
        unit = read_unit(text)
        if unit:
            self.pending = f"{STREET}, Flat {unit}"
            self.state = "CONFIRM_UNIT"
            return self.result(f"Shall I send “{self.pending}” to the driver for today’s pickup?",
                               f"The shopper supplied flat {unit}.", "Check the full address with the shopper.",
                               suggestions=[["Yes, save it", "Yes, save it"]])
        self.pending = None
        explicit = read_intent(text)
        model_change = explicit == "unknown" and self.reader.read(text) == "address_change"
        if explicit == "address_change" or model_change:
            self.support_task = {"booking": self.visit.booking_ref, "reason": "Verify new collection address"}
            self.state = "REVIEW"
            return self.result("It sounds like the street address may have changed. I’ve flagged the booking for Support to check with the carrier. The original address still stands.",
                               "The shopper may have moved to another address.",
                               "Hold the amendment. Support must verify the new stop.", used_model=model_change,
                               calls=[{"tool": "support.handoff", "result": self.support_task}])
        self.state = "ASK_UNIT"
        return self.result(f"Is {STREET} still the right building? If so, send just the flat number, for example 4B. If you’ve moved, tell me.",
                           "The correct pickup address is still unclear.", "Leave the booking unchanged.",
                           suggestions=[["Flat 4B", "Flat 4B"]])
