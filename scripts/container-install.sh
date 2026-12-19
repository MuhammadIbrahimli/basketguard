#!/usr/bin/env bash
# Runs inside the sco container once IRIS has started (docker-compose.yml passes it to
# iris-main with --after). The first start compiles BasketGuard, loads the contest data and
# sets everything up; later starts skip it. The container reports healthy only when this has
# finished, so `docker compose up -d --wait` returns when BasketGuard is ready.
# Force a fresh setup: docker compose exec sco /opt/basketguard/scripts/container-install.sh --force
READY=/home/irisowner/.basketguard-ready
LOG=/home/irisowner/basketguard-install.log
[ "${1:-}" = "--force" ] && rm -f "$READY"
[ -f "$READY" ] && { echo "BasketGuard already set up ($(cat "$READY"))."; exit 0; }
echo "== BasketGuard: loading classes, contest data, SCO objects, cubes, KPIs, web app and weather service"
iris session IRIS -U %SYS <<'OS' > "$LOG" 2>&1
do ##class(Security.Users).Get("SuperUser",.p) set p("ChangePassword")=0,p("PasswordNeverExpires")=1 do ##class(Security.Users).Modify("SuperUser",.p)
zn "SC"
set sc=$system.OBJ.LoadDir("/opt/basketguard/src","ck-d",.err,1) write !,"COMPILE:",sc,! if 'sc do $system.Status.DisplayError(sc)
set sc=##class(BasketGuard.Installer).Setup("/opt/basketguard") write !,"SETUP:",sc,! if 'sc do $system.Status.DisplayError(sc)
halt
OS
cat "$LOG"
if grep -q "COMPILE:1" "$LOG" && grep -q "SETUP:1" "$LOG"; then
  date -u +"set up %Y-%m-%d %H:%M UTC" > "$READY"
  echo "== BasketGuard is ready: http://localhost:${BASKETGUARD_PORT:-42773}/api/basketguard/ (login superuser / SYS)"
else
  echo "== BasketGuard setup FAILED; the container stays unhealthy. Full log: docker compose exec sco cat $LOG"
fi
exit 0
