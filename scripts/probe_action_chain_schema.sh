#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
log=$(mktemp)
trap 'rm -f "$log"' EXIT
docker compose exec -T sco iris session IRIS -U SC <<'OS' | tee "$log"
do ##class(%SYS.Python).Run("exec(compile(open('/opt/basketguard/scripts/probe_action_chain_schema.py').read(), '/opt/basketguard/scripts/probe_action_chain_schema.py', 'exec'))")
halt
OS
grep -q BG_CHAIN_SCHEMA_OK "$log"
