import re
from dataclasses import replace

from intent import VISIT_QUESTIONS, explicit_intent, read_intent, unclear_custody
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


def normalize_floor(text):
    return re.sub(r"\b(\d{1,4})\s*[º°ª]\s*([a-z])\b", r"\1\2", text, flags=re.I)


def read_unit(text):
    bare = normalize_floor(normalized(text))
    floor = re.fullmatch(r"piso (\d{1,4})\s*,?\s*puerta ([a-z])", bare)
    if floor:
        return floor[1] + floor[2].upper()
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
    entry = normalize_floor(text.strip())
    entry = re.sub(r"^(?:(?:sorry|oops|actually|en realidad|correction|perd[oó]n|perdona|correcci[oó]n)[,:\s–—-]+)+", "", entry, flags=re.I)
    entry = re.sub(r"^(?:it['’]s|it should be|it is|es (?:el|la)|deber[ií]a ser (?:el|la))\s+", "", entry, flags=re.I)
    entry = re.sub(rf",?\s+(?:not|no) (?:(?:el|la) )?(?:flat |piso )?{re.escape(unit)}[.!]?$", "", entry, flags=re.I)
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


INTERCOM_FAULT = re.compile(r"\b(?:buzzer|intercom|doorbell|timbre|portero)\b.{0,22}\b(?:broken|out of order|doesn.t work|not working|roto|estropeado|no funciona)\b")
CALL_ON_ARRIVAL = re.compile(r"\b(?:call|phone|ring) (?:me|us)\b|\b(?:llamadme|llamame|llamarme|llamarnos)\b")
NO_CALL = re.compile(r"\b(?:do not|don.t|never|please don.t) (?:call|phone|ring) (?:me|us)\b|\bno (?:me |nos )?llam(?:e[sn]?|ei?s|ar)\b")
CUSTODY_REVIEW = {"already_collected", "partial_collection", "return_mismatch", "parcel_unavailable"}


class BeforeVisit:
    def __init__(self, reader, dispatch=None):
        self.reader = reader
        self.dispatch = dispatch or Dispatch()
        self.visit = Visit("scheduled", "the flat number", booking_ref=self.dispatch.booking)
        self.pending = None
        self.base_note = None
        self.state = "ASK_UNIT"
        self.support_task = None
        self.spanish = False
        self.access_request = ""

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
        words = plain_spanish(text)
        if SPANISH.search(text) or re.search(r"\b(?:piso|puerta|timbre|en realidad|guardalo)\b", words):
            self.spanish = True
        es = self.spanish
        approval = [["Sí, guárdalo", "Sí, guárdalo"]] if es else [["Yes, save it", "Yes, save it"]]
        if self.state == "REVIEW":
            return self.result("Soporte está comprobando el caso. La visita aún podría realizarse." if es else
                               "Support is checking this case. The original visit may still go ahead.",
                               "This visit is under review.", "Keep the existing visit.")
        signal = explicit_intent(text)
        if signal in CUSTODY_REVIEW or signal in {"cancel", "withdraw_return", "human"} or unclear_custody(text):
            reason = ("Check the parcel and whether the visit is still needed" if signal in CUSTODY_REVIEW or unclear_custody(text)
                      else "Confirm the shopper's request before changing the visit")
            self.pending = None
            self.state = "REVIEW"
            self.support_task = {"booking": self.visit.booking_ref, "reason": reason}
            body = ("Soporte comprobará con el transportista si aún hace falta la visita. Sigue programada hasta que confirme el cambio." if es else
                    "Support will check with the carrier whether this visit is still needed. It remains scheduled until the carrier confirms a change.")
            return self.result(body, reason, "Check the booked stop with dispatch.",
                               [{"tool": "carrier.get_stop", "result": self.dispatch.inspect()},
                                {"tool": "support.handoff", "result": self.support_task}])
        if self.state == "DONE" and confirms_note(text):
            return self.result("El transportista ya tiene la nota aprobada." if es else "Dispatch already has the approved note.",
                               "No new directions were supplied.", "Keep the existing note.")
        if self.pending and TIME_QUESTION.fullmatch(normalized(text).rstrip("?")):
            return self.result(f"La hora de recogida sigue igual. ¿Envío «{self.pending}» al conductor?" if es else f"Your pickup time stays the same. Shall I send “{self.pending}” to the driver?",
                               "The shopper asked about the time.", "Wait for approval before sending the note.",
                               suggestions=approval)
        if self.pending and confirms_note(text):
            record = self.dispatch.inspect()
            if record["dispatched"] or record["booking"] != self.visit.booking_ref or record["flat"] != self.base_note:
                self.pending = None
                self.state = "REVIEW"
                self.support_task = {"booking": self.visit.booking_ref, "reason": "Verify the latest stop before amending directions"}
                return self.result("La visita ha cambiado. Soporte comprobará las indicaciones antes de modificarlas." if es else "The stop has changed. Support will check with dispatch before changing your directions.",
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
            reply = decision.reply
            if es:
                reply = (f"El transportista ha confirmado esta nota para la visita: «{receipt['note']}»." if self.state == "DONE"
                         else "Soporte comprobará si el transportista ha recibido la nota.")
            return self.result(reply, "The shopper approved the exact pickup note.",
                               "Keep the same visit. Dispatch saved the note." if self.state == "DONE" else
                               "Ask Support to verify the carrier’s receipt.",
                               calls)
        saved = self.visit.saved_directions
        different_street = any(not re.fullmatch(KNOWN_STREET, match[0], re.I)
                               for match in STREET_ADDRESS.finditer(text))
        access = INTERCOM_FAULT.search(words)
        note_text = text
        call = CALL_ON_ARRIVAL.search(words)
        no_call = NO_CALL.search(words)
        if no_call:
            self.access_request = self.access_request.replace("Phone on arrival if possible.", "").strip()
        if access and "Intercom out of order." not in self.access_request:
            self.access_request = ("Intercom out of order. " + self.access_request).strip()
        if call and not no_call and "Phone on arrival" not in self.access_request:
            self.access_request = (self.access_request + " Phone on arrival if possible.").strip()
        if access or call or no_call:
            note_text = re.split(r"[.;!]", text, maxsplit=1)[0]
        old_note = (self.pending or saved or "").split(" | ", 1)[0]
        note = corrected_note(old_note, note_text) or pickup_note(note_text)
        if not note and (access or call or no_call) and old_note:
            note = old_note
        if note and self.access_request:
            note += " | " + self.access_request
        if note and not different_street and signal != "address_change":
            if not self.pending:
                self.base_note = saved or self.dispatch.inspect()["flat"]
            self.pending = note
            self.state = "CONFIRM_UNIT"
            prompt = (f"Dispatch still has “{saved}”. Shall I replace it with “{note}”?" if saved else
                      f"Shall I send “{note}” to the driver for today’s pickup?")
            if es:
                prompt = (f"El transportista aún tiene «{saved}». ¿Lo cambio por «{note}»?" if saved else
                          f"¿Envío esta nota al conductor para la recogida de hoy: «{note}»?")
            return self.result(prompt,
                               "The shopper supplied directions for the booked building.", "Check the full address with the shopper.",
                               suggestions=approval)
        explicit = read_intent(text)
        reading = explicit
        if not different_street and not access and not (call or no_call) and (explicit == "unknown" or explicit in VISIT_QUESTIONS):
            suggested = self.reader.read(text)
            if explicit == "unknown" or has_conflicting_report(text, suggested, self.reader):
                reading = suggested
        if different_street or reading == "address_change":
            self.pending = None
            self.support_task = {"booking": self.visit.booking_ref, "reason": "Verify new collection address"}
            self.state = "REVIEW"
            return self.result("Soporte comprobará la nueva dirección con el transportista. Por ahora, la visita sigue en la dirección original." if es else "It sounds like the street address may have changed. I’ve flagged the booking for Support to check with the carrier. The original address still stands.",
                               "The shopper may have moved to another address.",
                               "Hold the amendment. Support must verify the new stop.", used_model=reading != explicit,
                               calls=[{"tool": "support.handoff", "result": self.support_task}])
        if access or call or no_call:
            self.state = "ASK_UNIT"
            self.pending = None
            return self.result("Puedo pasar tus indicaciones al conductor. ¿Cuál es el piso y la puerta?" if es else
                               "I can pass those directions to dispatch. Which flat should the driver visit?",
                               self.access_request, "Wait for the flat number and approval before sending the note.")
        if reading in VISIT_QUESTIONS:
            record = self.dispatch.inspect()
            spanish = es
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
            return self.result(f"El transportista aún tiene «{saved}». ¿Qué piso o nombre del timbre debo cambiar?" if es else f"Dispatch still has “{saved}”. To correct it, send the new flat number or the name on the buzzer.",
                               "There is no approved change to the directions.", "Keep the last confirmed note.")
        self.state = "ASK_UNIT"
        return self.result(f"¿Sigue siendo {STREET} el edificio correcto? Indica el piso y la puerta." if es else f"Is {STREET} still the right building? If so, send just the flat number, for example 4B. If you’ve moved, tell me.",
                           "The correct pickup address is still unclear.", "Leave the booking unchanged.",
                           suggestions=[["Flat 4B", "Flat 4B"]])
