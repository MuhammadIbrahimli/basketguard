"""Compare an archived BasketGuard test receipt with the anonymous cloud build."""
import argparse
import json
import re
import sys
from urllib.request import HTTPRedirectHandler, Request, build_opener

URL = "https://basketguard.developer.iris-cloud.app/api/basketguard/build-info"
SCHEMA = "basketguard-build-inputs-v1"


class NoRedirect(HTTPRedirectHandler):
    # Do not mistake a redirected response for the published build record.
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def sha256_hex(value):
    if not re.fullmatch(r"[0-9a-f]{64}", value):
        raise argparse.ArgumentTypeError("expected a 64-character lowercase SHA-256 fingerprint")
    return value


def compare(payload, app, seed):
    if not isinstance(payload, dict) or payload.get("status") != "available" or payload.get("schema") != SCHEMA:
        raise ValueError("cloud did not return the supported build-info record")
    different = [label for label, key, expected in (
        ("app inputs", "appInputsSha256", app),
        ("seed inputs", "seedInputsSha256", seed),
    ) if payload.get(key) != expected]
    if different:
        raise ValueError("cloud does not match the archived " + " and ".join(different))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app", type=sha256_hex, required=True)
    parser.add_argument("--seed", type=sha256_hex, required=True)
    args = parser.parse_args()
    req = Request(URL, headers={"Accept": "application/json", "Cache-Control": "no-cache"})
    try:
        with build_opener(NoRedirect()).open(req, timeout=12) as response:
            cache_control = response.headers.get("Cache-Control", "")
            if response.status != 200 or "no-store" not in [v.strip().lower() for v in cache_control.split(",")]:
                raise ValueError("cloud did not return an HTTP 200 no-store build record")
            raw = response.read(4097)
            if len(raw) > 4096:
                raise ValueError("cloud build record exceeded 4096 bytes")
            compare(json.loads(raw), args.app, args.seed)
    except (OSError, ValueError) as error:
        print(f"Not verified: {error}", file=sys.stderr)
        return 1
    print("Matched both packaged app and seed inputs. No demo writes were run.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
