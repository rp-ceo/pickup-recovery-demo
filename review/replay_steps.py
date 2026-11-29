"""Translate simulated tool calls and messages into separate agent, shopper and carrier events."""
def event(room, actor, text, *, detail="", evidence=None):
    item = {"room": room, "actor": actor, "text": text}
    if detail:
        item["detail"] = detail
    if evidence:
        item["evidence"] = evidence
    return item


def branches(events, choices=(), prompt=""):
    return {"events": events, "choices": list(choices), "prompt": prompt}


def recovery_node(turn, samples, model):
    calls = {call["tool"]: call["result"] for call in turn["tool_calls"]}
    source, original = turn["event_source"], turn["event"]
    events = []
    if source in {"shopper_message", "shopper_selection"}:
        if source == "shopper_selection":
            selection = next(e.split(": ", 1)[1] for e in turn["evidence"] if e.startswith("shopper explicitly accepted "))
            original = "Selected " + selection
        events.append(event("shopper", "Shopper · booking link" if source == "shopper_selection" else "Shopper", original))
    elif source == "carrier_event":
        events.append(event("carrier", "Carrier", original))
    else:
        events.append(event("desk", "Timer", original))
    if original in samples:
        intent = samples[original]["intent"]
        meaning, action = {
            "pickup": ("The shopper likely waited for a collection that never happened.",
                       "Check the carrier’s visit record before offering a replacement."),
            "address_change": ("The pickup address on file may be out of date.",
                               "Hold the booking. A driver could go back to the wrong address."),
        }[intent]
        reading = event("desk", "Model", action, detail="Recorded local model output on this email.",
                        evidence={"model": model, "email": original, "output": samples[original]})
        reading["reading"] = meaning
        events.append(reading)
    if turn["state"] == "OFFERED":
        if source != "carrier_event":
            events.append(event("carrier", "Agent", "Check the outcome of the original visit.", evidence={"tool": "carrier.lookup"}))
            events.append(event("carrier", "Carrier", "The driver missed the pickup.", evidence={"status": calls["carrier.lookup"]}))
        policy = calls["merchant.check_rebooking_permission"]
        options = calls["carrier.available_slots"]
        if not (policy["approved"] and policy["payer"] == "merchant" and policy["shopper_fee_cents"] == 0 and options):
            raise ValueError("A free offer needs current windows and merchant approval.")
        events.append(event("desk", "Policy", f"The merchant covers the repeat visit. {len(options)} windows are available.",
                            detail="The workflow checked the shopper fee, payer and live availability in the simulated carrier record.",
                            evidence={"merchant": policy, "windows": options}))
        offer = event("shopper", "Agent", "I’m sorry you had to wait. Which time works for a free replacement?",
                      detail=turn["message"])
        offer["windows"] = list(options.values())
        events.append(offer)
    else:
        if "carrier.ask_for_update" in calls:
            events.append(event("carrier", "Agent", "Can you check whether the driver will still reach this stop?",
                                evidence={"inquiry": calls["carrier.ask_for_update"]}))
            events.append(event("carrier", "Carrier record", "Last checkpoint: depot departure. No arrival time confirmed.",
                                evidence={"last_checkpoint": calls.get("carrier.last_checkpoint")}))
        if "carrier.book_once" in calls:
            booking = calls["carrier.book_once"]
            selected_window = next(e.split(": ", 1)[1] for e in turn["evidence"] if e.startswith("shopper explicitly accepted "))
            events.append(event("desk", "Policy", "The choice matches an available window. The repeat visit is still covered.",
                                evidence={"selected_window": selected_window, "terms": calls["merchant.check_rebooking_permission"]}))
            events.append(event("carrier", "Agent", "Request " + selected_window + ".",
                                evidence={"request": calls["support.prepare_repickup"], "terms": calls["merchant.check_rebooking_permission"]}))
            if booking == "No reply received":
                events.append(event("desk", "Policy", "The booking timed out. Hold the request and check with Support before retrying.",
                                    evidence={"carrier.book_once": booking}))
            else:
                events.append(event("carrier", "Carrier", "Pickup booked. Reference " + booking + ".", evidence={"carrier.book_once": booking}))
        if "support.handoff" in calls:
            events.append(event("desk", "Support", turn["next_step"], evidence={"owner": turn["owner"], "state": turn["state"]}))
        events.append(event("shopper", "Agent", turn["message"], evidence={"case_state": turn["state"]}))
        if turn["state"] == "RESOLVED" and "carrier.book_once" in calls:
            events[-1]["decision"] = {
                "actor": "Booking confirmed",
                "text": f"The shopper chose an available time, the store covers it and the carrier confirmed it ({booking}).",
            }
        elif "support.handoff" in calls and samples.get(original, {}).get("intent") == "address_change":
            events[-1]["decision"] = {
                "actor": "Booking paused",
                "text": "Support will verify the pickup address. The carrier received no new booking request.",
            }
    events[-1]["trace"] = turn["tool_calls"]
    return branches(events)


def visit_node(node, readings):
    speaker, message = node["speaker"], node["message"]
    room = {"Carrier": "carrier", "Shopper": "shopper"}.get(speaker, "desk")
    events = [event(room, speaker, message)]
    reading = readings["messages"].get(message)
    if reading and speaker == "Shopper":
        model_event = event("desk", "Model", reading["next_check"], detail="Recorded local model suggestion for this email.",
                            evidence={"model": readings["model"], "email": message, "topic": reading["topic"]})
        model_event["reading"] = {
            "address_or_entry": "The shopper reports a problem with the pickup location.",
            "shopper_schedule": "The shopper wants a different pickup time.",
            "parcel_preparation": "The shopper has a question about preparing the parcel.",
            "booking_exists": "The shopper is asking whether the visit is booked.",
        }[reading["topic"]]
        events.append(model_event)
    decision = node["decision"]
    events.append(event("desk", "Policy", decision["title"], detail=decision["note"], evidence=node.get("evidence")))
    if decision["carrier_request"]:
        events.append(event("carrier", "Agent", decision["carrier_request"]))
    if decision["reply"]:
        events.append(event("shopper", "Agent", decision["reply"]))
    choices = list(node["choices"].items())
    if decision["action"] == "recover":
        choices.append(["Follow missed-pickup recovery", "#carrier-alert"])
    return branches(events, choices, "Choose what happens next" if choices else "")
