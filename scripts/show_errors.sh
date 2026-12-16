#!/bin/sh
# Prints today's IRIS application errors in namespace SC and the end of messages.log (used by CI when a step fails).
cd "$(dirname "$0")/.." || exit 1
docker compose exec -T sco sh -c 'tail -40 "${ISC_DATA_DIRECTORY:-/usr/irissys}/mgr/messages.log"' || true
docker compose exec -T sco iris session IRIS -U SC <<'OS' || true
set d=+$horolog,n="" for  set n=$order(^ERRORS(d,n)) quit:n=""  write "ERROR ",n,": ",$get(^ERRORS(d,n,"*COM")),"  ",$get(^ERRORS(d,n,"*STACK",$get(^ERRORS(d,n,"*STACK",0),0),"L")),!
set u="" for { set u=$order(^BasketGuard("workflowDiagnostic",u)) quit:u=""  write "BASKETGUARD WORKFLOW ",u,": ",^BasketGuard("workflowDiagnostic",u),! }
halt
OS
