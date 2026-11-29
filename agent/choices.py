"""Read a shopper's reply against the windows actually shown on their return."""
import re
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache

from messages import plain_spanish, window_label

WEEKDAY = r"(?:mon(?:day)?|tue(?:sday)?|wed(?:nesday)?|thu(?:rsday)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?)"
DAY = re.compile(rf"\b{WEEKDAY}\b")
QUESTION_MARK = re.compile(r"[?¿？]")
TRANSLATIONS = {
    "lunes": "monday", "martes": "tuesday", "miercoles": "wednesday", "jueves": "thursday",
    "viernes": "friday", "sabado": "saturday", "domingo": "sunday", "opcion": "option", "gracias": "thanks",
    "tues": "tue", "weds": "wed", "thur": "thu", "thurs": "thu",
    "wrks": "works", "thx": "thanks", "perfecto": "perfect", "vale": "okay", "pls": "please", "plz": "please",
}
COURTESY = re.compile(r"^(?:(?:thank you|thanks|yes|yep|sure|fine|great|perfect|ok(?:ay)?|genial|de acuerdo) )+")
THANKS = re.compile(
    r"(?:thanks|thank you)(?: (?:very much|so much|a lot|a ton|for (?:sorting|working) (?:this|that|it) out|for sorting that|for your help|"
    r"por (?:la|tu|su) ayuda))?|"
    r"cheers(?: mate)?|that(?:\'s| is) (?:brilliant|great|perfect)|that helps|all sorted(?: now)?|todo claro|mil thanks|"
    r"ok(?:ay)?|got it|understood|entendido|great|perfect|see you then|nos vemos entonces")
SEE_YOU = re.compile(rf"(?:(?:great|perfect|thanks|thank you|ok(?:ay)?) )?see you (?:on )?({WEEKDAY})")
SCHEDULE = r"(?:pickup|collection|appointment|booking)"
DETAILS = re.compile(
    rf"(?:what(?:'s| is) (?:my|the) (?:booking|pickup|collection|confirmation) (?:reference|number|code)|"
    rf"(?:do you know|could you confirm|can you confirm) the (?:time|day|date) (?:of|for) (?:my|the) {SCHEDULE}|"
    r"(?:what time|when) (?:are they coming|will (?:the (?:driver|courier)|they) (?:arrive|come))|"
    rf"(?:what (?:time|day)|when) (?:is|was) (?:my|the) {SCHEDULE}(?: (?:scheduled|booked)(?: for)?)?|"
    rf"is (?:my|the) (?:(?:{WEEKDAY}) )?{SCHEDULE} (?:still )?(?:booked|confirmed)|"
    r"(?:a que hora|cuando) (?:es|esta (?:prevista|programada|confirmada)) (?:mi|la) recogida|"
    r"(?:cual es|me recuerdas) (?:mi|la|el) (?:numero de reserva|referencia(?: de (?:mi|la) reserva)?)|"
    r"esta confirmada (?:mi|la) (?:reserva|recogida))(?: again| please)?")
BOOKING_FIELD = re.compile(r"\b(?:time|day|date|window|reference|number|code|slot|appointment|booking|visit|"
                          r"pickup|collection|recogida|hora|referencia|codigo|reserva|fecha|franja)\b")
READ_QUESTION = re.compile(r"^(?:what|when|which|is|could you (?:remind|tell)|can you (?:remind|tell)|"
                           r"me puedes (?:recordar|decir)|puedes (?:recordarme|decirme)|cuando|a que hora|cual)\b")
SECOND_REQUEST = re.compile(r"\b(?:but|if|instead|actually|unless|also|and|or|except|missed|never|wasn.t|"
                            r"didn.t|not|no|why|change|move|reschedule|cancel|new|different|other|fee|charge|"
                            r"pero|aunque|ademas|cambiar|mover|cancelar|otra|otro|sino|y|si)\b")
OFFER_QUESTION = re.compile(r"^(?:what|which|how|when|is|are|can|could|would|does|"
                            r"cuando|como|que|cual|puedo|podemos|esta disponible)\b")
EARLIEST = re.compile(r"\b(?:earlier|earliest|soonest|comes first|starts first|happens first|primero|mas temprano)\b")
EARLIEST_END = re.compile(r"\b(?:ends?|finishes?) (?:first|earliest|soonest)\b")
DECLINE = re.compile(r"(?:(?:the |el )?(" + WEEKDAY + r")(?:'s no good| (?:doesn't work|does not work|won't work|"
                     r"isn't good|is no good|no me (?:va|viene) bien))(?: for me)?|"
                     r"(?:i can.t (?:do|make)|no puedo el) (" + WEEKDAY + r"))")
EITHER = re.compile(r"(?:(?:either )?" + WEEKDAY + r" or " + WEEKDAY + r" (?:is (?:fine|good)|works)(?: for me)?|"
                    r"i can do either " + WEEKDAY + r" or " + WEEKDAY + r")")
SHOPPING_FEEDBACK = re.compile(r"(?:but )?(?:(?:this|that)(?: is|'s) the last time i "
                               r"(?:order|shop|buy) (?:from|with) you|i(?:'ll| will) never "
                               r"(?:order|shop|buy) (?:from|with) you again)[.! ]*", re.I)
DISPUTED_BOOKING = re.compile(
    r"\b(?:not my (?:booking|visit)|(?:isn't|is not) (?:mine|my (?:booking|pickup|visit))|"
    r"(?:nobody|no one) asked (?:me|us) to (?:agree|approve|authori[sz]e|accept)|"
    r"never (?:chose|agreed|approved|authori[sz]ed|accepted|requested)|"
    r"(?:appointment|visit|booking) belongs to someone else|"
    r"(?:didn't|did not|never) (?:choose|agree|approve|authori[sz]e|accept|request)|"
    r"(?:don't|do not|didn't|did not) consent|sin mi (?:permiso|consentimiento)|no (?:elegi|acepte|autorice|es mi reserva))\b")
TIME_LIMIT = re.compile(r"\b(?:if|only|unless|si|solo)\b.*\b(?:after|before|from|until|despues|antes|a partir)\b"
                        r"|\b(?:only after|only before|solo desde|solo antes)\b")
EXACT_TIME = re.compile(r"\b(?:after|before|from|until|at|by|guarantee|despues de|antes de) (?:about )?"
                        r"(?:noon|midnight|midday|\d{1,2}(?::\d\d)?(?:\s*[ap]m)?)\b|\b\d{1,2}(?::\d\d)?\s*[ap]m (?:sharp|exactly)\b")
ADDRESS_OK = re.compile(r"(?:i|we) (?:haven't|have not) moved|(?:my|the|our) (?:pickup )?address is (?:still )?(?:correct|the same)")
OFFER_COST = re.compile(r"(?:do|will|would) (?:either of |any of )?(?:these|those|the) (?:slots|options|times|windows)"
                        r" cost (?:me |us )?(?:anything|extra)|are (?:these|those|the) (?:slots|options|times|windows) free")
VISIT_COUNT = re.compile(r"how many (?:missed (?:visits|pickups|collections)|(?:visits|pickups|collections) (?:were|have been) missed)"
                         r"(?: (?:are|were) (?:there|recorded))?|did the (?:courier|driver) miss (?:one|two|three|[0-9]+)"
                         r" (?:pickups|collections|visits)(?: or was it (?:only|just) (?:one|two|[0-9]+))?")
OFFER_STATUS = re.compile(rf"is (?:{WEEKDAY}|(?:option|slot) [ab]) (?:already )?(?:booked|confirmed)"
                          r"(?: or (?:is it |is that )?(?:just |still )?an? (?:option|offer))?")
PAUSE = re.compile(r"(?:(?:please )?(?:hold off|wait)(?: for now| for a moment| until (?:i|we) confirm)?|"
                  r"(?:please )?(?:do not|don't) book (?:anything|it)(?: yet| for now))")
UNCERTAIN_DAY = re.compile(rf"{WEEKDAY} (?:might|may|could) work(?: for me)?")
EXCLUDE_DAY = re.compile(rf"(?:just to be clear )?(?:not|(?:do not|don't) book|i (?:can't|cannot|can not) (?:do|make)) "
                         rf"(?:on )?({WEEKDAY})(?: (morning|afternoon|evening))?")
ASK_ALTERNATIVE = re.compile(r"(?:what (?:else|other (?:times|slots|windows)) (?:is available|do you have)|"
                             r"(?:are there|do you have) (?:any )?(?:alternatives|other (?:times|slots|windows)))")
AMENDMENT = re.compile(r"\b(?:move|reschedule|switch|change|instead|later time|different (?:day|time)|"
                       r"(?:can.t|cannot|can not) (?:make|do|be home|be in)|won.t be (?:home|there)|doesn.t work|not available|"
                       r"cambiar|reprogramar|no puedo|no me va bien)\b")
WEEKDAYS = tuple("monday tuesday wednesday thursday friday saturday sunday".split())
PREFIX = re.compile(r"^(?:(?:please )?(?:book(?: me)?(?: for)?|put me down for|sign me up for)|(?:please )?reserve|(?:please )?reserva(?:me)?(?: para)?|"
                    r"please|on|i(?:'d like| would like| want)(?: to (?:choose|go with|take))?|"
                    r"i (?:prefer|choose|can do)|i(?:'ll| will) take|me (?:va|viene) bien|me encaja|para mi|prefiero|elijo) ")
SUFFIX = re.compile(r"(?: works(?: for me)?| is (?:fine|good)(?: for me)?| sounds good| (?:would suit|suits) me| (?:is|would be) perfect(?: for me)?|"
                    r" me (?:va|viene) bien| me encaja| esta bien)?(?: please| thanks| thank you)?$")
BOOK_ES = r"(?:res[eé]rva(?:d)?(?:lo|la|me|melo|mela)?|reserv(?:en|ad)(?:lo|la|me)?|ap[uú]nta(?:d)?me|confirmad(?:lo|la)?)"
ORDINALS = ("first", "second", "third", "fourth", "fifth")
CHANGE = re.compile(r"\b(?:move|reschedule|switch|change|actually|instead|"
                    r"cambia(?:r|lo|la|rlo|rla)?|mover(?:lo|la)?|pasar(?:lo|la)?|reprogramar|trasladar)\b")


def plain(message):
    text = message.casefold().replace("\u2019", "'")
    text = re.sub(r"\bsí\b", "yes", text)
    text = plain_spanish(text).replace("muchas gracias", "gracias")
    words = re.sub(r"[,!.¡?¿？！]", " ", text).split()
    normalized = " ".join(normalize_word(word) for word in words)
    return (normalized.replace("por favor", "please").replace("nos vemos el ", "see you ")
            .replace(" por la tarde", " afternoon").replace(" por la manana", " morning"))


def preference(text):
    text = re.sub(r" (?:please )?(?:book|confirm) (?:it|that(?: slot| window)?)(?: please)?$", "", text)
    text = COURTESY.sub("", text)
    text = re.sub(rf"^(?:please )?{BOOK_ES}(?: para)? ", "", text)
    text = re.sub(rf" (?:please )?{BOOK_ES}(?: please)?$", "", text)
    text = re.sub(r"\b(?:la franja|el turno) (?:del|de la|de) ", "", PREFIX.sub("", text))
    return re.sub(r"^(?:the|el|la) ", "", SUFFIX.sub("", text))


def is_acknowledgement(case, message):
    if QUESTION_MARK.search(message):
        return False
    text = plain(message)
    parts = re.split(r"[,!.¡？！]+", message)
    if text and all(THANKS.fullmatch(plain(part)) for part in parts if part.strip()):
        return True
    if THANKS.fullmatch(text):
        return True
    meeting = SEE_YOU.fullmatch(text)
    if not case.accepted_start:
        return False
    booked = datetime.fromisoformat(case.accepted_start)
    if meeting:
        return meeting[1][:3] == booked.strftime("%a").casefold()
    slot = case.accepted_slot.casefold()
    return preference(text) in {slot, "slot " + slot, "option " + slot, booked.strftime("%A").casefold(),
                                booked.strftime("%a").casefold()}


def asks_booking_details(message):
    return bool(DETAILS.fullmatch(plain(message)))


def can_read_booking(message):
    text = plain(message)
    return (bool(QUESTION_MARK.search(message)) and bool(READ_QUESTION.search(text))
            and bool(BOOKING_FIELD.search(text)) and not SECOND_REQUEST.search(text)
            and len(text.split()) <= 16 and not re.search(r"[.,;!?]\s*\S", message.strip().strip("!?. ")))


def change_after_booking(message, start):
    text = plain(message)
    weekday = datetime.fromisoformat(start).strftime("%a").casefold() if start else None
    return bool(AMENDMENT.search(text)) or any(day[:3] != weekday for day in DAY.findall(text))


def requested_day(message):
    text = plain(message)
    days = DAY.findall(text)
    if not CHANGE.search(text) or re.search(r"\b(?:don't|do not) (?:move|change|switch)|"
                                            r"\bno (?:quiero |(?:lo |la )?)?(?:cambi|mover|pasar)", text):
        return None
    if len(days) == 1:
        return days[0].capitalize()
    alternative = re.search(rf"\b({WEEKDAY}) instead\b", text)
    if alternative:
        return alternative[1].capitalize()
    destination = re.findall(rf"\b(?:to|al|para el) ({WEEKDAY})\b", text)
    return destination[0].capitalize() if len(destination) == 1 else None


def asks_about_replacement(message):
    text = plain(message)
    return bool(DAY.search(text) or re.search(r"\b(?:tomorrow|manana|(?:next|new|replacement|offered) "
                                               r"(?:date|visit|pickup|window|slot)|(?:nueva|proxima) recogida)\b", text))


@dataclass(frozen=True)
class Reply:
    discusses_offer: bool = False
    slot: str = None
    revision: int = None
    answer: str = ""
    windows: tuple = ()


def one_edit(a, b):
    shorter, longer = sorted((a, b), key=len)
    if len(longer) - len(shorter) > 1:
        return False
    i = next((i for i, (x, y) in enumerate(zip(shorter, longer)) if x != y), len(shorter))
    if len(shorter) < len(longer):
        return shorter[i:] == longer[i+1:]
    return (shorter[i+1:] == longer[i+1:] or
            (shorter[i:i+2] == longer[i:i+2][::-1] and shorter[i+2:] == longer[i+2:]))


@lru_cache(maxsize=512)
def normalize_word(word):
    if word in TRANSLATIONS or word == "thank" or len(word) < 4 or not word.isalpha():
        return TRANSLATIONS.get(word, word)
    matches = [term for term in (*WEEKDAYS, "thanks", "gracias", "morning", "afternoon", "evening") if one_edit(word, term)]
    if len(matches) == 1:
        return TRANSLATIONS.get(matches[0], matches[0])
    return word


def part_of_day(start):
    if start.hour < 12:
        return "morning"
    return "afternoon" if start.hour < 16 else "evening"


FEE_CONDITION = re.compile(rf"({WEEKDAY})(?: (morning|afternoon|evening))? (?:works?(?: for me)?|would (?:work|be fine)|is (?:fine|okay)) "
                           r"(?:only )?(?:if|as long as|provided) (?:there(?:'s| is) no (?:fee|charge)|it(?:'s| is) free|i (?:won't|don't) (?:have to )?pay)")
EXCEPT_DAY = re.compile(rf"(?:(?:can|could) (?:they|you|the driver) (?:come|collect) )?(?:any ?time|any day|any day works|anything) (?:except|but) ({WEEKDAY})")
ASK_DAY = re.compile(rf"(?:can|could) (?:i|we) (?:do|take|choose|book) ({WEEKDAY})(?: instead)?")


def read_choice(case, message):
    if not case.offered:
        return Reply()
    text = plain(message)
    parts = re.split(r"[.!;]\s+|,\s+(?=but )", message, flags=re.I)
    if len(parts) == 2 and SHOPPING_FEEDBACK.fullmatch(parts[1].strip()):
        text = plain(parts[0])
    body = re.sub(r"(?im)^\s*p\.?s[.:]\s*", "", message)
    clauses = [plain(part) for part in re.split(r"[.!;\n]+", body) if part.strip()]
    starts = case.offered_starts
    ordinal_price = re.fullmatch(
        r"(?:only |solo )?(?:the |la |el )?(first|second|primera?|segunda?)(?: one| option| window| opcion| franja)? "
        r"(?:only |solo )?(?:if (?:it(?:'s| is) free|there(?:'s| is) no (?:charge|fee))|si es gratis|si no (?:me )?cobran)", text)
    if ordinal_price:
        index = 0 if ordinal_price[1] in {"first", "primer", "primera"} else 1
        keys = list(case.offered)
        if index < len(keys):
            return Reply(True, answer="conditional_cost", windows=(keys[index],))
    price = FEE_CONDITION.fullmatch(text)
    if price:
        windows = tuple(k for k, start in starts.items() if start.strftime("%a").lower() == price[1][:3]
                        and (not price[2] or part_of_day(start) == price[2]))
        if windows:
            return Reply(True, answer="conditional_cost", windows=windows)
    except_day = EXCEPT_DAY.fullmatch(text)
    if except_day:
        return Reply(True, answer="alternatives", windows=tuple(
            k for k, start in starts.items() if start.strftime("%a").lower() != except_day[1][:3]))
    excluded = set()
    has_decline = False
    requests = []
    for clause in clauses:
        decline = EXCLUDE_DAY.fullmatch(clause)
        if decline:
            has_decline = True
            excluded.update(slot for slot, start in case.offered_starts.items()
                            if start.strftime("%a").lower() == decline[1][:3]
                            and (not decline[2] or decline[2] == part_of_day(start)))
        elif not ADDRESS_OK.fullmatch(clause):
            requests.append(clause)
    if has_decline and len(requests) == 1:
        requested = ASK_DAY.fullmatch(requests[0])
        if requested:
            windows = tuple(k for k, start in starts.items() if k not in excluded and start.strftime("%a").lower() == requested[1][:3])
            return Reply(True, answer="alternatives", windows=windows)
    if has_decline and all(ASK_ALTERNATIVE.fullmatch(q) for q in requests):
        return Reply(True, answer="alternatives", windows=tuple(slot for slot in case.offered if slot not in excluded))
    if len(requests) == 1 and (has_decline or len(requests) != len(clauses)):
        text = requests[0]
    selected = preference(text)
    question = bool(QUESTION_MARK.search(message) or OFFER_QUESTION.search(text))
    named = set(day[:3] for day in DAY.findall(text))
    mentioned = tuple(slot for slot, start in case.offered_starts.items()
                      if start.strftime("%a").casefold() in named)
    pause_clauses = [part for clause in requests for part in re.split(r"\s+but\s+", clause)]
    if any(PAUSE.fullmatch(part) for part in pause_clauses) and all(
            PAUSE.fullmatch(part) or UNCERTAIN_DAY.fullmatch(part) or DAY.fullmatch(preference(part)) for part in pause_clauses):
        return Reply(True, answer="paused")
    if question and VISIT_COUNT.fullmatch(text):
        return Reply(True, answer="attempts")
    if question and OFFER_COST.fullmatch(text):
        return Reply(True, answer="cost")
    if question and OFFER_STATUS.fullmatch(text):
        return Reply(True, answer="offered_only", windows=mentioned)
    decline = DECLINE.search(text)
    if len(named) == 1 and decline and (decline[0] == text or re.search(r"\b(?:else|other|more times|instead)\b", text)):
        return Reply(True, answer="alternatives", windows=tuple(slot for slot in case.offered if slot not in mentioned))
    if TIME_LIMIT.search(text) or EXACT_TIME.search(text):
        return Reply(True, answer="conditional", windows=mentioned)
    if question and named and not mentioned:
        return Reply(True, answer="unavailable_day")
    if question and EARLIEST_END.search(text):
        first_end = min(case.offered_ends, key=case.offered_ends.get)
        return Reply(True, answer="first_end", windows=(first_end,))
    if question and (named or EARLIEST.search(text) or re.search(r"\b(?:option|slot|window|times)s?\b", text)):
        if EARLIEST.search(text):
            earliest = min(case.offered_starts, key=case.offered_starts.get)
            return Reply(True, answer="earliest", windows=(earliest,))
        return Reply(True, answer="times", windows=mentioned)
    if not excluded and EITHER.fullmatch(text) and len(named) == 2 and mentioned:
        available_days = {case.offered_starts[slot].date() for slot in mentioned}
        if len(available_days) == len(mentioned):
            return Reply(True, min(mentioned, key=case.offered_starts.get), answer="either", windows=mentioned)
    tagged = re.fullmatch(r"(?:option |slot )?([a-z0-9]+)/(\d{1,8})", selected)
    if tagged:
        if question or excluded:
            return Reply(True)
        return Reply(True, tagged[1].upper(), int(tagged[2]))

    matches = []
    order = case.shown_slots if case.shown_slots is not None else case.offer_order or tuple(case.offered)
    selected_window = re.sub(r" (?:collection|pickup|slot|window)$", "", selected)
    for slot, start in case.offered_starts.items():
        start = start.astimezone(case.offered_ends[slot].tzinfo)
        part = part_of_day(start)
        days = (start.strftime("%a").casefold(), start.strftime("%A").casefold())
        names = {slot.casefold(), f"slot {slot}".casefold(), f"option {slot}".casefold(), *days}
        names.update(f"{day} {part}" for day in days)
        window = case.offered[slot]
        names.update(plain(label) for label in (window, window_label(window, "es")))
        long_window = f"{start:%A %d %B}, {start:%H:%M}–{case.offered_ends[slot]:%H:%M %Z}"
        names.add(plain(long_window))
        day = start.day
        suffix = "th" if 10 < day % 100 < 14 else {1: "st", 2: "nd", 3: "rd"}.get(day % 10, "th")
        names.add(f"{day}{suffix}")
        if slot in order and order.index(slot) < len(ORDINALS):
            names.update(ORDINALS[order.index(slot)] + tail for tail in ("", " one", " option", " slot", " window"))
            if case.shown_slots == (slot,):
                names.update(("that one", "the remaining one"))
        if selected in names or selected_window in names:
            matches.append(slot)
    if len(matches) == 1:
        slot = matches[0]
        if slot in excluded:
            return Reply(True, answer="conflicting_choice")
        if question:
            return Reply(True, answer="times", windows=(slot,))
        return Reply(True, slot)
    return Reply(bool(matches), answer="clarify_question" if question and not matches else "")
