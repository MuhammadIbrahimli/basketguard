#!/usr/bin/env python3
"""Local operator CLI. Run from a trusted host with access to the Compose SCO service."""
import argparse
import base64
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
MAX_XML = 12000
HEX = re.compile(r"[a-f0-9]{64}\Z")


def schema_validate(xml_path, schema_path):
    try:
        from lxml import etree
    except ImportError as exc:
        raise ValueError("Install python lxml in a local environment to validate the official UBL XSD.") from exc
    with xml_path.open("rb") as source:
        raw = source.read(MAX_XML + 1)
    if not raw or len(raw) > MAX_XML or b"\0" in raw or re.search(br"<!\s*(DOCTYPE|ENTITY)", raw, re.I):
        raise ValueError("Only plain UTF-8 UBL documents up to 12,000 bytes are supported.")
    raw.decode("utf-8")
    parser = etree.XMLParser(no_network=True, resolve_entities=False, load_dtd=False, huge_tree=False)
    try:
        schema = etree.XMLSchema(etree.parse(str(schema_path), parser))
        schema.assertValid(etree.fromstring(raw, parser))
    except (etree.XMLSyntaxError, etree.XMLSchemaParseError, etree.DocumentInvalid) as exc:
        raise ValueError("Document is not valid with the local OASIS UBL 2.1 DespatchAdvice schema.") from exc
    return base64.b64encode(raw).decode("ascii")


def run(action, payload, proof="", production=False):
    if action not in ("preview", "apply", "show", "undo"):
        raise ValueError("Unknown local intake action.")
    if not re.fullmatch(r"[A-Za-z0-9+/=]+", payload) or (proof and not HEX.fullmatch(proof)):
        raise ValueError("Invalid command arguments.")
    # Only an enum plus base64/hex is interpolated into the fixed operator command.
    # No XML, path or human-supplied shell text enters the IRIS terminal.
    if production:
        if action != "apply" or not HEX.fullmatch(proof):
            raise ValueError("Production applies only an exactly confirmed document.")
        call = '##class(BasketGuard.PartnerProduction.Service).Apply("' + payload + '","' + proof + '")'
    else:
        call = '##class(BasketGuard.PartnerIntake).Run("' + action + '","' + payload + '","' + proof + '")'
    return invoke_local(call)


def invoke_local(fixed_call):
    iriscmd = 'set r=' + fixed_call + ' write !,"BG_INTAKE:",r.%ToJSON(),!\nhalt\n'
    proc = subprocess.run(["docker", "compose", "exec", "-T", "sco", "iris", "session", "IRIS", "-U", "SC"],
                          cwd=ROOT, input=iriscmd, capture_output=True, text=True, check=False, timeout=120)
    match = re.search(r"^BG_INTAKE:(\{.*\})\r?$", proc.stdout, re.M)
    if proc.returncode or not match:
        raise ValueError("The authenticated local IRIS terminal did not return an intake result.")
    return json.loads(match[1])


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)
    for action in ("preview", "apply"):
        arg = sub.add_parser(action)
        arg.add_argument("file", type=Path)
        arg.add_argument("--schema", type=Path, required=True, help="Official local UBL-DespatchAdvice-2.1.xsd")
        if action == "apply":
            arg.add_argument("--confirm", required=True, help="Exact confirmation fingerprint from preview")
            arg.add_argument("--production", action="store_true", help="Use the explicitly enabled local SCO Production path; no direct fallback")
    for action in ("show", "undo"):
        arg = sub.add_parser(action)
        arg.add_argument("key")
    sub.add_parser("production-enable", help="Enable BasketGuard routing after the local SCO hosts are configured")
    sub.add_parser("production-disable", help="Disable BasketGuard routing without changing SCO Production")
    args = p.parse_args(argv)
    try:
        if args.action in ("production-enable", "production-disable"):
            choice = "1" if args.action == "production-enable" else "0"
            result = invoke_local("##class(BasketGuard.PartnerProduction.Service).Configure(" + choice + ")")
            print(json.dumps(result, indent=2))
            return 1 if "error" in result else 0
        if args.action in ("preview", "apply"):
            data = schema_validate(args.file, args.schema)
            proof = getattr(args, "confirm", "")
            if args.action == "apply" and not HEX.fullmatch(proof):
                raise ValueError("Provide the exact confirmation from preview.")
        else:
            if not HEX.fullmatch(args.key):
                raise ValueError("Provide the exact receipt key.")
            data, proof = args.key, ""
        result = run(args.action, data, proof, production=getattr(args, "production", False))
        print(json.dumps(result, indent=2))
        return 1 if "error" in result else 0
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print("Intake refused: " + str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
