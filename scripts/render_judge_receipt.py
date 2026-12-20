"""Render the allowlisted native SCO receipt captured during a passing CI test."""
import json
import re
import sys
from pathlib import Path

PREFIX = "BASKETGUARD_JUDGE_RECEIPT "


def render(log, commit):
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("Expected a full tested GitHub commit SHA")
    rows = [json.loads(line[len(PREFIX):]) for line in log.splitlines() if line.startswith(PREFIX)]
    if len(rows) != 1:
        raise ValueError("Expected exactly one native SCO verification record")
    row = rows[0]
    shipment = row["shipment"]
    if not re.fullmatch(r"[A-Za-z0-9-]{1,80}", shipment):
        raise ValueError("Invalid native shipment ID")
    requested, estimated = row["requested"], row["estimated"]
    for values in (requested, estimated):
        if not isinstance(values, list) or len(values) != 3 or not all(
            v is None or (isinstance(v, str) and re.fullmatch(r"[0-9TZ.:+ -]{1,40}", v)) for v in values
        ):
            raise ValueError("Invalid native date readbacks")
    if requested[0] == requested[1] or requested[0] != requested[2] or len(set(estimated)) != 1:
        raise ValueError("Native behavior does not match the chase and Undo assertions")
    def table_line(name, values):
        return f"| `{name}` | " + " | ".join(f"`{v}`" if v else "Not set" for v in values) + " |"

    return "\n".join([
        "## Native SCO proof: one decision and Undo",
        "",
        f"Tested checkout: [`{commit}`](https://github.com/MuhammadIbrahimli/basketguard/commit/{commit}).",
        "",
        "These are readbacks from SCO’s Data API on a fresh CI install with contest sample data, not a cloud deployment version check.",
        "The test accepted the Cocoa Ridge chase through SCO Workflow and then ran Undo.",
        "It recorded a requested arrival only. It did not send a message, confirm receipt, or change the supplier estimate.",
        "",
        f"Native record: `SC_Data.SupplyShipment` · `{shipment}`.",
        "",
        "| Native field | Before | After deciding | After Undo |",
        "| --- | --- | --- | --- |",
        table_line("requestedTimeOfArrival", requested),
        table_line("estimatedTimeOfArrival", estimated),
        "",
    ])


if __name__ == "__main__":
    print(render(Path(sys.argv[1]).read_text(encoding="utf-8"), sys.argv[2]))
