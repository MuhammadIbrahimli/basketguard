/// Automatic, interactive API documentation for any %CSP.REST class
/// (InterSystems Community Idea DPI-I-767, "Automatically Expose Interactive API Documentation").
///
/// Nothing is written by hand: OpenAPI 3.0 is built at request time from the compiled
/// class, so the docs cannot drift from the code.
/// - paths, methods and path parameters come from the class's XData UrlMap;
/// - summaries, descriptions, query parameters and example bodies come from the doc comment
///   of the method each route calls. The first comment line may name the route with example
///   query values, e.g. "GET /lots/next/{item}?location=LOC-WARE-001&amp;asOf=2026-12-14 — text";
///   a JSON object on that line ("PUT /asof {...}") becomes the example request body;
///   a "Response: {...}" line gives an example answer, from which the response schema is inferred.
/// - nested Map entries (Forward to another REST class) are followed.
/// BasketGuard serves it at /api/basketguard/openapi.json and the explorer at /api/basketguard/docs.
Class BasketGuard.OpenAPI
{

/// OpenAPI 3.0.3 document (JSON string) for a compiled %CSP.REST class.
/// basePath is the web application path the class is mounted on.
ClassMethod SpecJSON(className As %String, basePath As %String = "", title As %String = "") As %String [ Language = python ]
{
    import iris, json, re
    import xml.etree.ElementTree as ET

    def xdata(cls):
        return iris.cls("BasketGuard.OpenAPI").UrlMapText(cls) or None

    def doc(cls, method):
        rows = list(iris.sql.exec("SELECT Description FROM %Dictionary.CompiledMethod WHERE parent = ? AND Name = ?", cls, method))
        return (rows[0][0] or "") if rows else ""

    def class_doc(cls):
        rows = list(iris.sql.exec("SELECT Description FROM %Dictionary.CompiledClass WHERE ID = ?", cls))
        return (rows[0][0] or "") if rows else ""

    def schema_of(v):
        # Response schema inferred from the example in the method's doc comment ("Response: {...}").
        if isinstance(v, bool):
            return {"type": "boolean"}
        if isinstance(v, int):
            return {"type": "integer"}
        if isinstance(v, float):
            return {"type": "number"}
        if isinstance(v, str):
            return {"type": "string"}
        if isinstance(v, list):
            return {"type": "array", "items": schema_of(v[0]) if v else {}}
        if isinstance(v, dict):
            return {"type": "object", "properties": {k: schema_of(x) for k, x in v.items()}}
        return {"nullable": True}

    paths, tags, seen = {}, [], set()

    def walk(cls, prefix):
        text = xdata(cls)
        if not text:
            return
        root = ET.fromstring(text)
        tag = cls.split(".")[-1]
        if tag not in [t["name"] for t in tags]:
            tags.append({"name": tag, "description": class_doc(cls).split("\n")[0]})
        for el in root:
            kind = el.tag.split("}")[-1]
            url = el.get("Url", "")
            if kind == "Map":
                walk(el.get("Forward"), prefix + re.sub(r"\(\?:/\.\*\)\?|/\*$", "", url))
                continue
            if kind != "Route":
                continue
            method, call = el.get("Method", "GET").lower(), el.get("Call", "")
            full = prefix + url
            path = re.sub(r":([A-Za-z0-9_]+)", r"{\1}", full) or "/"
            pnames = re.findall(r":([A-Za-z0-9_]+)", full)
            d = doc(cls, call).replace("\r", "")
            example = None
            at = d.find("Response:")
            if at >= 0:
                try:
                    example, end = json.JSONDecoder().raw_decode(d[at + 9:].lstrip())
                    d = d[:at]
                except ValueError:
                    example = None
            lines = [l.strip() for l in d.split("\n")]
            first = lines[0] if lines else ""
            rest = " ".join(l for l in lines[1:] if l)
            summary, query, body = call, [], None
            m = re.match(r"^(GET|POST|PUT|DELETE|PATCH)\s+(\S+)\s*(.*)$", first)
            if m:
                route_txt, tail = m.group(2), m.group(3)
                if tail.startswith("{"):
                    try:
                        body, end = json.JSONDecoder().raw_decode(tail)
                        tail = tail[end:]
                    except ValueError:
                        body = None
                qm = re.search(r"\[?\?([^\]\s]+)\]?", route_txt)
                if qm:
                    for pair in qm.group(1).split("&"):
                        k, _, v = pair.partition("=")
                        if k and k not in pnames:
                            query.append((k, v))
                summary = re.sub(r"^[\s—\-:;]+", "", tail).strip() or call
                summary = summary[:1].upper() + summary[1:]
            elif first:
                summary = first[:1].upper() + first[1:]
            opid = call if call not in seen else tag + "_" + call + "_" + method + re.sub(r"[^A-Za-z0-9]+", "_", path).rstrip("_")
            base_id, k = opid, 2
            while opid in seen:
                opid, k = base_id + "_" + str(k), k + 1
            seen.add(opid)
            op = {"operationId": opid, "tags": [tag], "summary": summary[:120],
                  "responses": {"200": {"description": "JSON", "content": {"application/json": {"schema": {"type": "object"}}}},
                                "401": {"description": "Missing or wrong credentials"}}}
            if example is not None:
                op["responses"]["200"] = {"description": "JSON (example trimmed to one item per list)",
                                          "content": {"application/json": {"schema": schema_of(example), "example": example}}}
            if summary != first or rest:
                op["description"] = (summary + (" " + rest if rest else "")).strip()
            params = [{"name": p, "in": "path", "required": True, "schema": {"type": "string"}} for p in pnames]
            params += [{"name": k, "in": "query", "required": False, "schema": {"type": "string"}, "example": v} for k, v in query]
            if params:
                op["parameters"] = params
            if method in ("post", "put", "patch"):
                op["requestBody"] = {"required": False, "content": {"application/json": {"schema": {"type": "object"}, **({"example": body} if body is not None else {})}}}
            if call in ("Dashboard", "Docs"):
                op["responses"]["200"] = {"description": "HTML page", "content": {"text/html": {"schema": {"type": "string"}}}}
            paths.setdefault(path, {})[method] = op

    walk(className, "")
    version = "unknown"
    try:
        # The installed IPM module's version, so the spec says which release answers.
        m = iris.cls("%ZPM.PackageManager.Developer.Module")._OpenId("basketguard")
        if m:
            version = str(m.VersionString)
    except Exception:
        pass
    if version == "unknown":
        try:
            # Installed from source (docker compose, the live demo): read module.xml in BasketGuard's home.
            home = iris.gref("^BasketGuard")["home"] or ""
            v = ET.parse(home.rstrip("/") + "/module.xml").getroot().find(".//Module/Version")
            if v is not None and v.text:
                version = v.text.strip() + " (from source)"
        except Exception:
            pass
    spec = {"openapi": "3.0.3",
            "info": {"title": title or className, "version": version,
                     "description": class_doc(className).replace("\n", " ") + " Generated from the compiled class at request time."},
            "servers": [{"url": basePath}],
            "tags": tags,
            "components": {"securitySchemes": {"basic": {"type": "http", "scheme": "basic"}}},
            "security": [{"basic": []}],
            "paths": paths}
    return json.dumps(spec, indent=1)
}

/// The XData UrlMap block of a compiled class, as text ("" if none).
ClassMethod UrlMapText(className As %String) As %String
{
    set x = ##class(%Dictionary.CompiledXData).%OpenId(className_"||UrlMap")
    quit:'$isobject(x) ""
    set text = ""
    do x.Data.Rewind()
    while 'x.Data.AtEnd { set text = text_x.Data.Read(32000) }
    quit text
}

/// Web application path that dispatches to a REST class in the current namespace ("" if none or no access).
ClassMethod AppPathFor(className As %String) As %String
{
    set ns = $namespace, path = ""
    try {
        new $namespace
        set $namespace = "%SYS"
        set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT Name FROM Security.Applications WHERE DispatchClass = ? AND NameSpace = ?", className, ns)
        set:rs.%Next() path = rs.Name
    } catch { }
    quit path
}

/// Is this a compiled %CSP.REST subclass? (only those can be documented)
ClassMethod IsRestClass(className As %String) As %Boolean
{
    quit:className="" 0
    quit:'##class(%Dictionary.CompiledClass).%ExistsId(className) 0
    quit $classmethod(className, "%Extends", "%CSP.REST")
}

}
