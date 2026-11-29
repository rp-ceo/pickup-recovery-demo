"""Classify a shopper message using quantized Model2Vec embeddings."""
import math
import re
import struct
import unicodedata
from pathlib import Path

from intent import VISIT_QUESTIONS

REVIEW_TOPICS = {"address_change", "already_collected", "courier_en_route", "parcel_unavailable",
                 "partial_collection", "return_mismatch", "repeat_miss", "visit_dispute", "withdraw_return"}

EXAMPLES = {
    "pickup": (
        "I waited indoors all afternoon and nobody turned up.",
        "The parcel is still by my front door after the collection window.",
        "The driver missed my return collection.",
        "My box is still here and the appointment has passed.",
        "I was home waiting with the package all day. It is still sitting beside me.",
    ),
    "address_change": (
        "That buzzer belongs to my previous flat.",
        "Please send the driver to a different building.",
        "The apartment and entry code on file are out of date.",
        "I have moved house since the return was arranged.",
        "That is where I used to live.",
        "Dispatch still has my old home address.",
        "The courier visited my former apartment.",
        "That's the entrance from the place I used to rent.",
        "The apartment number is for my last place, from before I moved.",
        "The label shows the bell of my previous flat.",
        "If the driver goes to the place I left, nobody will answer.",
    ),
    "already_collected": (
        "I handed the box to the driver earlier today.",
        "My parcel is already at the drop-off shop.",
        "The courier came back and took the package.",
    ),
    "return_mismatch": (
        "This collection is linked to the wrong purchase. I meant my other return.",
        "The label in this email belongs to an entirely different item.",
        "He mezclado los pedidos. La devolución de este correo es la otra.",
    ),
    "partial_collection": (
        "One carton went with the courier. I've still got the other one here.",
        "Only half the boxes were picked up at the door.",
        "Se llevó una caja y la otra se quedó en casa.",
    ),
    "label_requirements": (
        "Will the driver accept the barcode on my screen instead of a paper shipping label?",
        "I can show the return code but I have no way to print the paperwork.",
    ),
    "arrival_text": (
        "Please have the driver send me an SMS from outside. I won’t hear a knock.",
        "Could dispatch message my mobile when they're at the entrance?",
    ),
    "slot_choice": (
        "Thursday works for me.",
        "Wed is fine.",
        "I can do Thu.",
        "Please book Wednesday morning.",
        "Yes, the second time you offered is good.",
        "I'll take the earlier slot.",
    ),
    "time_question": (
        "What time will the driver arrive?",
        "Which collection window starts earlier?",
        "Could you show me the available times?",
    ),
    "visit_status": (
        "Can I head to work or do I need to wait for the driver?",
        "Is it all right for me to leave the house for a bit?",
        "Are they still coming to my door today?",
        "How much longer am I supposed to sit around here?",
        "I'm stuck indoors and I have errands to run. Is anybody still on the way?",
        "Any ETA for the person coming to pick this up?",
    ),
    "unattended_pickup": (
        "Could I put the parcel by the door for the driver to take?",
        "Can the concierge hand it over for me while I'm out?",
        "Is it okay to leave the box on the porch for collection?",
    ),
    "visit_dispute": (
        "According to the courier I wasn't there, but I was working at home.",
        "The courier says I missed them. I didn't hear anyone at my door.",
        "The tracking page says nobody was home. I was waiting inside.",
        "My doorbell never rang but the driver marked the visit as attempted.",
    ),
    "repeat_miss": (
        "This is the second time nobody has come.",
        "Both collections were missed.",
        "The courier has let me down twice now.",
    ),
    "courier_en_route": (
        "The driver says she is still on her way.",
        "The courier called and will be here shortly.",
    ),
    "money": (
        "I want to be paid back for taking a day off.",
        "Will you charge me for the next visit?",
        "I want compensation for the failed collection.",
    ),
    "withdraw_return": (
        "I've decided to keep the item.",
        "I don't want to return this anymore.",
    ),
    "parcel_unavailable": (
        "I lost the box.",
        "The item I wanted to send back was stolen.",
    ),
    "human": (
        "Please put me through to a person.",
        "I need to talk to a support representative.",
    ),
    "other": (
        "Where is my order delivery?",
        "I would like a different size.",
        "Tell me a joke.",
        "What is the weather forecast?",
    ),
    "unknown": (
        "Okay.",
        "Yes.",
        "Can you help me with this?",
        "Thanks for getting back to me.",
    ),
}


def sentences(text):
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+|\n+", text) if part.strip()]


def has_conflicting_report(text, topic, reader):
    if topic not in REVIEW_TOPICS:
        return False
    parts = sentences(text)
    return len(parts) > 1 and any(not part.endswith("?") and reader.read(part) == topic for part in parts)


def unit(vector):
    length = math.sqrt(sum(x * x for x in vector))
    return [x / length for x in vector] if length else vector


class Reader:
    def __init__(self, directory=None):
        root = Path(directory) if directory else Path(__file__).with_name("model")
        words = (root / "vocab.txt").read_text(encoding="utf-8").splitlines()
        self.vocab = {word: i for i, word in enumerate(words)}
        self.table = (root / "vectors.bin").read_bytes()
        rows, width = struct.unpack_from("<II", self.table)
        self.row = struct.Struct(f"<f{width}b")
        self.width = width
        if rows != len(self.vocab) or len(self.table) != 8 + rows * self.row.size:
            raise ValueError("Incomplete model download")
        self.examples = [(label, self.encode(phrase)) for label, phrases in EXAMPLES.items() for phrase in phrases]

    def pieces(self, word):
        parts = []
        start = 0
        while start < len(word):
            for end in range(len(word), start, -1):
                part = word[start:end] if not start else "##" + word[start:end]
                if part in self.vocab:
                    parts.append(self.vocab[part])
                    start = end
                    break
            else:
                return []
        return parts

    def encode(self, text):
        normalized = unicodedata.normalize("NFD", text.lower().replace("’", "'"))
        normalized = "".join(c for c in normalized if unicodedata.category(c) != "Mn")
        vector = [0.0] * self.width
        for word in re.findall(r"[^\W_]+|[^\w\s]|_", normalized):
            if len(word) > 100:
                continue
            for token in self.pieces(word):
                scale, *values = self.row.unpack_from(self.table, 8 + self.row.size * token)
                for i, value in enumerate(values):
                    vector[i] += scale * value
        return unit(vector)

    def match(self, text):
        vector = self.encode(text)
        scores = {}
        for label, example in self.examples:
            similarity = sum(a * b for a, b in zip(vector, example))
            scores[label] = max(scores.get(label, -1), similarity)
        first, second = sorted(scores, key=scores.get, reverse=True)[:2]
        candidate = first if scores[first] >= 0.47 else "unknown"
        reading = candidate if scores[first] - scores[second] >= 0.055 else "unknown"
        return candidate, reading

    def read(self, text):
        candidate, whole = self.match(text)
        parts = sentences(text)
        if not 2 <= len(parts) <= 6 or whole not in VISIT_QUESTIONS | {"unknown", "pickup"}:
            return whole
        topics = set()
        for part in parts:
            _, topic = self.match(part)
            if topic == "unknown":
                continue
            if topic in REVIEW_TOPICS and not part.endswith("?"):
                return topic
            topics.add(topic)
        if whole == "unknown" and len(topics) == 1:
            topic = topics.pop()
            if topic in VISIT_QUESTIONS or topic == candidate == "pickup":
                return topic
        return whole
