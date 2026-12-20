"""Defensive continuity test in a disposable, authenticated SCO CI container only."""
import re
import subprocess


def required_workflow_suite(base, api, call, check, issue):
    if base != "http://localhost:52773":
        raise AssertionError("Workflow fixture is restricted to the disposable container endpoint")
    uid = issue["uid"]
    if not re.fullmatch(r"[A-Za-z0-9{}-]{1,80}", uid):
        raise AssertionError("Unexpected native issue identifier")
    pick = next(o["number"] for o in issue["analysis"]["options"] if o["recommended"])
    target = api + "/decisions/" + uid

    def terminal(script):
        command = (f'set uid="{uid}", rs=##class(%SQL.Statement).%ExecDirect(,"SELECT ID FROM SC_Data.Issue WHERE uid = ?",uid)\n'
                   'if \'rs.%Next() halt\n'
                   'set i=##class(SC.Data.Issue).%OpenId(rs.ID),a=##class(BasketGuard.Decisions).LatestAnalysis(i),aid=a.%Id()\n')
        p = subprocess.run(["/usr/irissys/bin/iris", "session", "IRIS", "-U", "SC"],
                           input=command + script + '\nwrite !,"BG-FIXTURE-FINISHED",!\nhalt\n',
                           capture_output=True, text=True, timeout=30)
        if p.returncode or not re.search(r"^BG-FIXTURE-FINISHED\r?$", p.stdout, re.M) or "<" in p.stdout + p.stderr:
            raise AssertionError("Could not set safe native Workflow fixture")
        return p.stdout

    baseline = (call(api + "/zones?outdoorPeak=95"), call(api + "/asof"))
    before = call(api + "/decisions")[1].get("done", [])
    try:
        # Save only fixture metadata: the live SCO task is never answered by this test.
        terminal('set ^BasketGuard("ciWF",uid)=$listbuild(i.status,a.status,a.workflowId,$get(^BasketGuard("workflowEnabled"),"1"))\n'
                 'set i.status="open",a.status="completed",a.workflowId=""\n'
                 'set st=i.%Save() if $system.Status.IsError(st) halt\n'
                 'set st=a.%Save() if $system.Status.IsError(st) halt')
        variants = (
            ("pending", "Waiting for the required", ''),
            ("error", "could not be opened", 'set ^BasketGuard("workflowUnavailable",uid,aid)=1'),
            ("error", "could not be opened", 'set ^BasketGuard("workflowEnabled")=0'),
        )
        for status, message, command in variants:
            if command:
                terminal(command)
            shown = next(row for row in call(api + "/decisions")[1]["open"] if row["uid"] == uid)
            code, ans = call(target, "POST", {"option": str(pick), "why": "Disposable Workflow guard"})
            check("required Workflow refuses direct writes (" + command.partition("=")[0] + "): " + status,
                  shown["workflow"]["status"] == status and code == 409 and message in ans.get("error", "")
                  and (call(api + "/zones?outdoorPeak=95"), call(api + "/asof")) == baseline
                  and call(api + "/decisions")[1].get("done", []) == before,
                  (shown["workflow"], code, ans))
    finally:
        terminal('set f=$get(^BasketGuard("ciWF",uid)) if f="" halt\n'
                 'set i.status=$listget(f,1),a.status=$listget(f,2),a.workflowId=$listget(f,3),^BasketGuard("workflowEnabled")=$listget(f,4)\n'
                 'set st=i.%Save() if $system.Status.IsError(st) halt\n'
                 'set st=a.%Save() if $system.Status.IsError(st) halt\n'
                 'kill ^BasketGuard("workflowUnavailable",uid,aid),^BasketGuard("ciWF",uid)')
