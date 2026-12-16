#!/usr/bin/env bash
# Runs the %UnitTest classes in tests/unit inside the running SCO container (after install.sh).
# Prints each test and exits non-zero if any assertion failed.
set -euo pipefail
cd "$(dirname "$0")/.."
docker compose exec -T sco iris session IRIS -U SC <<'OS' | tee /tmp/basketguard-unit.log
write "SCO contract probe (schema only)", !
set rs=##class(%SQL.Statement).%ExecDirect(,"SELECT TABLE_NAME,COLUMN_NAME,DATA_TYPE FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA='SC_Data' AND TABLE_NAME IN ('Issue','PurchaseOrder','PurchaseOrderLine','SupplyShipment','SupplyShipmentLine') ORDER BY TABLE_NAME,ORDINAL_POSITION")
while rs.%Next() { write rs.TABLE_NAME,".",rs.COLUMN_NAME," ",rs.DATA_TYPE,! }
set rs=##class(%SQL.Statement).%ExecDirect(,"SELECT Parent,Name,FormalSpec,ReturnType FROM %Dictionary.CompiledMethod WHERE (Parent = 'scbiAPI.impl' OR Parent LIKE 'SC.Core.%' OR Parent LIKE 'EnsLib.Workflow.%') AND (Name %MATCHES '*Workflow*' OR Name %MATCHES '*[iI]ssue*' OR Name %MATCHES '*[tT]ask*') ORDER BY Parent,Name")
while rs.%Next() { write rs.Parent,".",rs.Name,"(",rs.FormalSpec,") as ",rs.ReturnType,! }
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
