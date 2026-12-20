#!/usr/bin/env python3
"""Read one audited truck in the local SCO container without changing data."""
import argparse
import json
import re
import subprocess
import sys
from partner_intake import invoke_local

ID = re.compile(r"[A-Za-z0-9_.:-]{1,128}\Z")
KEY = re.compile(r"[a-f0-9]{64}\Z")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("shipment", help="Exact native SupplyShipment ID")
    p.add_argument("--issue", required=True, help="Exact Issue ID from the recorded chase")
    p.add_argument("--ubl-key", default="", help="Optional key printed by the separate local UBL apply")
    args = p.parse_args(argv)
    if not ID.fullmatch(args.shipment) or not ID.fullmatch(args.issue) or (args.ubl_key and not KEY.fullmatch(args.ubl_key)):
        p.error("Use exact native IDs and, if supplied, the 64-character UBL receipt key.")
    try:
        result = invoke_local('##class(BasketGuard.TruckTimeline).Read("' + args.shipment + '","' + args.issue + '","' + args.ubl_key + '")')
    except (ValueError, OSError, subprocess.SubprocessError):
        print("Cannot read the selected truck from the local SCO terminal.", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0 if result.get("state") == "verified" else 1


if __name__ == "__main__":
    sys.exit(main())
