"""Presentation metadata for the SCO decision adapter; never used to schedule a PO."""
from basketguard_decisions import fit


def apply(case, product_default):
    """A stored draft date is not supplier confirmation; never turn missing history into zero."""
    for option in case["options"]:
        if option["action"].get("type") != "buy" or product_default is not None:
            continue
        option["timeImpact"] = None
        option["deadlineFeasibility"] = "unverified"
        description = option["description"].replace("; the usual lead time is not on file", "")
        option["description"] = fit(
            "Supplier lead time is not on file. Confirm the ETA; meeting the deadline is unverified. "
            "The draft purchase date is for planning only. " + description
        )
        if option["recommended"]:
            case["lead"] += " Confirm the supplier ETA before relying on the deadline."


def annotate(cases, query):
    for case in cases:
        if case["kind"] == "shortage" and any(o["action"].get("type") == "buy" for o in case["options"]):
            # SCO's empty/default-zero SKU field is not a measured zero. Match the
            # existing planner's positive native default source, never infer an ETA.
            rows = query(
                "SELECT defaultLeadTime FROM SC_Data.Product WHERE %EXACT(uid) = ? AND defaultLeadTime > 0",
                case["objectId"]
            )
            apply(case, rows[0][0] if len(rows) == 1 else None)
