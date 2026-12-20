#!/usr/bin/env bash
# Runs once while the Developer Cloud image is built (see the Dockerfile in the repo root).
# It does what scripts/install.sh does, inside one container, then opens the dashboard
# to visitors and gives the built-in accounts new passwords.
set -euo pipefail
/usr/irissys/bin/irispython /opt/basketguard/cloud/build_info.py > /opt/basketguard/cloud/build-info.json
iris start IRIS quietly
iris session IRIS -U %SYS <<'OS' | tee /tmp/bg-build.log
do ##class(Security.Users).Get("SuperUser",.p) set p("ChangePassword")=0,p("PasswordNeverExpires")=1 do ##class(Security.Users).Modify("SuperUser",.p)
zn "SC"
set sc=$system.OBJ.LoadDir("/opt/basketguard/src","ck-d",.err,1) write !,"COMPILE:",sc,! if 'sc do $system.Status.DisplayError(sc)
set sc=##class(BasketGuard.Installer).Setup("/opt/basketguard") write !,"SETUP:",sc,! if 'sc do $system.Status.DisplayError(sc)
halt
OS
grep -q "COMPILE:1" /tmp/bg-build.log || { echo "BasketGuard compilation failed."; exit 1; }
grep -q "SETUP:1" /tmp/bg-build.log
# Setup above also creates the SCO Business KPIs.
iris session IRIS -U SC <<'OS' | tee /tmp/bg-cloud.log
set sc=##class(BasketGuard.Installer).CloudSetup() write !,"CLOUD:",sc,! if 'sc do $system.Status.DisplayError(sc)
halt
OS
grep -q "CLOUD:1" /tmp/bg-cloud.log
# Separate SCO warehouses for concurrent visitors: copy the SC database while IRIS is
# stopped, then register each copy as its own namespace with its own production.
iris session IRIS -U SC <<'OS' | tee /tmp/bg-plan.log
set sc=##class(BasketGuard.Slots).Plan("/tmp/bg-slots.txt") write !,"PLAN:",sc,! if 'sc do $system.Status.DisplayError(sc)
halt
OS
grep -q "PLAN:1" /tmp/bg-plan.log
iris stop IRIS quietly
while read -r src dst; do
  mkdir -p "$(dirname "$dst")"
  cp -p "$src" "$dst"
done < /tmp/bg-slots.txt
iris start IRIS quietly
iris session IRIS -U SC <<'OS' | tee /tmp/bg-copies.log
set sc=##class(BasketGuard.Slots).Prepare() write !,"COPIES:",sc,! if 'sc do $system.Status.DisplayError(sc)
halt
OS
grep -q "COPIES:1" /tmp/bg-copies.log
iris stop IRIS quietly
