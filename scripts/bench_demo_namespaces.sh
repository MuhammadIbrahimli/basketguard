#!/usr/bin/env bash
# Disposable experiment. Never run on a deployed demonstration or customer instance.
set -euo pipefail
tmp=$(mktemp -d)
chmod 755 "$tmp"
tag=bg-probe:${GITHUB_RUN_ID:-local}
run=bg-probe-active
seed=bg-probe-cold
trap 'docker rm -f "$run" "$seed" >/dev/null 2>&1 || true; sudo rm -rf -- "$tmp"' EXIT
docker build -t "$tag" .
docker create --name "$seed" "$tag" >/dev/null
docker run -d --name "$run" --memory=2g --memory-swap=2g -v "$tmp:/tmp/bench" "$tag" >/dev/null
os() { timeout 55s docker exec -i "$run" iris session IRIS -U "$1"; }
metrics() {
  printf 'BG_METRICS %s ' "$1"
  docker exec "$run" sh -c 'for i in memory.current memory.peak memory.max memory.swap.max; do printf "%s=" "$i"; cat "/sys/fs/cgroup/$i" | tr "\n" " "; done; tr "\n" " " < /sys/fs/cgroup/memory.events; echo' || true
}
for i in {1..120}; do
  if os SC </dev/null 2>&1 | grep -q 'SC>'; then break; fi
  sleep 1
done
metrics baseline
settings=$(os %SYS <<'OS'
set sc=##class(Config.Namespaces).Get("SC",.p) if sc set sc=##class(Config.Databases).Get(p("Globals"),.g)
if sc write !,"BG_SETTINGS|",p("Globals"),"|",p("Routines"),"|",g("Directory"),!
if 'sc write !,$system.Status.GetErrorText(sc),!
halt
OS
)
printf '%s\n' "$settings"
line=$(printf '%s\n' "$settings" | grep '^BG_SETTINGS|' | head -1)
IFS='|' read -r label db routines dir <<< "$line"
dir=${dir%/}
[[ "$dir" =~ ^/usr/irissys/[a-zA-Z0-9/_-]+$ || "$dir" =~ ^/external/[a-zA-Z0-9/_-]+$ ]]
[[ "$db" =~ ^[A-Za-z0-9_-]+$ && "$routines" =~ ^[A-Za-z0-9_-]+$ ]]
mkdir "$tmp/template"
docker cp "$seed:$dir/." "$tmp/template/"
test -f "$tmp/template/IRIS.DAT"
test ! -e "$tmp/template/iris.lck"
du -B1 -s "$tmp/template"
du --apparent-size -B1 -s "$tmp/template"
base=$(os SC <<'OS'
if '##class(Ens.Director).IsProductionRunning() set sc=##class(Ens.Director).StartProduction("SC.Core.BP.SCDefaultProduction") if 'sc write !,$system.Status.GetErrorText(sc),!
set ^BasketGuard("benchOwner")="SC"
write !,"BG_BASE|",##class(Ens.Director).IsProductionRunning(),!
halt
OS
)
printf '%s\n' "$base"
grep -q '^BG_BASE|1' <<< "$base"
declare -a started
count=0
for n in 1 2 3; do
  ns="BGCOPY$n"
  started[$n]=$(date +%s%3N)
  cp -a --reflink=auto --sparse=always "$tmp/template" "$tmp/$ns"
  docker exec -u root "$run" chown -R irisowner:irisowner "/tmp/bench/$ns"
  dataCopyMs=$(( $(date +%s%3N) - started[n] ))
  printf 'BG_COPY_DISK %s raw_copy_ms=%s ' "$ns" "$dataCopyMs"
  du -B1 -s "$tmp/$ns"
  copyRoutines=$routines
  if [[ "$db" == "$routines" ]]; then copyRoutines=$ns; fi
  result=$(os %SYS <<OS
set a("Directory")="/tmp/bench/$ns/" set s=##class(Config.Databases).Create("$ns",.a) write !,"BG_DATABASE|",s,! if 's write !,\$system.Status.GetErrorText(s),!
set p("Globals")="$ns",p("Routines")="$copyRoutines",p("Interop")=1 set s=##class(Config.Namespaces).Create("$ns",.p) write !,"BG_NAMESPACE|",s,! if 's write !,\$system.Status.GetErrorText(s),!
halt
OS
)
  printf '%s\n' "$result"
  if ! grep -q '^BG_DATABASE|1' <<< "$result" || ! grep -q '^BG_NAMESPACE|1' <<< "$result"; then
    printf 'BG_REJECT %s registration_ms=%s\n' "$ns" "$(( $(date +%s%3N) - started[n] ))"; continue
  fi
  ((count+=1))
  result=$(os "$ns" <<OS
set ^BasketGuard("benchOwner")="$ns"
set p=##class(Ens.Director).IsProductionRunning() if 'p set r=##class(Ens.Director).StartProduction("SC.Core.BP.SCDefaultProduction") if 'r write !,\$system.Status.GetErrorText(r),!
write !,"BG_PROD|",##class(Ens.Director).IsProductionRunning(),!
try { set state=##class(BasketGuard.Decisions).State() write !,"BG_ANALYSIS|",state.open.%Size(),! } catch ex { write !,"BG_ERROR|",\$system.Status.GetErrorText(ex.AsStatus()),! }
halt
OS
) || true
  printf '%s\n' "$result"
  printf 'BG_PROD_MS %s %s\n' "$ns" "$(( $(date +%s%3N) - started[n] ))"
  metrics "$ns"
  if grep -q '^BG_PROD|1' <<< "$result"; then
    ready=0
    for clk in {1..12}; do
      seen=$(os "$ns" <<'OS'
set s=##class(BasketGuard.Decisions).State(), it=s.open.%GetIterator(), n=0 while it.%GetNext(,.r) { if r.workflow.status="waiting" set n=n+1 }
write !,"BG_READY|",n,!
halt
OS
) || true
      if grep -Eq '^BG_READY\|[1-9]' <<< "$seen"; then ready=1; break; fi
      sleep 1
    done
    printf 'BG_FIRST_NATIVE_READY %s observed=%s elapsed_ms=%s\n' "$ns" "$ready" "$(( $(date +%s%3N) - started[n] ))"
  fi
done
printf 'BG_TOTAL_MOUNTED %s\n' "$count"
for n in 1 2 3; do
  ns="BGCOPY$n"
  for attempt in {1..6}; do
    result=$(os "$ns" <<'OS'
try { set s=##class(BasketGuard.Decisions).State(), it=s.open.%GetIterator(), found="" while it.%GetNext(,.r) { if (r.workflow.status="waiting") && (r.kind="expiry") { set found=r.uid quit } }
if found'="" { set x=##class(BasketGuard.Decisions).Decide(found,"2","Disposable namespace benchmark","_SYSTEM") write !,"BG_SUBMIT|",x.path,"|",x.httpStatus,"|",found,! } } catch ex { write !,"BG_ERROR|",$system.Status.GetErrorText(ex.AsStatus()),! }
halt
OS
) || true
    printf '%s\n' "$result"
    if grep -q '^BG_SUBMIT|workflow|202|' <<< "$result"; then
      printf 'BG_NATIVE_READY_MS %s %s\n' "$ns" "$(( $(date +%s%3N) - started[n] ))"
      break
    fi
    sleep 3
  done
done
for ns in SC BGCOPY1 BGCOPY2 BGCOPY3; do
    result=$(os "$ns" <<'OS'
try { set done=##class(BasketGuard.Decisions).Done(),it=done.%GetIterator(),native=0 while it.%GetNext(,.d) { if (d.path="workflow") && (d.why="Disposable namespace benchmark") set native=native+1 }
write !,"BG_FINAL|",$namespace,"|",$get(^BasketGuard("benchOwner")),"|",##class(Ens.Director).IsProductionRunning(),"|",native,! } catch ex { write !,"BG_ERROR|",$system.Status.GetErrorText(ex.AsStatus()),! }
halt
OS
) || true
    printf '%s\n' "$result"
done
metrics final
