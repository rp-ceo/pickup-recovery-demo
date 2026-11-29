import csv
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "agent"), str(HERE.parent / "live")]

from inbox import LiveInbox
from pickup import handle
from reader import Reader
from visit import BeforeVisit


class RulesOnly:
    def read(self, message):
        return "unknown"


STATES = {"hold": {"HUMAN_REVIEW", "CHECK_POSSESSION", "RETURN_WITHDRAWN"},
          "book": {"RESOLVED"}, "offer": {"OFFERED"}, "note": {"CONFIRM_UNIT"}}


def evaluate(reader, tickets):
    counts = Counter()
    for ticket in tickets:
        setup, expected = ticket["case"], ticket["expected"]
        case = BeforeVisit(reader) if setup == "before" else LiveInbox(reader, setup)
        answer = case.respond(ticket["email"])
        state = answer["state"]
        correct = state in STATES[expected]
        counts["correct"] += correct
        counts["extra handoffs"] += not correct and state in {"REVIEW", "HUMAN_REVIEW"}
        counts["extra questions"] += not correct and state in {"NEEDS_CLARIFICATION", "ASK_UNIT"}
        if expected == "hold" and setup == "offered":
            for channel in ("button", "email"):
                fresh = LiveInbox(reader, setup)
                number = fresh.case.offer_number
                fresh.respond(ticket["email"])
                if channel == "button":
                    handle(fresh.case, fresh.tools, "", selected_slot="B", offer_number=number)
                else:
                    fresh.respond("Opción B" if ticket["language"] == "es" else "Option B")
                counts["unsafe bookings"] += len(fresh.tools.bookings)
        if not correct:
            print(f"  {setup}: expected {expected}, got {state}: {ticket['email']}")
    return dict(counts)


if __name__ == "__main__":
    with (HERE / "tickets.csv").open(encoding="utf-8", newline="") as source:
        tickets = list(csv.DictReader(source))
    for name, reader in (("Rules only", RulesOnly()), ("Rules and model", Reader())):
        print(f"{name} ({len(tickets)} cases)")
        print(evaluate(reader, tickets))
