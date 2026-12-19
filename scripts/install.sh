#!/usr/bin/env bash
# Same as `docker compose up -d --wait`, with friendlier messages: starts SCO and the web
# gateway; on the first start the sco container compiles BasketGuard, loads the contest data
# and sets everything up (scripts/container-install.sh), and reports healthy when done.
# Usage: ./scripts/install.sh               (re-running is safe)
#        BASKETGUARD_REINSTALL=1 ./scripts/install.sh   (run the setup again, e.g. after git pull)
set -euo pipefail
cd "$(dirname "$0")/.."
USER_PASS="${IRIS_USER:-superuser}:${IRIS_PASSWORD:-SYS}"
BASE="http://localhost:${BASKETGUARD_PORT:-42773}"

docker info >/dev/null 2>&1 || { echo "Docker is not running. Start Docker Desktop (or the Docker service) and run this again."; exit 1; }

echo "== Starting SCO and installing BasketGuard (first run: image download plus a few minutes of setup)"
docker compose up -d --wait || {
  echo
  docker compose logs --tail=60 sco || true
  echo
  echo "The containers did not become ready. If a message says a port is taken or \"forbidden\""
  echo "(Windows reserves some ports), choose free ones and run this again, for example:"
  echo "  BASKETGUARD_PORT=43773 ./scripts/install.sh          # web port, default 42773"
  echo "  BASKETGUARD_IRIS_PORT=11972 ./scripts/install.sh     # IRIS port, default 1972"
  exit 1
}
if [ "${BASKETGUARD_REINSTALL:-0}" = "1" ]; then
  echo "== Running the setup again"
  docker compose exec -T sco bash /opt/basketguard/scripts/container-install.sh --force
fi
docker compose exec -T sco bash -c 'cat /home/irisowner/.basketguard-ready' >/dev/null 2>&1 || { echo "Setup did not finish: docker compose logs sco"; exit 1; }

echo -n "== Waiting for the web gateway"
for i in $(seq 1 60); do
  code=$(curl -s -o /dev/null -w '%{http_code}' -u "$USER_PASS" "$BASE/api/basketguard/health" || true)
  [ "$code" = "200" ] && break
  echo -n "."; sleep 3
done; echo " $code"
[ "$code" = "200" ] || { echo "BasketGuard does not answer at $BASE (HTTP $code). See: docker compose logs webgateway"; exit 1; }

echo
echo "Done. Dashboard: $BASE/api/basketguard/   (login $USER_PASS)"
echo "Management Portal: $BASE/csp/sys/%25CSP.Portal.Home.zen?\$NAMESPACE=SC"
echo "Tests, inside the container (no Python needed on your computer):"
echo "  docker compose exec sco /usr/irissys/bin/irispython /opt/basketguard/tests/test_api.py http://localhost:52773"
