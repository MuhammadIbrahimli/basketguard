/// Read-only proof matching for the exact existing expiry Issue. Never runs SAM.
Class BasketGuard.NativeExpirySam
{
ClassMethod CurrentIssue() As %String
{
    set out={}, id=##class(BasketGuard.Decisions).OpenIssueId("expiry","BG-Expiry","LOC-WARE-001")
    quit:id="" out.%ToJSON()
    set issue=##class(SC.Data.Issue).%OpenId(id)
    quit:'$isobject(issue) out.%ToJSON()
    quit:(issue.status'="open")&&(issue.status'="workflow") out.%ToJSON()
    set a=##class(BasketGuard.Decisions).LatestAnalysis(issue)
    quit:'$isobject(a) out.%ToJSON()
    quit:(a.status'="completed")&&(a.status'="workflow") out.%ToJSON()
    set out.uid=issue.uid, out.caseKey=a.supportingData
    quit out.%ToJSON()
}

ClassMethod StatusJSON() As %String [ Language = python ]
{
    import iris, json, sys, time
    from hashlib import sha256
    from pathlib import Path

    def emit(state):
        return json.dumps({"status":state},separators=(",",":"))

    began = time.monotonic()
    try:
        home = Path(iris.gref("^BasketGuard")["home"])
        path = home / "dashboard/native-expiry-sam.v1.json"
        if not path.is_file() or path.stat().st_size > 12000:
            return emit("unavailable")
        proof = json.loads(path.read_text("utf8"))
        model = proof["model"]
        if model["kind"]!="expiry" or model["location"]!="LOC-WARE-001" or proof["sourceUnchanged"] is not True or proof["nativeWorkflowAndUndo"] is not True:
            return emit("unavailable")

        util = iris.cls("BasketGuard.Util")
        asof = str(util.AsOf())
        window = int(util._GetParameter("SHIPWINDOWDAYS"))
        if asof != model["asOf"] or window != model["windowDays"]:
            return emit("stale")

        lib = str(home / "python")
        if lib not in sys.path:
            sys.path.insert(0, lib)
        from basketguard_decisions import expiry_lots

        # Re-read data only. Same source projection as the disposable replay,
        # limited to the sample dashboard preview, never a native SAM computation.
        def q(sql, *params):
            rows = []
            for row in iris.sql.exec(sql, *params):
                if len(rows) >= 7500 or time.monotonic() - began > .45:
                    raise TimeoutError()
                rows.append(tuple(row))
            return rows

        lots = sorted(expiry_lots(q, asof, window), key=lambda lot:lot["uid"])
        source = {"asOf":asof,"shipWindow":window,"lots":lots}
        got = sha256(json.dumps(source,sort_keys=True,default=str).encode()).hexdigest()
        if got != model["sourceDigest"]:
            return emit("stale")
        issue = json.loads(iris.cls("BasketGuard.NativeExpirySam").CurrentIssue())
        if not issue.get("uid") or issue.get("caseKey") != model["caseKey"] or time.monotonic() - began > .45:
            return emit("unavailable")

        return json.dumps({"status":"matched","issueUid":issue["uid"],"caseKey":issue["caseKey"],
                           "result":proof,"milliseconds":round((time.monotonic()-began)*1000)},separators=(",",":"))
    except Exception:
        return emit("unavailable")
}
}
