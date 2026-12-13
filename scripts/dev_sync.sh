#!/bin/bash
# Dev helper: copy the project into the running SCO container and recompile.
set -e
C=${SCO_CONTAINER:-$(docker ps -qf "ancestor=containers.intersystems.com/intersystems/supplychainorchestrator-community:2026.1-1.7.3" | head -1)}
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
docker exec -u root "$C" bash -c 'mkdir -p /opt/basketguard'
docker cp "$ROOT/." "$C:/opt/basketguard/"
docker exec -u root "$C" chown -R irisowner /opt/basketguard
docker exec -i "$C" iris session IRIS -U SC <<'OS'
set sc=$system.OBJ.LoadDir("/opt/basketguard/src","ck-d",.err,1) write "COMPILE:",sc,! if 'sc do $system.Status.DisplayError(sc)
halt
OS
