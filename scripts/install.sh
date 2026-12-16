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


# Disposable IntegratedML compatibility gate; never merge this diagnostic branch.
container_id=$(docker compose ps -q sco)
docker inspect -f '{{.Config.Image}}' "$container_id" | grep -Fx 'containers.intersystems.com/intersystems/supplychainorchestrator-community:2026.1-1.7.3'
docker update --memory 2g --memory-swap 2g "$container_id"
docker compose exec -T sco sh -c 'cat >/tmp/IntegratedMLProbe.cls' <<'CLS'
Class BasketGuardProbe.IntegratedML
{
ClassMethod Run(full As %Boolean)
[ Language = python ]
{
    import sys, iris, time, math
    from collections import defaultdict
    from datetime import timedelta
    sys.path.insert(0, "/opt/basketguard/python")
    from basketguard_humidity_accuracy import MIN_TRAIN, HOLDOUT_HOURS, dt
    def sql(q, *a):
        return iris.sql.exec(q, *a)
    def stage(name, q):
        print("ML STEP:", name, flush=True)
        start = time.monotonic()
        result = sql(q)
        print("ML OK:", name, "seconds=", round(time.monotonic() - start, 3), flush=True)
        return result
    points = defaultdict(list)
    for zone, reading, outdoor, indoor in sql("SELECT %EXACT(zoneId),readingTime,outdoorRH,indoorRH FROM BasketGuard_Data.ZoneReading"):
        when = dt(reading)
        if when is not None and outdoor is not None and indoor is not None:
            x, y = float(outdoor), float(indoor)
            if math.isfinite(x) and math.isfinite(y) and 0 <= x <= 100 and 0 <= y <= 100:
                points[str(zone)].append((when, x, y))
    split = {}
    for zone, unsorted in sorted(points.items()):
        rows = sorted(unsorted)
        cut = rows[-1][0] - timedelta(hours=HOLDOUT_HOURS)
        training = [(zone, x, y) for t, x, y in rows if t <= cut]
        holdout = [(zone, x, y) for t, x, y in rows if t > cut]
        if len(training) >= MIN_TRAIN and holdout:
            split[zone] = (training, holdout)
    if not split:
        raise RuntimeError("No eligible training data")
    suffix = "Full" if full else "Tiny"
    table, model = "SQLUser.BGProbe" + suffix, "BGProbeModel" + suffix
    rows = [r for training, _ in split.values() for r in (training if full else training[:10])]
    stage("CREATE TABLE " + suffix, f"CREATE TABLE {table} (ZoneKey VARCHAR(50), Outdoor DOUBLE, Indoor DOUBLE)")
    ins = iris.sql.prepare(f"INSERT INTO {table} (ZoneKey,Outdoor,Indoor) VALUES (?,?,?)")
    for row in rows:
        ins.execute(*row)
    print("ML TRAINING ROWS:", len(rows), "eligible zones:", len(split), flush=True)
    stage("CREATE MODEL " + suffix, f"CREATE MODEL {model} PREDICTING (Indoor) FROM {table}")
    start = time.monotonic()
    stage("TRAIN MODEL " + suffix, f"TRAIN MODEL {model}")
    elapsed = time.monotonic() - start
    if full and elapsed > 60:
        raise RuntimeError(f"Full training took {elapsed:.3f} s, over 60 s")
    p = float(list(stage("PREDICT " + suffix, f"SELECT TOP 1 PREDICT({model}) FROM {table}"))[0][0])
    if not math.isfinite(p):
        raise RuntimeError("Invalid forecast")
    print("ML PROBE PASS", suffix, "training_seconds", round(elapsed, 3), "sample_prediction", p, flush=True)
}
}
CLS
run_ml_probe() {
  local full="$1"
  if [ "$full" = 0 ]; then
    docker compose exec -T sco iris session IRIS -U SC <<'OS'
set sc=$system.OBJ.Load("/tmp/IntegratedMLProbe.cls","ck") write !,"ML PROBE COMPILE:",sc,! if 'sc do $system.Status.DisplayError(sc)
do ##class(BasketGuardProbe.IntegratedML).Run(0)
halt
OS
  else
    timeout 100 docker compose exec -T sco iris session IRIS -U SC <<'OS'
do ##class(BasketGuardProbe.IntegratedML).Run(1)
halt
OS
  fi
}
docker compose exec -T sco sh -c 'cat /sys/fs/cgroup/memory.max /sys/fs/cgroup/memory.current /sys/fs/cgroup/memory.events'
run_ml_probe 0 | tee /tmp/bg-ml-tiny.log
grep -F 'ML PROBE PASS Tiny' /tmp/bg-ml-tiny.log
echo 'Container memory before full training (bytes)'
docker compose exec -T sco sh -c 'cat /sys/fs/cgroup/memory.current /sys/fs/cgroup/memory.peak /sys/fs/cgroup/memory.events'
rc=0
run_ml_probe 1 | tee /tmp/bg-ml-full.log || rc=$?
echo 'Container memory after full training (bytes)'
docker compose exec -T sco sh -c 'cat /sys/fs/cgroup/memory.current /sys/fs/cgroup/memory.peak /sys/fs/cgroup/memory.events'
test "$rc" -eq 0
grep -F 'ML PROBE PASS Full' /tmp/bg-ml-full.log
peak=$(docker compose exec -T sco cat /sys/fs/cgroup/memory.peak)
oom=$(docker compose exec -T sco awk '$1 == "oom" { print $2 }' /sys/fs/cgroup/memory.events)
test "$oom" -eq 0
test "$peak" -le 1879048192
echo "ML STEP 0 PASS: peak memory $peak bytes"
