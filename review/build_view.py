"""Rebuild the standalone operator replay from the local agent's actual report."""
import json
import subprocess
import sys
from pathlib import Path

from replay_steps import replay_steps

HERE = Path(__file__).resolve().parent
DEMO = HERE.parent / "agent" / "demo.py"

def simulate(*args):
    run = subprocess.run(
        [sys.executable, "-B", "-X", "utf8", str(DEMO), *args],
        cwd=DEMO.parent, check=True, stdout=subprocess.PIPE, encoding="utf-8",
    )
    return json.loads(run.stdout)


def build():
    report = simulate("--report")
    examples = json.loads((DEMO.parent / "visit_model_examples.json").read_text(encoding="utf-8"))
    for story in report["first_visits"].values():
        for node in story["nodes"].values():
            suggestion = examples["messages"].get(node["message"])
            if node["speaker"] == "Shopper" and suggestion:
                node["model_check"] = {"model": examples["model"], "suggestion": suggestion["next_check"]}
    featured = {"P101", "P102", "P107", "P118"}
    report["cases"] = [case for case in report["cases"] if case["id"] in featured]
    if {case["id"] for case in report["cases"]} != featured:
        raise ValueError("Missing a featured pickup case.")
    for case in report["cases"]:
        case["steps"] = replay_steps(case)
    report["slot_choices"] = {}
    for case in report["cases"]:
        if case["id"] not in {"P101", "P118"}:
            continue
        slots = next(call["result"] for call in case["turns"][0]["tool_calls"]
                     if call["tool"] == "carrier.available_slots")
        choices = {}
        for code in slots:
            choice = simulate(case["id"], "--choose", code, "--json")
            choice["steps"] = replay_steps(choice)
            choices[code] = choice
        report["slot_choices"][case["id"]] = choices
    embedded = json.dumps(report, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    template = (HERE / "view_template.html").read_text(encoding="utf-8")
    assets = {
        "__REPLAY_CSS__": (HERE / "replay.css").read_text(encoding="utf-8"),
        "__REPLAY_JS__": (HERE / "replay.js").read_text(encoding="utf-8"),
        "__PICKUP_REPORT_JSON__": embedded,
    }
    for token, value in assets.items():
        if template.count(token) != 1:
            raise ValueError(f"Expected one {token} placeholder in the replay template.")
        template = template.replace(token, value)
    output = HERE / "Pickup_Operations.html"
    output.write_bytes(template.encode("utf-8"))
    print(f"{output.name}: {len(report['cases'])} cases and {sum(len(c['turns']) for c in report['cases'])} turns.")


if __name__ == "__main__":
    build()
