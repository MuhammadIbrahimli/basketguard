#!/usr/bin/env bash
# Runs the %UnitTest classes in tests/unit inside the running SCO container (after install.sh).
# Prints each test and exits non-zero if any assertion failed.
set -euo pipefail
cd "$(dirname "$0")/.."
docker compose exec -T sco iris session IRIS -U SC <<'OS' | tee /tmp/basketguard-unit.log
set ^UnitTestRoot = "/opt/basketguard/tests/unit"
do ##class(%UnitTest.Manager).RunTest("", "/loadudl/recursive")
set id = $order(^UnitTest.Result(""), -1)
set (pass, fail) = 0
set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT m.TestCase->Name tc, m.Name meth, m.Status st, (SELECT COUNT(*) FROM %UnitTest_Result.TestAssert a WHERE a.TestMethod = m.ID) asserts FROM %UnitTest_Result.TestMethod m WHERE m.TestCase->TestSuite->TestInstance = ? ORDER BY m.ID", id)
while rs.%Next() { write $select(rs.st=1: "PASS ", 1: "FAIL "), rs.tc, ".", rs.meth, " (", rs.asserts, " checks)", ! set:rs.st=1 pass = pass + 1 set:rs.st'=1 fail = fail + 1 }
set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT a.TestMethod->TestCase->Name tc, a.TestMethod->Name meth, a.Description d FROM %UnitTest_Result.TestAssert a WHERE a.Status = 0 AND a.TestMethod->TestCase->TestSuite->TestInstance = ?", id)
while rs.%Next() { write "  failed: ", rs.tc, ".", rs.meth, ": ", rs.d, ! }
write !, "UNIT RESULT: ", pass, " passed, ", fail, " failed", !
halt
OS
grep -q "UNIT RESULT: [1-9][0-9]* passed, 0 failed" /tmp/basketguard-unit.log || { echo "Unit tests failed."; exit 1; }
echo "UNIT TESTS OK"

# Build and exercise a disposable copy of the public demo image. No shared data.
echo "Checking the Developer Cloud image in CI"
docker build -t basketguard-cloud-ci .
docker run -d --name basketguard-cloud-ci -p 127.0.0.1:42774:52773 basketguard-cloud-ci
trap 'docker rm -f basketguard-cloud-ci >/dev/null 2>&1 || true' EXIT
for i in $(seq 1 60); do
  if curl -fsS http://127.0.0.1:42774/api/basketguard/health >/dev/null; then break; fi
  sleep 3
done
docker exec -i basketguard-cloud-ci iris session IRIS -U SC <<'OS'
set sc=##class(BasketGuard.Installer).CloudStart() write !,"CLOUD START:",sc,!
halt
OS
python3 - <<'PY'
import json,time,urllib.request,urllib.error
base='http://127.0.0.1:42774'
def call(path, body=None):
    req=urllib.request.Request(base+path,data=None if body is None else json.dumps(body).encode(),headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=60) as r:
        return json.load(r)
a='/api/basketguard'
assert call(a+'/health')['status']=='ok'
try:
    urllib.request.urlopen(base+'/api/SC/scdata/v1/issues',timeout=10)
except urllib.error.HTTPError as ex:
    assert ex.code in (401,403), ex.code
else:
    raise AssertionError('SCO management data did not require authentication')
call(a+'/humidity/poll?source=file',{})
def ready(uid=None):
    for _ in range(60):
        d=call(a+'/decisions')
        for card in d['open']:
            if card['kind']=='zone' and (uid is None or uid==card['uid']) and card['analysis']['status']=='ready':
                return card
        time.sleep(2)
    raise AssertionError('Zone did not reach ready state: '+str(d)[:800])
def decide(c):
    reply=call(a+'/decisions/'+c['uid'],{'option':'1','why':'Disposable cloud image smoke test'})
    for _ in range(45):
        d=call(a+'/decisions')
        item=next((x for x in d['done'] if x['issue']==c['uid']),None)
        if item:
            assert item['changedFields'] if 'changedFields' in item else item['changes'], item
            print('CLOUD DECIDE:',item['path'],item['decidedBy'])
            return
        time.sleep(2)
    raise AssertionError('Cloud choice did not finish '+str(reply)+str(d)[:1200])
card=ready()
decide(card)
undone=call(a+'/decisions/'+card['uid']+'/undo',{})
assert undone['undone'] and undone['reopenedIssue']
decide(ready(undone['reopenedIssue']))
assert call(a+'/demo/reset',{})['reset']
assert not call(a+'/decisions')['done']
print('CLOUD SMOKE OK: anonymous decide -> undo -> decide -> reset; protected SCO still requires authentication')
PY
