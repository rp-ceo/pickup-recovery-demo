from dataclasses import asdict, dataclass, replace


@dataclass(frozen=True)
class Visit:
    stage: str
    required_detail: str = ""
    detail_on_file: bool = False
    request_sent: bool = False
    detail_disputed: bool = False


@dataclass(frozen=True)
class Decision:
    action: str
    title: str
    note: str


def check_visit(visit):
    if visit.stage == "collected":
        return Decision("close", "Collection recorded", "The carrier supplied a collection scan. No further pickup is due.")
    if visit.stage == "route_exception":
        return Decision("carrier_ops", "Ask if the driver can still come today",
                        "Support contacts the carrier and tells the shopper when to expect an update. A new arrival time needs confirmation from the carrier.")
    if visit.stage == "confirmed_miss":
        return Decision("recover", "Look for another pickup time",
                        "The agent checks which replacement times the shop covers before offering them to the shopper.")
    if visit.stage == "dispatched":
        if visit.required_detail and not visit.detail_on_file:
            return Decision("carrier_ops", "Check whether the driver can use new directions",
                            "Support asks the carrier if it can still pass the entrance details to the driver for this visit.")
        return Decision("wait", "Keep the scheduled visit", "The driver has left. Wait for a carrier update.")
    if visit.stage != "scheduled":
        return Decision("check_status", "Verify the carrier status",
                        "Support checks the unfamiliar status before changing the visit or messaging the shopper.")
    if not visit.required_detail or visit.detail_on_file:
        return Decision("wait", "Keep the original pickup time", "The pickup instructions are complete. The shopper can keep the parcel ready for the original time.")
    if visit.detail_disputed:
        return Decision("verify_address", "Check which directions the driver needs",
                        "Support checks the address with the shop. The original pickup stays scheduled.")
    if visit.request_sent:
        return Decision("await_detail", "Give the shopper time to reply",
                        "The agent has already asked once. The pickup stays scheduled while it waits.")
    return Decision("ask", "Ask the shopper for directions",
                    f"“We're coming to collect your return. Could you add {visit.required_detail} to your pickup instructions?”")


STAGES = {
    "scheduled": "Pickup booked. The driver has not left yet.", "dispatched": "The driver has left.",
    "route_exception": "The carrier reports a delay on the driver's route.", "confirmed_miss": "The carrier confirms the driver missed the visit.",
    "collected": "Collection scan received",
}
SCENARIOS = {
    "entrance": ("The driver needs the right entrance", Visit("scheduled", "the building entrance")),
    "complete": ("The address is complete", Visit("scheduled", "the building entrance", True)),
    "house": ("No apartment detail required", Visit("scheduled")),
    "dispatched": ("Driver has already left", Visit("dispatched", "the building entrance")),
    "route": ("The driver's route is delayed", Visit("route_exception")),
    "missed": ("The driver missed the visit", Visit("confirmed_miss")),
    "scan": ("Parcel already collected", Visit("collected")),
}


def example(name):
    label, visit = SCENARIOS[name]
    if visit.required_detail:
        address = ("Supplied" if visit.detail_on_file else "Flagged by merchant") + " · " + visit.required_detail
    else:
        address = "No missing detail flagged"
    decision = check_visit(visit)
    result = {"label": label, "stage": STAGES[visit.stage], "address": address, "decision": asdict(decision)}
    if decision.action == "ask":
        requested = replace(visit, request_sent=True)
        result["updated_address"] = "Supplied by shopper · Entrance B"
        result["followup"] = {
            "pending": asdict(check_visit(requested)),
            "updated": asdict(check_visit(replace(requested, detail_on_file=True))),
            "disputed": asdict(check_visit(replace(requested, detail_disputed=True))),
            "left": asdict(check_visit(replace(requested, stage="dispatched"))),
        }
    return result
