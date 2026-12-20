#!/usr/bin/env python3
"""Local administrator CLI. Stage only known, approved UBL bytes via stdin."""
import argparse
import base64
import json
from pathlib import Path
import re
import subprocess
import sys

from partner_intake import HEX, MAX_XML, invoke_local


def checked_payload(schema_path, raw):
    from lxml import etree

    if schema_path.name != "UBL-DespatchAdvice-2.1.xsd":
        raise ValueError("Use the official local OASIS UBL 2.1 DespatchAdvice schema.")
    if not raw or len(raw) > MAX_XML or b"\0" in raw or re.search(br"<!\s*(DOCTYPE|ENTITY)", raw, re.I):
        raise ValueError("Only plain UTF-8 UBL notice bytes within the size limit are accepted.")
    raw.decode("utf-8")
    parser = etree.XMLParser(no_network=True, resolve_entities=False, load_dtd=False, huge_tree=False)
    try:
        schema = etree.XMLSchema(etree.parse(str(schema_path), parser))
        schema.assertValid(etree.fromstring(raw, parser))
    except (etree.XMLSyntaxError, etree.XMLSchemaParseError, etree.DocumentInvalid) as exc:
        raise ValueError("Notice did not validate against the local OASIS UBL schema.") from exc
    return base64.b64encode(raw).decode("ascii")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)
    sub.add_parser("enable")
    sub.add_parser("disable")
    stage = sub.add_parser("stage")
    stage.add_argument("--confirm", required=True, help="Exact preview approval from partner_intake.py")
    stage.add_argument("--schema", type=Path, required=True, help="Official locally installed OASIS UBL XSD")
    stage.add_argument("--terminal-command", action="store_true", help="Prepare the checked command for a named authenticated IRIS terminal; keep its payload private")
    show = sub.add_parser("show")
    show.add_argument("id")
    args = p.parse_args()
    cls = "##class(BasketGuard.PartnerProduction.Inbox)."
    try:
        if args.action == "stage":
            if not HEX.fullmatch(args.confirm):
                raise ValueError("An exact preview approval is required.")
            data = checked_payload(args.schema, sys.stdin.buffer.read(MAX_XML + 1))
            call = f'{cls}Stage("{data}","{args.confirm}")'
            if args.terminal_command:
                if sys.stdout.isatty():
                    raise ValueError("Checked commands contain UBL bytes; do not print them to a terminal or logs.")
                print("set r=" + call + ' write !,r.%ToJSON(),!')
                return 0
        elif args.action == "show":
            if not re.fullmatch(r"[A-Fa-f0-9{}-]{36,38}", args.id):
                raise ValueError("An exact inbox receipt ID is required.")
            call = f'{cls}Read("{args.id}")'
        else:
            call = cls + ("Configure(1)" if args.action == "enable" else "Configure(0)")
        result = invoke_local(call)
        print(json.dumps(result, indent=2))
        return 1 if "error" in result else 0
    except (ImportError, OSError, ValueError, subprocess.SubprocessError) as exc:
        print("Staging refused: " + str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
