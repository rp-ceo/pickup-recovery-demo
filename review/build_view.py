"""Build the offline agent workspace from the pickup workflow and recorded model outputs."""
import hashlib
import json
import sys
from calendar import day_abbr, day_name
from collections import Counter
from pathlib import Path

from replay_steps import branches, recovery_node, visit_node

HERE = Path(__file__).resolve().parent
AGENT = HERE.parent / "agent"
sys.path.insert(0, str(AGENT))
from demo import run_case
from intent import read_intent
from local_model import classify_reply
from visit_stories import first_visits


def build_stories():
    recording = json.loads((HERE / "model_replies.json").read_text(encoding="utf-8"))
    model = recording["model"]
    initial, change = recording["examples"]
    samples = {item["email"]: item["response"] for item in (initial, change)}

    model_calls = Counter()

    def classify(email):
        if email not in samples:
            return read_intent(email)
        counts = Counter()
        intent = classify_reply(email, model, lambda _: json.dumps(samples[email]), outcomes=counts)
        if counts != {"classified": 1}:
            raise ValueError("The recorded example no longer takes the model path.")
        model_calls[email] += 1
        return intent

    stories = {}
    for key, case, title, message in (
        ("recovery", "P101", "The box is still by the door", initial["email"]),
        ("carrier-alert", "P118", "The carrier reports a miss", None),
    ):
        baseline = run_case(case, text=message) if message else None
        model_calls.clear()
        first = run_case(case, text=message, classify=classify)
        if message and not model_calls[message]:
            raise ValueError("The featured email must go through the recorded model.")
        if first["state"] != "OFFERED" or (baseline and baseline["state"] != "NEEDS_CLARIFICATION"):
            raise ValueError("The opening email no longer follows the expected recovery path.")
        node = recovery_node(first["turns"][0], samples, model)
        if baseline:
            reading = next(e for e in node["events"] if e["actor"] == "Model")
            reading["without"] = baseline["turns"][0]["message"]
            reading["with_model"] = first["turns"][0]["message"]
            reading["comparison"] = "It asks the shopper to explain what happened."
        nodes = {"start": node}
        slots = next(call["result"] for call in first["turns"][0]["tool_calls"] if call["tool"] == "carrier.available_slots")
        for code, window in slots.items():
            day = day_name[list(day_abbr).index(window.split()[0])]
            result = run_case(case, text=message, reply=day + " works for me", classify=classify)
            if (result["bookings_created"] != 1 or result["confirmation_notices_delivered"] != 1
                    or window not in result["turns"][-1]["message"]):
                raise ValueError("Expected one confirmed pickup.")
            nodes[code] = recovery_node(result["turns"][-1], samples, model)
            node["choices"].append([result["turns"][-1]["event"], code])
        model_calls.clear()
        paused = run_case(case, text=message, reply=change["email"], classify=classify)
        if not model_calls[change["email"]]:
            raise ValueError("The address correction must go through the recorded model.")
        if paused["state"] != "HUMAN_REVIEW" or paused["bookings_created"]:
            raise ValueError("Address confirmation must precede booking.")
        nodes["address"] = recovery_node(paused["turns"][-1], samples, model)
        def rules_for_reply(email):
            return read_intent(email) if email == change["email"] else classify(email)

        unchanged = run_case(case, text=message, reply=change["email"], classify=rules_for_reply)
        if unchanged["state"] != "OFFERED" or unchanged["bookings_created"]:
            raise ValueError("The rules-only reply no longer leaves the offer open.")
        reading = next(e for e in nodes["address"]["events"] if e["actor"] == "Model")
        reading["without"] = unchanged["turns"][-1]["message"]
        reading["with_model"] = paused["turns"][-1]["message"]
        reading["comparison"] = "It keeps the old offer open and asks for a time."
        node["choices"].append([change["email"], "address"])
        node["prompt"] = "Choose the shopper’s reply"
        stories[key] = {"title": title, "group": "After a missed pickup", "nodes": nodes}

    for key, case, title in (("carrier-silent", "P102", "The driver hasn’t arrived"),
                             ("booking-timeout", "P107", "A booking reply goes missing")):
        turns = run_case(case, scripted=True)["turns"]
        events = []
        for turn in turns:
            events.extend(recovery_node(turn, {}, model)["events"])
        stories[key] = {"title": title, "group": "After a missed pickup", "nodes": {"start": branches(events)}}

    readings = json.loads((AGENT / "visit_model_examples.json").read_text(encoding="utf-8"))
    for name, story in first_visits().items():
        nodes = {key: visit_node(node, readings) for key, node in story["nodes"].items()}
        stories["before-visit/" + name] = {"title": story["title"], "group": "Before a pickup", "nodes": nodes}
    return stories


if __name__ == "__main__":
    stories = build_stories()
    policy = sorted(p for p in AGENT.glob("*.py") if not p.name.startswith("test_"))
    live_sources = sorted((HERE / "live").glob("*.py")) + policy
    live_sources += [HERE / "live" / "worker.js", AGENT / "fixtures.json"]
    bundle = "\0".join(path.read_text(encoding="utf-8") for path in live_sources)
    version = hashlib.sha256(bundle.encode("utf-8")).hexdigest()[:12]
    template = (HERE / "view_template.html").read_text(encoding="utf-8")
    for token, content in {
        "__REPLAY_CSS__": (HERE / "replay.css").read_text(encoding="utf-8"),
        "__GUIDE_JS__": (HERE / "guide.js").read_text(encoding="utf-8"),
        "__REPLAY_JS__": (HERE / "replay.js").read_text(encoding="utf-8"),
        "__INBOX_JS__": (HERE / "live" / "ui.js").read_text(encoding="utf-8"),
        "__PICKUP_REPORT_JSON__": json.dumps(stories, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c"),
    }.items():
        if template.count(token) != 1:
            raise ValueError(f"Expected one {token} in the template.")
        template = template.replace(token, content)
    template = template.replace("__LIVE_VERSION__", version)
    (HERE / "Pickup_Operations.html").write_bytes(template.encode("utf-8"))
    print(f"Built {len(stories)} stories.")
