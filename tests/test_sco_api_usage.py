"""Guard: how BasketGuard writes to SCO.

It fails the build if any code:
- writes an SC_Data table with SQL (INSERT / UPDATE / DELETE), in ObjectScript or Python;
- writes an SCO business record in the change journal other than through BasketGuard.DataApi,
  which calls SCO's published Data Model API (datamodelAPI.impl Create/Update/Delete...);
- creates or saves an SCO issue directly instead of through BasketGuard.IssueApi (CreateIssue/UpdateIssue);
- names an SCO class outside SC.Core.BP (production and business-process extension points),
  SC.Core.API (published API implementations), SC.Data (the public data classes), or the one
  documented exception, SC.Core.Util.IssueUtil.WorkflowActionStatus;
- saves an SCO object other than the issue analysis that SCO's analysis process hands over
  (README: "Where BasketGuard goes past SCO's published APIs").
"""
import pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
bad = []
ALLOWED_CORE = re.compile(r"SC\.Core\.(BP\.|API\.|Util\.IssueUtil\)\.WorkflowActionStatus\()")
SAVE_OK = re.compile(r"\b(analysis|a)\.%Save\(")          # the IssueAnalysis object SCO's analysis process owns


def lines(path):
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        yield n, line


for f in sorted((ROOT / "src").rglob("*.cls")):
    for n, line in lines(f):
        code = line.split("//")[0]
        if code.lstrip().startswith("///"):
            continue
        where = f"{f.name}:{n}"
        if re.search(r"(UPDATE|INSERT\s+INTO|DELETE\s+FROM)\s+SC_Data\.", code, re.I):
            bad.append(f"{where}: writes an SC_Data table with SQL")
        if re.search(r"SC\.Data\.Issue\)\.%New\(", code):
            bad.append(f"{where}: creates SC.Data.Issue directly")
        if re.search(r"\b(issue|native|old)\.%Save\(", code):
            bad.append(f"{where}: saves an SCO issue directly")
        for m in re.finditer(r"SC\.Core\.[A-Za-z.]+\)?\.?[A-Za-z%]*\(?", code):
            if not ALLOWED_CORE.match(code[m.start():]):
                bad.append(f"{where}: names SCO class {m.group(0)} outside the published API and BP extension points")
        if "%Save(" in code and re.search(r"SC\.Data\.", code) and not SAVE_OK.search(code):
            bad.append(f"{where}: saves an SCO data object directly")
core_calls = [f"{f.name}:{n}" for f in (ROOT / "src").rglob("*.cls") for n, l in lines(f) if "SC.Core.Util.IssueUtil" in l.split("//")[0] and not l.lstrip().startswith("///")]
if any(not c.startswith("Decisions.cls:") for c in core_calls):
    bad.append(f"SC.Core.Util.IssueUtil used outside Decisions.cls: {core_calls}")

for f in sorted((ROOT / "python").glob("*.py")):
    for n, line in lines(f):
        code = line.split("#")[0]
        if re.search(r"(UPDATE|INSERT\s+INTO|DELETE\s+FROM)\s+SC_Data\.", code, re.I):
            bad.append(f"{f.name}:{n}: writes an SC_Data table with SQL")

journal = (ROOT / "python/basketguard_journal.py").read_text(encoding="utf-8")
for op in ("Create", "Update", "Delete"):
    if f'self.api("{op}", table' not in journal:
        bad.append(f"basketguard_journal.py no longer sends SC_Data {op} through the Data API")
if 'iris.cls("BasketGuard.DataApi")' not in journal:
    bad.append("basketguard_journal.py no longer calls BasketGuard.DataApi")
dataapi = (ROOT / "src/BasketGuard/DataApi.cls").read_text(encoding="utf-8")
if '$classmethod("datamodelAPI.impl", method' not in dataapi:
    bad.append("DataApi.cls no longer calls SCO's datamodelAPI.impl")
api = (ROOT / "src/BasketGuard/IssueApi.cls").read_text(encoding="utf-8")
if "datamodelAPI.impl).CreateIssue" not in api or "datamodelAPI.impl).UpdateIssue" not in api:
    bad.append("IssueApi.cls no longer calls SCO's CreateIssue/UpdateIssue")
for b in bad:
    print("FAIL", b)
if bad:
    sys.exit(1)
print("OK: every SCO write goes through SCO's Data Model API or Issue API; only documented SCO extension points are named")
