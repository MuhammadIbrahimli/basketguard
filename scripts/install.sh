#!/usr/bin/env bash
# One-command setup: starts SCO + web gateway, loads the contest data, installs BasketGuard.
# Usage: ./scripts/install.sh        (re-running is safe)
set -euo pipefail
cd "$(dirname "$0")/.."
USER_PASS="${IRIS_USER:-superuser}:${IRIS_PASSWORD:-SYS}"
BASE="http://localhost:${BASKETGUARD_PORT:-42773}"

docker info >/dev/null 2>&1 || { echo "Docker is not running. Start Docker Desktop (or the Docker service) and run this again."; exit 1; }

mkdir -p .iris-data && chmod 777 .iris-data
echo "== Starting containers (first pull can take a few minutes)"
docker compose up -d || {
  echo
  echo "The containers did not start. If the message above says a port is taken or \"forbidden\""
  echo "(Windows reserves some ports), choose free ones and run this again, for example:"
  echo "  BASKETGUARD_PORT=43773 ./scripts/install.sh          # web port, default 42773"
  echo "  BASKETGUARD_IRIS_PORT=11972 ./scripts/install.sh     # IRIS port, default 1972"
  exit 1
}

SCO=$(docker compose ps -q sco)
echo -n "== Waiting for IRIS to be healthy"
for i in $(seq 1 120); do
  st=$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$SCO")
  case "$st" in healthy|exited|dead|unhealthy) break ;; esac
  echo -n "."; sleep 5
done; echo " $st"
case "$st" in exited|dead|unhealthy) echo "IRIS did not start. See: docker compose logs sco"; exit 1 ;; esac

echo "== Loading classes, data, cubes, web app and weather service"
(docker compose exec -T sco iris session IRIS -U %SYS <<'OS'
do ##class(Security.Users).Get("SuperUser",.p) set p("ChangePassword")=0,p("PasswordNeverExpires")=1 do ##class(Security.Users).Modify("SuperUser",.p)
zn "SC"
set sc=$system.OBJ.LoadDir("/opt/basketguard/src","ck-d",.err,1) write !,"COMPILE:",sc,! if 'sc do $system.Status.DisplayError(sc)
set sc=##class(BasketGuard.Installer).Setup("/opt/basketguard") write !,"SETUP:",sc,! if 'sc do $system.Status.DisplayError(sc)
halt
OS
) | tee /tmp/basketguard-install.log
grep -q "COMPILE:1" /tmp/basketguard-install.log || { echo "BasketGuard compilation failed."; exit 1; }
grep -q "SETUP:1" /tmp/basketguard-install.log || { echo "Setup failed, see the output above."; exit 1; }

echo -n "== Waiting for the web gateway"
for i in $(seq 1 60); do
  code=$(curl -s -o /dev/null -w '%{http_code}' -u "$USER_PASS" "$BASE/api/basketguard/health" || true)
  [ "$code" = "200" ] && break
  echo -n "."; sleep 3
done; echo " $code"
[ "$code" = "200" ] || { echo "BasketGuard does not answer at $BASE (HTTP $code). See: docker compose logs webgateway"; exit 1; }

echo "== Creating SCO Business KPIs"
for f in kpi/*.json; do
  name=$(basename "$f" .json)
  code=$(curl -s -o /dev/null -w '%{http_code}' -u "$USER_PASS" -H 'Content-Type: application/json' \
         -X POST --data-binary @"$f" "$BASE/api/SC/scbi/v1/kpi/definitions")
  if [ "$code" != "200" ] && [ "$code" != "201" ]; then
    code=$(curl -s -o /dev/null -w '%{http_code}' -u "$USER_PASS" -H 'Content-Type: application/json' \
           -X PUT --data-binary @"$f" "$BASE/api/SC/scbi/v1/kpi/definitions/$name")
  fi
  echo "   $name: HTTP $code"
done

echo "== Checking the weather once (falls back to the bundled sample if offline)"
curl -s -u "$USER_PASS" -X POST -H 'Content-Type: application/json' -d '{}' "$BASE/api/basketguard/humidity/poll" | head -c 300; echo

echo
echo "Done. Dashboard: $BASE/api/basketguard/   (login $USER_PASS)"
echo "Management Portal: $BASE/csp/sys/%25CSP.Portal.Home.zen?\$NAMESPACE=SC"
