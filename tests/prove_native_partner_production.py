"""Disposable SCO Production proof; never installed by BasketGuard or exposed by HTTP."""
from pathlib import Path
import importlib.util
import json
import os
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = Path(os.environ["BASKETGUARD_UBL_SCHEMA"])
FIXTURE = ROOT / "tests/fixtures/partner/revise-eta.xml"
SHIP = "99571a54-2447-4517-bc51-04cd31d803c3"

# Request and response bodies are persisted by the interoperability journal.
# They deliberately have no fields for XML, preview proof, identity or credentials.
CLASSES = {
    "Request": """
Class BasketGuard.Proof.Despatch.Request Extends Ens.Request
{
Property Correlation As %String(MAXLEN = 80);
}
""",
    "Reply": """
Class BasketGuard.Proof.Despatch.Reply Extends Ens.Response
{
Property Correlation As %String(MAXLEN = 80);
Property Outcome As %String(MAXLEN = 16);
Property TraceSession As %String(MAXLEN = 32);
}
""",
    "Operation": """
Class BasketGuard.Proof.Despatch.Operation Extends Ens.BusinessOperation
{
Parameter ADAPTER = "";
Parameter INVOCATION = "InProc";

Method OnMessage(pRequest As Ens.Request, Output pResponse As Ens.Response) As %Status
{
    set pResponse = ##class(BasketGuard.Proof.Despatch.Reply).%New()
    set pResponse.Correlation = pRequest.Correlation
    set pResponse.TraceSession = ..%SessionId
    set pResponse.Outcome = "refused"
    quit:$namespace'="SC" $$$OK
    quit:##class(BasketGuard.Demo).Enabled() $$$OK
    set claim = $get(^||BGProofDespatch), token = pRequest.Correlation
    quit:(token="")||($listget(claim,1)'=token)||($listget(claim,2)'=$job)||($listget(claim,3)'=$username) $$$OK
    quit:($username="")||('$listfind($listfromstring($roles),"%All")) $$$OK
    kill ^||BGProofDespatch
    set r = ##class(BasketGuard.PartnerIntake).Run("apply",$listget(claim,4),$listget(claim,5))
    set:r.state="applied" pResponse.Outcome = "applied"
    quit $$$OK
}
}
""",
    "Service": """
Class BasketGuard.Proof.Despatch.Service Extends Ens.BusinessService
{
Parameter ADAPTER = "";

Method OnProcessInput(pInput As %RegisteredObject, Output pOutput As %RegisteredObject) As %Status
{
    quit ..SendRequestSync("BG Proof Despatch Receiver",pInput,.pOutput,25)
}

/// This is a proof only: register against the disposable local SCO production.
ClassMethod Install() As %Status
{
    if ($namespace'="SC")||##class(BasketGuard.Demo).Enabled() {
        quit $$$ERROR($$$GeneralError,"No public installation")
    }
    write !,"INSTALL: load SCO config",!
    set config = ##class(Ens.Config.Production).%OpenId("SC.Core.BP.SCDefaultProduction")
    if '$isobject(config) quit $$$ERROR($$$GeneralError,"SCO production missing")
    set found=0
    for i=1:1:config.Items.Count() {
        set n=config.Items.GetAt(i).Name
        if (n="BG Proof Despatch Intake")||(n="BG Proof Despatch Receiver") set found=1
    }
    if found quit $$$ERROR($$$GeneralError,"Proof production name already taken")
    for role="Intake","Receiver" {
        set item=##class(Ens.Config.Item).%New()
        set item.Name="BG Proof Despatch "_role
        set item.ClassName=$select(role="Intake":"BasketGuard.Proof.Despatch.Service",1:"BasketGuard.Proof.Despatch.Operation")
        set item.Enabled=1,item.PoolSize=$select(role="Intake":0,1:1)
        do config.Items.Insert(item)
    }
    write !,"INSTALL: save SCO config",!
    set sc=config.%Save() quit:$$$ISERR(sc) sc
    write !,"INSTALL: save SCO production class",!
    set sc=config.SaveToClass() quit:$$$ISERR(sc) sc
    write !,"INSTALL: activate SCO production items",!
    quit ##class(Ens.Director).UpdateProduction(10,1)
}

ClassMethod Route(payload As %String, confirmation As %String) As %DynamicObject
{
    if ($namespace'="SC")||($tlevel'=0)||##class(BasketGuard.Demo).Enabled() {
        quit {"state":"refused"}
    }
    if ($username="")||('$listfind($listfromstring($roles),"%All"))||($data(^||BGProofDespatch)) {
        quit {"state":"refused"}
    }
    if confirmation'?64AN quit {"state":"refused"}
    set preview = ##class(BasketGuard.PartnerIntake).Run("preview",payload)
    if (preview.state'="preview")||(preview.confirmation'=confirmation) quit {"state":"refused"}
    set token = $system.Util.CreateGUID()
    set sc = ##class(Ens.Director).CreateBusinessService("BG Proof Despatch Intake",.service)
    if $$$ISERR(sc) quit {"state":"not-dispatched"}
    set input=##class(BasketGuard.Proof.Despatch.Request).%New(),input.Correlation=token
    try {
        set ^||BGProofDespatch=$listbuild(token,$job,$username,payload,confirmation)
        set sc=service.ProcessInput(input,.output)
    } catch ex {
        set sc=ex.AsStatus()
    }
    kill ^||BGProofDespatch
    // On transport ambiguity the original native receipt is authoritative. Never auto-retry.
    if $$$ISERR(sc)||'$isobject($get(output)) quit {"state":"check-native-receipt"}
    if (output.Correlation'=token)||(output.TraceSession="") quit {"state":"check-native-receipt"}
    quit {"state":(output.Outcome),"session":(output.TraceSession),"correlation":(token),"receiptKey":(preview.key)}
}

/// Probe a journaled replay without staging an authorization for it.
ClassMethod Replay(correlation As %String) As %DynamicObject
{
    set sc=##class(Ens.Director).CreateBusinessService("BG Proof Despatch Intake",.service)
    if $$$ISERR(sc) quit {"state":"not-dispatched"}
    set input=##class(BasketGuard.Proof.Despatch.Request).%New(),input.Correlation=correlation
    set sc=service.ProcessInput(input,.output)
    if $$$ISERR(sc)||'$isobject($get(output)) quit {"state":"not-dispatched"}
    quit {"state":(output.Outcome),"session":(output.TraceSession)}
}

ClassMethod Trace(session As %Integer) As %DynamicArray
{
    set rows=[]
    set st=##class(%SQL.Statement).%ExecDirect(,"SELECT SourceConfigName,TargetConfigName,MessageBodyClassName,MessageBodyId FROM Ens.MessageHeader WHERE SessionId = ? ORDER BY ID",session)
    if '$isobject(st) quit rows
    while st.%Next() {
        set cls=st.%GetData(3),id=st.%GetData(4)
        set row={"source":(st.%GetData(1)),"target":(st.%GetData(2)),"bodyClass":(cls),"bodyId":(id)}
        if cls="BasketGuard.Proof.Despatch.Request" {
            set msg=##class(BasketGuard.Proof.Despatch.Request).%OpenId(id)
            if $isobject(msg) set row.correlation=msg.Correlation
        }
        if cls="BasketGuard.Proof.Despatch.Reply" {
            set msg=##class(BasketGuard.Proof.Despatch.Reply).%OpenId(id)
            if $isobject(msg) set row.correlation=msg.Correlation,row.outcome=msg.Outcome,row.session=msg.TraceSession
        }
        do rows.%Push(row)
    }
    quit rows
}
}
""",
}


def iris(command, prefixes=(), config_debug=False):
    p = subprocess.run(["docker", "compose", "exec", "-T", "sco", "iris", "session", "IRIS", "-U", "SC"],
                       cwd=ROOT, text=True, encoding="utf-8", errors="replace", input=command + '\nwrite !,"DONE-PROOF",!\nhalt\n',
                       capture_output=True, timeout=90, check=True)
    if "DONE-PROOF" not in p.stdout or re.search(r"(?m)^<", p.stdout):
        marker = re.findall(r"(?m)^<[A-Z][A-Z ]+>", p.stdout)
        detail = p.stdout[-2400:] if config_debug else marker
        raise AssertionError(("IRIS proof command did not finish normally", detail))
    return [s for s in p.stdout.splitlines() if s.startswith(prefixes)]


def decode(command):
    rows = iris(command + ' write !,"PROOF-RESULT:",r.%ToJSON(),!', ("PROOF-RESULT:",))
    assert len(rows) == 1, "Expected one structured local proof result"
    return json.loads(rows[0].split(":", 1)[1])


def facts():
    return iris('set st=##class(%SQL.Statement).%ExecDirect(,"SELECT s.uid,s.status,s.estimatedTimeOfArrival,s.actualTimeOfArrival,'
                's.requestedTimeOfArrival,s.committedTimeOfArrival,s.notifyCarrier,l.purchaseOrderLineId,l.quantityShipped '
                'FROM SC_Data.SupplyShipment s JOIN SC_Data.SupplyShipmentLine l ON l.supplyShipmentId=s.uid WHERE s.uid=?","'
                + SHIP + '") while st.%Next() { write "NATIVE:" for i=1:1:9 { write st.%GetData(i),"|" } write ! }',
                ("NATIVE:",))


def native_trace(session):
    assert re.fullmatch(r"[0-9]+", session), "Expected numeric native trace session ID"
    return decode('set r=##class(BasketGuard.Proof.Despatch.Service).Trace(' + session + ')')


def main():
    spec = importlib.util.spec_from_file_location("local_intake", ROOT / "scripts/partner_intake.py")
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    with tempfile.TemporaryDirectory(prefix=".proof-despatch-", dir=ROOT) as tmp:
        folder = Path(tmp)
        folder.chmod(0o755)  # The mounted SCO container uses its own Unix UID.
        for name, cls in CLASSES.items():
            (folder / (name + ".cls")).write_text(cls.strip() + "\n", encoding="utf-8")
        import_path = "/opt/basketguard/" + folder.name
        # Load each explicit file. Directory-loader success can mean that no
        # files were selected; require the corresponding compiled class too.
        for name in CLASSES:
            class_name = "BasketGuard.Proof.Despatch." + name
            result = iris(f'set s=$system.OBJ.Load("{import_path}/{name}.cls","ck-d") write !,"COMPILE:",+s,! '
                          'if $system.Status.IsError(s) do $system.Status.DisplayError(s)\n'
                          f'write !,"COMPILED:",##class(%Dictionary.CompiledClass).%ExistsId("{class_name}"),!',
                          ("COMPILE:", "COMPILED:", "ERROR", "Compiling", "ERROR #"), config_debug=True)
            assert "COMPILE:1" in result and "COMPILED:1" in result, (name, result)
        result = iris('set s=##class(BasketGuard.Proof.Despatch.Service).Install() write !,"CONFIG:",+s,! '
                      'if $system.Status.IsError(s) do $system.Status.DisplayError(s)',
                      ("CONFIG:", "ERROR", "ERROR #"), config_debug=True)
        assert "CONFIG:1" in result, result
        payload = cli.schema_validate(FIXTURE, SCHEMA)
        invalid = folder / "bad.xml"
        invalid.write_text(FIXTURE.read_text().replace("UBLVersionID", "NonUBLTag"), encoding="utf-8")
        try:
            cli.schema_validate(invalid, SCHEMA)
        except ValueError:
            print("PASS malformed UBL rejected by existing official XSD validation", flush=True)
        else:
            raise AssertionError("Invalid fixture passed XSD validation")

    iris('set ^BasketGuard("partnerIntakeEnabled")=1,^BasketGuard("partnerIntakeBuyer")="CRUNCHCO-DEMO",^BasketGuard("asOf")="2026-12-15 08:00:00"')
    before = facts()
    assert len(before) == 1 and "2026-12-15" in before[0]
    proof = cli.run("preview", payload)
    assert proof["mode"] == "update" and facts() == before
    route = 'set r=##class(BasketGuard.Proof.Despatch.Service).Route("' + payload + '","'
    assert decode(route + '")')["state"] == "refused" and facts() == before
    good = decode(route + proof["confirmation"] + '")')
    assert good["state"] == "applied" and good["receiptKey"] == proof["key"], good
    good["session"] = str(good["session"])
    after = facts()
    x, y = before[0].split("|"), after[0].split("|")
    assert len(after) == 1 and "2026-12-22" in y[2] and x[:2]+x[3:] == y[:2]+y[3:]
    receipt = cli.run("show", good["receiptKey"])
    assert receipt["state"] == "applied" and receipt["documentSha256"] and receipt["appliedBy"]
    # The named caller and receiver and the two exact typed bodies must appear in the *native* journal.
    trace = native_trace(good["session"])
    assert len(trace) == 2 and all(row.get("correlation") == good["correlation"] for row in trace), trace
    request, reply = trace
    assert request["source"] == "BG Proof Despatch Intake" and request["target"] == "BG Proof Despatch Receiver", trace
    assert request["bodyClass"] == "BasketGuard.Proof.Despatch.Request" and reply["bodyClass"] == "BasketGuard.Proof.Despatch.Reply", trace
    assert reply.get("outcome") == "applied" and str(reply.get("session")) == good["session"], trace
    assert decode(route + proof["confirmation"] + '")')["state"] == "refused"
    replay = decode('set r=##class(BasketGuard.Proof.Despatch.Service).Replay("' + good["correlation"] + '")')
    assert replay["state"] == "refused" and facts() == after and cli.run("show", good["receiptKey"]) == receipt
    undo = cli.run("undo", good["receiptKey"])
    assert undo["state"] == "undone" and facts() == before
    assert decode(route + proof["confirmation"] + '")')["state"] == "refused" and facts() == before
    # Only proof metadata with no content, confirmation, actor or external dispatch leaves the job.
    evidence = {"result": "exact native estimate updated once and undone",
                "session": good["session"], "correlation": good["correlation"],
                "messageLog": trace, "outboundDelivery": False,
                "syntheticShipment": SHIP, "oldEstimatedArrival": x[2], "newEstimatedArrival": y[2],
                "otherInspectedFieldsChanged": False, "undoRestoredBeforeImage": True,
                "scope": "disposable authenticated local SCO; not public demo; not a partner acknowledgment"}
    Path(os.environ["PRODUCTION_PROOF_OUTPUT"]).write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    print("PASS native trace request/reply, stale/no-proof, repeated document/replayed correlation, exact write and Undo", flush=True)


if __name__ == "__main__":
    main()
