from dataclasses import asdict, dataclass, replace


@dataclass(frozen=True)
class Visit:
    stage: str
    required_detail: str = ""
    detail_on_file: bool = False
    request_sent: bool = False
    detail_disputed: bool = False
    issue: str = ""
    chosen_window: str = ""
    carrier_window: str = ""
    original_released: bool = False
    update_due: bool = False


@dataclass(frozen=True)
class Decision:
    action: str
    title: str
    note: str
    reply: str = ""


def check_visit(visit):
    if visit.stage == "collected":
        return Decision("close", "Record the collection", "A carrier scan confirms that the parcel changed hands.")
    if visit.stage == "confirmed_miss":
        return Decision("recover", "Open missed-pickup recovery", "The carrier confirmed it could not make the visit.",
                        "The carrier confirmed it won’t reach you today. You can stop waiting. I’ll check replacement times.")
    if visit.stage in ("route_exception", "booking_unknown"):
        if visit.update_due:
            return Decision("handoff", "Send the promised update and pass the inquiry to Support",
                            "The original inquiry is still open. Support follows up on the same reference.",
                            "I still don’t have an answer from the carrier. Support is following up on your original pickup and will update you by noon today.")
        if visit.stage == "route_exception":
            return Decision("carrier_ops", "Ask the carrier if the driver can still come",
                            "A road closure can delay a route. Only the carrier can confirm whether it can reach this address.",
                            "A road closure is delaying your driver. I’ve asked whether they can still come today. I’ll update you by 11:30, even if I’m still waiting.")
        return Decision("check_status", "Check the original request with the carrier",
                        "A shop confirmation alone cannot establish whether the driver has this stop. A second request could book two visits.",
                        "Your shop requested a pickup. I’m checking whether the carrier has it on the driver’s route. I’ll update you by 11:30.")
    if visit.stage == "change_requested":
        if visit.chosen_window and visit.carrier_window == visit.chosen_window and visit.original_released:
            return Decision("confirm_change", "Confirm the replacement window",
                            "The carrier accepted the exact window the shopper chose and released the original visit.",
                            f"Your pickup is confirmed for {visit.chosen_window}. The original visit has been cancelled.")
        if visit.update_due:
            return Decision("handoff", "Ask Support to verify both visits",
                            "The change has no matching confirmation. Support checks the original reference before any retry.",
                            "It’s 11:30 and the new time is still unconfirmed. Your original visit may still go ahead. Support will update you by noon.")
        return Decision("verify_change", "Check the change against the original visit",
                        "The original appointment may still go ahead until the carrier confirms the swap.",
                        "I’ve asked about the new time. Your original pickup may still go ahead. I’ll update you by 11:30.")
    if visit.stage == "dispatched":
        if visit.required_detail and not visit.detail_on_file:
            return Decision("carrier_ops", "Ask dispatch to reach the driver",
                            "The driver is already on the road. Support must verify that new directions reached them.",
                            "The driver has already left. I’ll check whether the carrier can still pass on your directions.")
        return Decision("wait", "Keep the scheduled visit", "The driver has left. Wait for the next carrier update.")
    if visit.stage != "scheduled":
        return Decision("check_status", "Verify the carrier status", "Support checks the unfamiliar status before changing the visit.")
    if visit.issue in VISIT_ISSUES:
        return VISIT_ISSUES[visit.issue]
    if visit.issue:
        return Decision("handoff", "Ask Support to check", "The pickup record has an unfamiliar issue. Keep the visit open.")
    if not visit.required_detail or visit.detail_on_file:
        return Decision("wait", "Keep the scheduled visit", "The pickup instructions are complete. No extra reminder is due.")
    if visit.detail_disputed:
        return Decision("verify_address", "Check the address requirement with the shop",
                        "The shopper says the requested detail does not apply. Keep the visit scheduled.",
                        "Thanks for clarifying. I’ll check the address requirement with the shop. Your pickup time stays the same.")
    if visit.request_sent:
        return Decision("await_detail", "Keep the original question open", "The shopper has already been asked. Do not send a second reminder.")
    return Decision("ask", "Ask for the missing directions", f"The shop flagged {visit.required_detail} before dispatch.",
                    f"The driver will collect your return from home today. Could you confirm {visit.required_detail} so they can find you?")


VISIT_ISSUES = {
    "address_saved": Decision("acknowledge", "Keep the window and confirm the saved directions",
                             "The carrier acknowledged the updated pickup instructions before dispatch.",
                             "Thanks. Entrance B is on the driver’s pickup instructions. Your pickup time stays the same."),
    "address_change": Decision("verify_address", "Check coverage for the new address",
                               "A change of address can affect the route and price. Support checks with the carrier first.",
                               "I’ll check whether the carrier can collect from the new address. The original address is still on the booking."),
    "unavailable": Decision("offer_change", "Offer the available no-charge window",
                            "In this example the carrier offered Friday morning. The shop covers the change. The shopper still has to accept.",
                            "I can request Friday, 08:00–12:00, at no charge. Would that work for you? Your original pickup is still booked."),
    "printed_label": Decision("explain_label", "Read this return’s label instructions",
                              "This booked service requires a printed label. Other services may accept a QR code.",
                              "For this pickup, seal the box and attach the return label from your email. The driver can’t scan the QR code at your door. Can you print it?"),
    "no_printer": Decision("handoff", "Check for a label-free return option",
                           "Support checks the shop’s alternatives and any fee before changing the return method.",
                           "I’ll ask the shop whether it offers a label-free return. Your home pickup is still booked until we confirm a change."),
    "size": Decision("handoff", "Verify the parcel dimensions",
                     "The carrier must check the packaged dimensions against the booked service.",
                     "What are the packed dimensions and weight? Support will check whether this driver can take it."),
    "ready": Decision("acknowledge", "Keep the original visit", "The shopper confirmed that the package is ready for handover.",
                      "Thanks for getting it ready. Keep the box handy for the original pickup window."),
    "available_after_all": Decision("wait", "Keep the original visit", "The shopper chose to keep the current booking.",
                                    "Of course. Your original pickup is still booked."),
    "route_confirmed": Decision("notify", "Pass on the carrier’s confirmed window", "The carrier confirmed that the original window still holds.",
                                "The carrier has confirmed your pickup is still due today, 12:00–16:00."),
}


STAGES = {
    "scheduled": "Pickup booked. The driver has not left yet.", "dispatched": "The driver has left.",
    "route_exception": "The carrier reports a route delay.", "confirmed_miss": "The carrier confirms it missed the visit.",
    "collected": "Carrier collection scan received.",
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
