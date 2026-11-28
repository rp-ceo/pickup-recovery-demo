from dataclasses import asdict

from readiness import Visit, check_visit


def turn(speaker, message, visit, *choices, evidence=""):
    return {"speaker": speaker, "message": message, "decision": asdict(check_visit(visit)),
            "evidence": evidence, "choices": dict(choices)}


def first_visits():
    agreed = "Friday, 08:00–12:00"
    scan = turn("Carrier", "Collection scan received. The driver has the parcel.", Visit("collected"))
    missed = turn("Carrier", "The pickup window has ended. We confirm the driver missed this stop.",
                  Visit("confirmed_miss"))
    overdue = turn("Case timer", "11:30. The promised update is due. The carrier still hasn’t answered.",
                   Visit("booking_unknown", update_due=True))
    on_route = turn("Carrier", "The stop is on the driver’s route. The 12:00–16:00 window still holds.",
                    Visit("scheduled", issue="route_confirmed"), ("See collection scan", "scan"))
    return {
        "entrance": {
            "label": "Address or entrance", "icon": "user", "title": "Which door should the driver use?",
            "nodes": {
                "start": turn("Pickup instructions", "Two entrances share the same street address. The booking doesn’t say which one to use.",
                              Visit("scheduled", "which entrance to use"),
                              ("Use entrance B", "saved"), ("I’ve moved", "moved"), ("No reply yet", "waiting")),
                "saved": turn("Shopper", "Please use entrance B, on the courtyard side.",
                              Visit("scheduled", issue="address_saved"), ("See collection scan", "scan"),
                              evidence="Carrier record · Entrance B saved before dispatch."),
                "moved": turn("Shopper", "Actually, the box is at my new address.",
                              Visit("scheduled", issue="address_change")),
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
            "label": "Nobody will be home", "icon": "clock", "title": "The shopper can’t make the original time",
            "nodes": {
                "start": turn("Shopper", "I’ll be at work tomorrow. Could someone come on Friday instead?",
                              Visit("scheduled", issue="unavailable"),
                              ("Friday morning works", "chosen"), ("Keep my time", "keep"),
                              evidence="Carrier offer · Friday, 08:00–12:00. Shop-approved change at no cost to the shopper."),
                "chosen": turn("Shopper", "Yes, Friday from eight until noon works for me.",
                               Visit("change_requested", chosen_window=agreed),
                               ("Carrier confirms the swap", "confirmed"), ("No carrier reply", "overdue")),
                "confirmed": turn("Carrier", "Friday is confirmed for 08:00–12:00. The original visit was released.",
                                  Visit("change_requested", chosen_window=agreed, carrier_window=agreed, original_released=True)),
                "keep": turn("Shopper", "I’ve sorted it. Please keep the original time.",
                             Visit("scheduled", issue="available_after_all")),
                "overdue": turn("Case timer", "11:30. The carrier hasn’t confirmed the replacement.",
                                Visit("change_requested", chosen_window=agreed, update_due=True)),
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
            "label": "Road or driver delay", "icon": "truck", "title": "A road closure puts the visit at risk",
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
                "start": turn("Shopper", "The shop emailed me, but I haven’t heard from the carrier. Am I on today’s route?",
                              Visit("booking_unknown"), ("Carrier finds the booking", "on_route"),
                              ("No reply by 11:30", "overdue"), ("Carrier confirms a miss", "missed"),
                              evidence="Shop record · Pickup requested. No carrier booking reference received."),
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
