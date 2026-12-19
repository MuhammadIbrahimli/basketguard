#!/usr/bin/env bash
# Runs the %UnitTest classes in tests/unit inside the running SCO container (after install.sh).
# Prints each test and exits non-zero if any assertion failed.
set -euo pipefail
cd "$(dirname "$0")/.."
# Inside the sco container (docker compose exec sco bash /opt/basketguard/scripts/unit_tests.sh) run IRIS directly.
if command -v iris >/dev/null 2>&1 && ! command -v docker >/dev/null 2>&1; then RUN="iris session IRIS -U SC"; else RUN="docker compose exec -T sco iris session IRIS -U SC"; fi
$RUN <<'OS' | tee /tmp/basketguard-unit.log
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
