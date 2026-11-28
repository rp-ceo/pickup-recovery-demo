from dataclasses import asdict, dataclass, replace


@dataclass(frozen=True)
class AddressChange:
    requested: str = ""
    booking_ref: str = ""
    window: str = ""
    covered: bool = None
    fee_cents: int = None
    accepted: bool = False
    amendment_sent: bool = False
    inquiry_sent: bool = False
    confirmed_ref: str = ""
    confirmed_address: str = ""
    confirmed_window: str = ""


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
    address_change: AddressChange = None
    reminder_due: bool = False
    opted_in: bool = False
    original_window: str = ""
    directions: str = ""
    saved_directions: str = ""
    booking_ref: str = ""
    receipt_ref: str = ""
    offered_window: str = ""
    shopper_fee_cents: int = None
    fee_approved: bool = False


@dataclass(frozen=True)
class Decision:
    action: str
    title: str
    note: str
    reply: str = ""
    carrier_request: str = ""


def check_address(change, overdue):
    if not change.requested:
        return Decision("ask_address", "Request the collection address",
                        "The shopper can provide the new address before the driver leaves.",
                        "Where should we collect the parcel? Please send the new street address and postcode. Your existing pickup is still booked.")
    if not change.booking_ref or not change.window:
        return Decision("handoff", "Find the original booking",
                        "Support needs the original appointment before any amendment.",
                        "Support is checking your original booking. I can’t confirm collection at the new address yet.")
    free = type(change.fee_cents) is int and change.fee_cents == 0
    if change.covered is False or (change.fee_cents is not None and not free):
        return Decision("handoff", "Ask Support for another collection option",
                        "The new stop is outside coverage or carries a fee. No change was authorised.",
                        "We can’t move this pickup to the new address for free. The original booking is still in place. Support will update you by noon today with the available alternatives.")
    if overdue and not (change.confirmed_ref and change.accepted is True and change.covered is True and free):
        return Decision("handoff", "Have Support verify the existing appointment",
                        "The carrier has not verified the requested address and time on the original booking.",
                        "I still can’t confirm where the driver will go. Support is checking the original booking and will update you by noon today. Please keep the parcel with you.")
    if change.covered is not True or change.fee_cents is None:
        if change.inquiry_sent:
            return Decision("await_coverage", "Wait for the open coverage inquiry", "Dispatch already has the address and booking reference.")
        return Decision("coverage", "Check coverage and price",
                        "Ask dispatch about the new address on the existing visit.",
                        "I’ve asked whether the driver can collect there in the same window at no extra cost. I’ll update you by 11:30 today.",
                        f"Can booking {change.booking_ref} move to {change.requested} in its current window? Please confirm coverage and the shopper fee.")
    if change.accepted is not True:
        return Decision("offer_address", "Offer the verified address change",
                        "The carrier can serve the new stop at no cost to the shopper.",
                        f"The carrier can collect at {change.requested}, {change.window}, for free. Shall I move the pickup there?")
    if change.confirmed_ref or change.confirmed_address or change.confirmed_window:
        if (change.confirmed_ref, change.confirmed_address, change.confirmed_window) == (
                change.booking_ref, change.requested, change.window):
            return Decision("confirm_address", "Confirm the address on the existing booking",
                            "The carrier returned the same booking reference, the requested address and the agreed window.",
                            f"Your pickup is confirmed at {change.requested}, {change.window}. The driver will use the new address. There is one visit.")
        return Decision("handoff", "Reconcile the carrier’s reply",
                        "The returned booking, address or window differs from the agreed change.",
                        "The carrier’s reply doesn’t match your request. Support will verify the address and time before we confirm anything.")
    if change.amendment_sent:
        return Decision("await_amendment", "Wait for the carrier’s confirmation", "Dispatch already has the amendment on the original booking.")
    return Decision("amend_address", "Request one change to the existing visit",
                    "Apply the shopper’s choice to the original booking and wait for a matching confirmation.",
                    "I’ve requested the change. I’ll confirm the address once the carrier updates the booking.",
                    f"Update {change.booking_ref} to {change.requested}, keeping {change.window}. Return the updated stop on that same booking.")


def check_visit(visit):
    if visit.stage == "collected":
        if not visit.booking_ref or visit.receipt_ref != visit.booking_ref:
            return Decision("handoff", "Match the scan to the booking", "Support must verify which return was collected.")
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
                            "A road closure may affect your 12:00–16:00 pickup. I’ve asked dispatch whether the driver can reach you. I’ll update you by 11:30 today, even if they haven’t replied.",
                            "Can the driver still reach this stop within 12:00–16:00 today? Please confirm or report the missed visit.")
        return Decision("check_status", "Check the original request with the carrier",
                        "A shop confirmation alone cannot establish whether the driver has this stop. A second request could book two visits.",
                        "Your shop requested a pickup. I’m checking whether the carrier has it on the driver’s route. I’ll update you by 11:30 today.",
                        "Is the original pickup request on today’s route? Please confirm the existing stop before we request anything else.")
    if visit.stage == "change_requested":
        matching_ref = bool(visit.booking_ref and visit.receipt_ref == visit.booking_ref)
        released = matching_ref and visit.original_released is True
        if released and visit.chosen_window and visit.carrier_window == visit.chosen_window:
            return Decision("confirm_change", "Confirm the replacement window",
                            "The carrier confirmed the chosen window and released the original visit on the same booking.",
                            f"Your pickup is confirmed for {visit.chosen_window}. The original visit has been cancelled.")
        if released:
            return Decision("handoff", "Verify a replacement with the shopper",
                            "The original booking was released. The carrier has not confirmed the chosen replacement.",
                            "The carrier has cancelled your original visit. You can stop waiting for it. "
                            "Your chosen replacement is unconfirmed. Support will update you by noon today.")
        if (not visit.booking_ref or not visit.chosen_window or visit.update_due or visit.receipt_ref
                or visit.carrier_window or type(visit.original_released) is not bool):
            return Decision("handoff", "Ask Support to verify both visits",
                            "The carrier response is incomplete or does not match the original booking.",
                            "Your original visit may still go ahead. Support will check the booking and update you by noon today.")
        return Decision("verify_change", "Request the change on the original booking",
                        "Keep the original visit until the carrier confirms the swap.",
                        "I’ve asked about the new time. Your original pickup may still go ahead. I’ll update you by 11:30 today.",
                        f"Switch {visit.booking_ref} to {visit.chosen_window} and confirm release of the original visit.")
    if visit.stage == "dispatched":
        if visit.required_detail and not visit.detail_on_file:
            return Decision("carrier_ops", "Ask dispatch to reach the driver",
                            "Dispatch checks whether the driver can reach the stop. Directions can still be passed on if supplied.",
                            "The driver has left and we’re missing an entrance. Which one should they use? I’ll check with dispatch before confirming they have it.",
                            "The stop is missing an entrance. Can the driver still reach it, or do you need directions from the shopper?")
        return Decision("wait", "Keep the scheduled visit", "The driver has left. Wait for the next carrier update.")
    if visit.stage != "scheduled":
        return Decision("check_status", "Verify the carrier status", "Support checks the unfamiliar status before changing the visit.")
    if visit.address_change is not None:
        return check_address(visit.address_change, visit.update_due)
    if visit.directions:
        if not visit.booking_ref:
            return Decision("handoff", "Identify the booked visit", "Support needs a booking reference before sending a pickup note.",
                            "I have your directions. Support will identify the booking and update you by 11:30 today.")
        if (visit.booking_ref and visit.receipt_ref == visit.booking_ref
                and visit.saved_directions == visit.directions):
            return Decision("acknowledge", "Confirm the directions saved by dispatch",
                            "The carrier returned the same pickup note the shopper supplied.",
                            f"The driver’s pickup note now reads “{visit.directions}”. Your pickup time stays the same.")
        if visit.saved_directions or visit.update_due:
            return Decision("handoff", "Trace the directions with dispatch",
                            "Support needs a matching acknowledgement on the existing visit.",
                            "Dispatch hasn’t confirmed the driver got your directions. Support will update you by noon today.")
        if visit.request_sent:
            return Decision("await_detail", "Wait for the carrier to save the note", "Dispatch already has the directions.")
        return Decision("send_directions", "Send the entrance to dispatch",
                        "The shopper supplied the entrance. The carrier still needs to acknowledge it.",
                        "I’ve sent that to dispatch. I’ll update you by 11:30 today, even if they haven’t replied.",
                        f"Add “{visit.directions}” to booking {visit.booking_ref}. Please acknowledge the update.")
    if visit.issue == "unavailable":
        free_offer = (visit.booking_ref and visit.booking_ref == visit.receipt_ref and visit.offered_window
                      and type(visit.shopper_fee_cents) is int and visit.shopper_fee_cents == 0
                      and visit.fee_approved is True)
        if free_offer:
            return Decision("offer_change", "Offer the available no-charge window",
                            "The carrier supplied the window against this booking and the merchant approved the cost.",
                            f"I can request {visit.offered_window}, at no charge. Would that work for you? Your original pickup is still booked.")
        return Decision("check_alternatives", "Check available times and fees", "The existing pickup stays booked.",
                        "I’ll check which other windows the carrier can offer and what they cost. Your original visit is still booked.",
                        "Please quote an available window and fee for the existing pickup.")
    if visit.issue in VISIT_ISSUES:
        return VISIT_ISSUES[visit.issue]
    if visit.issue:
        return Decision("handoff", "Ask Support to check", "The pickup record has an unfamiliar issue. Keep the visit open.")
    if not visit.required_detail or visit.detail_on_file:
        if visit.reminder_due and visit.opted_in and visit.original_window and not visit.request_sent:
            return Decision("remind", "Send one day-before reminder",
                            "The shopper opted in and the reminder is due. An unanswered reminder leaves the appointment in place.",
                            f"Your return pickup is {visit.original_window}. Will someone be home to hand over the parcel? If the time works, you can simply keep it.")
        return Decision("wait", "Keep the scheduled visit", "No further message is due. Keep the original booking.")
    if visit.detail_disputed:
        return Decision("verify_address", "Check the address requirement with the shop",
                        "The shopper says the requested detail does not apply. Keep the visit scheduled.",
                        "Thanks for clarifying. I’ll check the address requirement with the shop. Your pickup time stays the same.")
    if visit.request_sent:
        return Decision("await_detail", "Keep the original question open", "The shopper has already been asked. Do not send a second reminder.")
    return Decision("ask", "Ask for the missing directions", f"The return is booked. The address check flagged {visit.required_detail} before the driver left.",
                    f"The driver needs {visit.required_detail} to find you for your return pickup. What should we put on the pickup note?")


VISIT_ISSUES = {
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
