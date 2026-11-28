from dataclasses import asdict, replace

from readiness import AddressChange, Visit, check_visit


def turn(speaker, message, visit, *choices, evidence=""):
    return {"speaker": speaker, "message": message, "decision": asdict(check_visit(visit)),
            "evidence": evidence, "choices": dict(choices)}


def first_visits():
    entrance = "Entrance B, courtyard side"
    ref = "PU-42"
    agreed = "Friday, 08:00–12:00"
    address = AddressChange(requested="24 Market Street, 08001", booking_ref="PU-42", window="today 12:00–16:00")
    quote = replace(address, covered=True, fee_cents=0)
    approved = replace(quote, accepted=True)
    scan = turn("Carrier", "Collection scan received for PU-42. The driver has the parcel.", Visit("collected", booking_ref=ref, receipt_ref=ref))
    missed = turn("Carrier", "The pickup window has ended. We confirm the driver missed this stop.",
                  Visit("confirmed_miss"))
    overdue = turn("Case timer", "11:30. The promised update is due. The carrier still hasn’t answered.",
                   Visit("booking_unknown", update_due=True))
    on_route = turn("Carrier", "The stop is on the driver’s route. The 12:00–16:00 window still holds.",
                    Visit("scheduled", issue="route_confirmed"), ("See collection scan", "scan"))
    return {
        "entrance": {
            "label": "Missing address details", "icon": "user", "title": "The driver needs a building entrance",
            "nodes": {
                "start": turn("Shop booking", "Today, 09:00. The driver will collect a return between 12:00 and 16:00. Two entrances share this street number. The entrance field is empty.",
                              Visit("scheduled", "the building entrance"),
                              ("Use entrance B", "directions"), ("I’ve moved", "moved"), ("No reply yet", "waiting")),
                "directions": turn("Shopper", "Please use entrance B, on the courtyard side.",
                                   Visit("scheduled", directions=entrance, booking_ref=ref),
                                   ("Carrier saves the note", "saved"), ("No acknowledgement", "note_overdue")),
                "saved": turn("Carrier", "The driver’s stop now says “Entrance B, courtyard side”. The window is unchanged.",
                              Visit("scheduled", directions=entrance, booking_ref=ref, receipt_ref=ref, saved_directions=entrance), ("See collection scan", "scan")),
                "note_overdue": turn("Case timer", "11:30. Dispatch has not acknowledged the entrance note.",
                                     Visit("scheduled", directions=entrance, booking_ref=ref, request_sent=True, update_due=True)),
                "moved": turn("Shopper", "Actually, the box is at my new address.",
                              Visit("scheduled", address_change=AddressChange()), ("Give my new address", "address")),
                "address": turn("Shopper", "The parcel is at 24 Market Street, 08001.",
                                Visit("scheduled", address_change=address),
                                ("Carrier can collect for free", "quote"), ("Address outside route", "outside"),
                                ("No carrier reply", "address_overdue")),
                "quote": turn("Carrier", "Same window available at the new address. Shopper fee €0. Awaiting consent.",
                              Visit("scheduled", address_change=quote),
                              ("Move my pickup", "approve"), ("Keep my original address", "keep_address")),
                "keep_address": turn("Shopper", "I can leave the parcel at the original address after all.",
                                     Visit("scheduled", issue="available_after_all")),
                "approve": turn("Shopper", "Yes, collect it at the new address at that time.",
                                Visit("scheduled", address_change=approved),
                                ("Carrier confirms the address", "amended"), ("Still unconfirmed at 11:30", "amendment_overdue")),
                "amended": turn("Carrier", "PU-42 updated. Stop at 24 Market Street, 08001, today 12:00–16:00.",
                                Visit("scheduled", address_change=replace(approved, confirmed_ref=approved.booking_ref,
                                      confirmed_address=approved.requested, confirmed_window=approved.window)),
                                ("See collection scan", "scan")),
                "amendment_overdue": turn("Case timer", "11:30. The amendment was sent but the carrier has not confirmed which stop is on the route.",
                                          Visit("scheduled", address_change=replace(approved, amendment_sent=True), update_due=True)),
                "outside": turn("Carrier", "The driver on this route cannot cover the new postcode.",
                                Visit("scheduled", address_change=replace(address, covered=False))),
                "address_overdue": turn("Case timer", "11:30. No matching carrier confirmation on PU-42.",
                                        Visit("scheduled", address_change=address, update_due=True)),
                "waiting": turn("Case record", "The question about the entrance has already been sent.",
                                Visit("scheduled", "the entrance", request_sent=True),
                                ("The driver leaves first", "left"), ("It’s a house", "house")),
                "left": turn("Carrier", "The driver has left. No entrance details have come in.",
                             Visit("dispatched", "the entrance")),
                "house": turn("Shopper", "It’s a house. There’s only one door.",
                              Visit("scheduled", "the entrance", detail_disputed=True)),
                "scan": scan,
            },
        },
        "time": {
            "label": "Nobody will be home", "icon": "clock", "title": "Check tomorrow’s pickup while there’s time to move it",
            "nodes": {
                "start": turn("Reminder timer", "Wednesday, 09:00. Tomorrow’s home pickup is booked. The shopper opted in to a reminder and hasn’t had one yet.",
                              Visit("scheduled", reminder_due=True, opted_in=True, original_window="tomorrow, Thursday, 12:00–16:00"),
                              ("I’ll be out", "away"), ("Someone will be home", "keep"), ("No reply", "no_reply")),
                "no_reply": turn("Case record", "The reminder was sent. No reply has arrived.",
                                 Visit("scheduled", reminder_due=True, opted_in=True, original_window="tomorrow, Thursday, 12:00–16:00", request_sent=True)),
                "away": turn("Shopper", "I’ll be at work tomorrow. Could someone come on Friday instead?",
                              Visit("scheduled", issue="unavailable", offered_window=agreed, booking_ref=ref, receipt_ref=ref, shopper_fee_cents=0, fee_approved=True),
                              ("Friday morning works", "chosen"), ("Keep my time", "keep"),
                              evidence="Carrier offer · Friday, 08:00–12:00. Shop-approved change at no cost to the shopper."),
                "chosen": turn("Shopper", "Yes, Friday from eight until noon works for me.",
                               Visit("change_requested", booking_ref=ref, chosen_window=agreed),
                               ("Carrier confirms the swap", "confirmed"), ("Carrier returns a different time", "mismatch"), ("No carrier reply", "overdue")),
                "mismatch": turn("Carrier", "The original stop has been released. We can offer Friday evening instead.",
                                 Visit("change_requested", booking_ref=ref, receipt_ref=ref, chosen_window=agreed,
                                       carrier_window="Friday, 16:00–20:00", original_released=True)),
                "confirmed": turn("Carrier", "Friday is confirmed for 08:00–12:00. The original visit was released.",
                                  Visit("change_requested", booking_ref=ref, chosen_window=agreed, carrier_window=agreed, receipt_ref=ref, original_released=True), ("See collection scan", "scan")),
                "scan": scan,
                "keep": turn("Shopper", "I’ve sorted it. Please keep the original time.",
                             Visit("scheduled", issue="available_after_all")),
                "overdue": turn("Case timer", "11:30. The carrier hasn’t confirmed the replacement.",
                                Visit("change_requested", booking_ref=ref, chosen_window=agreed, update_due=True)),
            },
        },
        "parcel": {
            "label": "Box or label isn’t ready", "icon": "box", "title": "Can the driver take this parcel?",
            "nodes": {
                "start": turn("Shopper", "My return email has a label and a QR code. Can I just show the driver my phone?",
                              Visit("scheduled", issue="printed_label"),
                              ("I can print it", "ready"), ("I don’t have a printer", "printer"), ("My box is bigger", "size"),
                              evidence="Booked service · A printed label must be attached. The QR code is for shop drop-off."),
                "ready": turn("Shopper", "Done. The box is sealed and the label’s on it.",
                              Visit("scheduled", issue="ready"), ("See collection scan", "scan")),
                "printer": turn("Shopper", "I don’t have a printer at home.", Visit("scheduled", issue="no_printer")),
                "size": turn("Shopper", "It didn’t fit the original box. Can the driver take a bigger one?",
                             Visit("scheduled", issue="size")),
                "scan": scan,
            },
        },
        "route": {
            "label": "Road or driver delay", "icon": "truck", "title": "Can the driver still reach the shopper today?",
            "nodes": {
                "start": turn("Carrier", "A cycling race has closed the road on today’s route. We’re checking the detour.",
                              Visit("route_exception"), ("Driver can still come", "on_route"),
                              ("No reply by 11:30", "overdue"), ("Carrier confirms a miss", "missed")),
                "on_route": on_route, "overdue": overdue, "missed": missed, "scan": scan,
            },
        },
        "booking": {
            "label": "Booking not confirmed", "icon": "file", "title": "Does the driver actually have this stop?",
            "nodes": {
                "start": turn("Shop booking", "09:00. The shop has requested a pickup for today, but the booking has no carrier confirmation.",
                              Visit("booking_unknown"), ("Carrier finds the booking", "on_route"),
                              ("No reply by 11:30", "overdue"), ("Carrier confirms a miss", "missed")),
                "on_route": on_route, "overdue": overdue, "missed": missed, "scan": scan,
            },
        },
        "complete": {
            "label": "Everything is ready", "icon": "check", "title": "Does the shopper need another reminder?",
            "nodes": {
                "start": turn("Pickup record", "The carrier confirmed the visit. The address is complete and the parcel is ready.",
                              Visit("scheduled", "the entrance", detail_on_file=True), ("See collection scan", "scan")),
                "scan": scan,
            },
        },
    }
