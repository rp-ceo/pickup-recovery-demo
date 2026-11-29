import re
from dataclasses import replace

from intent import VISIT_QUESTIONS, read_intent
from messages import MESSAGES, SPANISH, plain_spanish
from reader import has_conflicting_report
from readiness import Visit, check_visit


STREET = "18 Market Street"
UNIT = r"(?:flat|apartment|apt\.?|unit|piso|apartamento)\s*#?\s*(\d{1,4}[a-z]?)"


KNOWN_STREET = r"18\s+market\s+(?:street|st\.?)"
STREET_ADDRESS = re.compile(r"\b\d+[a-z]?\s+(?:[a-z][\w'-]*\s+){1,4}(?:street|st|road|rd|lane|ln|avenue|ave|drive|way)\b", re.I)
CONSENT = re.compile(r"(?:yes|yep|yeah|sure|ok(?:ay)?|confirm(?:ed)?|go ahead|"
                     r"(?:(?:that|it)(?:'s| is) )?(?:right|correct)|"
                     r"(?:please )?(?:save (?:it|that)|(?:send|pass) (?:it|that)(?: on)?(?: to (?:the|my) driver)?))")
TIME_QUESTION = re.compile(r"(?:(?:can|could) you (?:tell me|confirm) (?:if|whether) )?"
                           r"(?:(?:(?:will|does|would) )?(?:that|this|it) (?:change|changes|affect|affects) "
                           r"(?:my|the) (?:pickup |collection )?(?:time|window)|"
                           r"(?:will|does) (?:my|the) (?:pickup |collection )?(?:time|window) (?:stay|remain) the same)")


def normalized(text):
    return text.strip().casefold().replace("’", "'").strip(" .!")


def confirms_note(text):
    parts = [part.strip() for part in re.split(r"[,!.;]+|\s+and\s+", normalized(text)) if part.strip()]
    if plain_spanish(normalized(text)) in {"si", "si, guardalo", "si, correcto", "guardalo", "confirmo"}:
        return True
    return bool(parts) and all(CONSENT.fullmatch(part.removesuffix(" please")) for part in parts)


def read_unit(text):
    bare = normalized(text)
    bare = re.sub(r"^(?:hi|hello|hey)[,!\.\s]+", "", bare)
    bare = re.sub(r"^(?:(?:i'm|i am|we're|we are|i live|we live) (?:in|at)|it's|it is|"
                  r"my (?:flat|apartment) number is|the address is)\s+", "", bare)
    bare = re.sub(r"^(?:same building|same address|mismo edificio)[,; ]+", "", bare)
    bare = re.sub(r"[, ]+thanks$", "", bare).strip()
    if re.fullmatch(r"\d{1,4}[a-z]?", bare):
        return bare.upper()
    for pattern in (UNIT, rf"{KNOWN_STREET}\s*,?\s*{UNIT}", rf"{UNIT}(?:\s+at|,)?\s+{KNOWN_STREET}"):
        match = re.fullmatch(pattern, bare)
        if match:
            return match[1].upper()
    return None


BUZZER = re.compile(r"(?:(?:the |our |my )?(?:buzzer|intercom|doorbell)(?: label)? (?:says|reads|is labelled|is labeled|shows)|(?:el )?(?:timbre|portero) (?:dice|pone)) "
                    r"([A-Za-zÀ-ž][A-Za-zÀ-ž'’-]*(?: [A-ZÀ-Þ][A-Za-zÀ-ž'’-]*){0,2})[.!]?$", re.IGNORECASE)


RING_NAME = re.compile(r"(?:please )?(?:ring|buzz) ([^\W\d_]+(?:[ ’'-][^\W\d_]+){0,2}) "
                       r"on (?:the |our )?(?:buzzer|intercom|doorbell)[.!]?", re.I)


def pickup_note(text):
    parts = re.split(r"(?:[.,;]\s*|\s+and\s+)(?=(?:(?:the|our|my) )?(?:buzzer|intercom|doorbell)\b|(?:el )?(?:timbre|portero)\b|(?:please )?(?:ring|buzz) )", text.strip(), flags=re.I)
    unit = read_unit(parts[0])
    if not unit:
        return None
    note = f"{STREET}, Flat {unit}"
    if len(parts) == 1:
        return note
    label = (BUZZER.fullmatch(parts[1]) or RING_NAME.fullmatch(parts[1])) if len(parts) == 2 else None
    return f"{note}. Buzzer: {label[1]}" if label else None


def corrected_note(saved, text):
    if not saved or "?" in text or "¿" in text:
        return None
    old_unit, _, old_buzzer = saved.partition(". Buzzer: ")
    unit = read_unit(old_unit)
    if not unit:
        return None
    entry = re.sub(r"^(?:(?:sorry|oops|actually|correction|perd[oó]n|perdona|correcci[oó]n)[,:\s–—-]+)+", "", text.strip(), flags=re.I)
    entry = re.sub(r"^(?:it['’]s|it should be|it is|es (?:el|la)|deber[ií]a ser (?:el|la))\s+", "", entry, flags=re.I)
    entry = re.sub(rf",?\s+(?:not|no) (?:flat |piso )?{re.escape(unit)}[.!]?$", "", entry, flags=re.I)
    candidate = pickup_note(entry)
    if candidate:
        return candidate + (f". Buzzer: {old_buzzer}" if old_buzzer and ". Buzzer: " not in candidate else "")
    entry = re.sub(r"\bshould (?:say|read)\b", "says", entry, flags=re.I)
    entry = re.sub(r"\bdebe (?:decir|poner)\b", "dice", entry, flags=re.I)
    label = BUZZER.fullmatch(entry)
    if label and not re.search(r"\b(?:or|not|maybe|o|no|quiz[aá]s)\b", label[1], re.I):
        return f"{old_unit}. Buzzer: {label[1]}"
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
        self.base_note = None
        self.state = "ASK_UNIT"
        self.support_task = None

    def result(self, body, meaning, action, calls=(), used_model=False, suggestions=()):
        return {"state": self.state, "body": body, "meaning": meaning, "action": action,
                "used_model": used_model, "calls": list(calls), "offer": {},
                "suggestions": suggestions, "before": True, "saved_note": self.visit.saved_directions}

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
        if self.state == "REVIEW":
            return self.result("Support is checking this visit. The original address is still on the booking.",
                               "This address check has ended.", "Keep the existing visit.")
        if self.state == "DONE" and confirms_note(text):
            return self.result("Dispatch already has the approved note.", "No new directions were supplied.", "Keep the existing note.")
        if self.pending and TIME_QUESTION.fullmatch(normalized(text).rstrip("?")):
            return self.result(f"Your pickup time stays the same. Shall I send “{self.pending}” to the driver?",
                               "The shopper asked about the time.", "Wait for approval before sending the note.",
                               suggestions=[["Yes, save it", "Yes, save it"]])
        if self.pending and confirms_note(text):
            record = self.dispatch.inspect()
            if record["dispatched"] or record["booking"] != self.visit.booking_ref or record["flat"] != self.base_note:
                self.pending = None
                self.state = "REVIEW"
                self.support_task = {"booking": self.visit.booking_ref, "reason": "Verify the latest stop before amending directions"}
                return self.result("The stop has changed. Support will check with dispatch before changing your directions.",
                                   "Dispatch has a different stop or note.", "Keep the last confirmed directions.",
                                   [{"tool": "carrier.get_stop", "result": record}, {"tool": "support.handoff", "result": self.support_task}])
            candidate = replace(self.visit, directions=self.pending, request_sent=False, receipt_ref=None,
                                saved_directions=None, update_due=False)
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
        saved = self.visit.saved_directions
        note = corrected_note(saved, text) or pickup_note(text)
        if note:
            if not self.pending:
                self.base_note = saved or self.dispatch.inspect()["flat"]
            self.pending = note
            self.state = "CONFIRM_UNIT"
            prompt = (f"Dispatch still has “{saved}”. Shall I replace it with “{note}”?" if saved else
                      f"Shall I send “{note}” to the driver for today’s pickup?")
            return self.result(prompt,
                               "The shopper supplied directions for the booked building.", "Check the full address with the shopper.",
                               suggestions=[["Yes, save it", "Yes, save it"]])
        explicit = read_intent(text)
        different_street = any(not re.fullmatch(KNOWN_STREET, match[0], re.I)
                               for match in STREET_ADDRESS.finditer(text))
        reading = explicit
        if not different_street and (explicit == "unknown" or explicit in VISIT_QUESTIONS):
            suggested = self.reader.read(text)
            if explicit == "unknown" or has_conflicting_report(text, suggested, self.reader):
                reading = suggested
        if different_street or reading == "address_change":
            self.pending = None
            self.support_task = {"booking": self.visit.booking_ref, "reason": "Verify new collection address"}
            self.state = "REVIEW"
            return self.result("It sounds like the street address may have changed. I’ve flagged the booking for Support to check with the carrier. The original address still stands.",
                               "The shopper may have moved to another address.",
                               "Hold the amendment. Support must verify the new stop.", used_model=reading != explicit,
                               calls=[{"tool": "support.handoff", "result": self.support_task}])
        if reading in VISIT_QUESTIONS:
            record = self.dispatch.inspect()
            spanish = bool(SPANISH.search(text))
            if reading == "unattended_pickup":
                english, translated = MESSAGES["Unattended pickup"]
                advice = translated if spanish else english
            elif spanish:
                advice = "La recogida de hoy sigue programada. Procura que haya alguien en casa durante la franja. No tengo una hora más precisa."
            else:
                advice = "Today’s pickup is still scheduled. Please have someone there during the booked window. I don’t have an exact arrival time."
            if self.pending:
                prompt = f"¿Envío «{self.pending}» al conductor?" if spanish else f"Shall I send “{self.pending}” to the driver?"
                suggestions = [["Sí, guárdalo", "Sí, guárdalo"]] if spanish else [["Yes, save it", "Yes, save it"]]
            else:
                prompt = ("" if saved else "¿A qué piso deben llamar?" if spanish else "Which flat should the driver ring?")
                suggestions = []
            return self.result(advice + " " + prompt, "The shopper has a question about the booked visit.",
                               "Check the existing stop and keep the address check open.",
                               calls=[{"tool": "carrier.get_stop", "result": record}],
                               used_model=reading != explicit, suggestions=suggestions)
        self.pending = None
        if saved:
            self.state = "DONE"
            return self.result(f"Dispatch still has “{saved}”. To correct it, send the new flat number or the name on the buzzer.",
                               "There is no approved change to the directions.", "Keep the last confirmed note.")
        self.state = "ASK_UNIT"
        return self.result(f"Is {STREET} still the right building? If so, send just the flat number, for example 4B. If you’ve moved, tell me.",
                           "The correct pickup address is still unclear.", "Leave the booking unchanged.",
                           suggestions=[["Flat 4B", "Flat 4B"]])
