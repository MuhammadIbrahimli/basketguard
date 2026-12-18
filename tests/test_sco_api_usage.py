"""BasketGuard writes SCO issues only through SCO's published Issue API (BasketGuard.IssueApi,
datamodelAPI) and reads issue analyses only through the public SC.Data.Issue class.
This guard fails if code saves SC.Data.Issue directly or names SCO's internal classes again."""
import pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
bad = []
for f in sorted((ROOT / "src").rglob("*.cls")):
    text = f.read_text(encoding="utf-8")
    for n, line in enumerate(text.splitlines(), 1):
        code = line.split("//")[0]
        if code.lstrip().startswith("///"):
            continue
        if re.search(r"SC\.Data\.Issue\)\.%New\(", code):
            bad.append(f"{f.name}:{n}: creates SC.Data.Issue directly")
        if re.search(r"\b(issue|native|old)\.%Save\(", code):
            bad.append(f"{f.name}:{n}: saves an SCO issue directly")
        if re.search(r"SC[._]Core[._]Data[._]Internal", code):
            bad.append(f"{f.name}:{n}: names an internal SCO class")
        if re.search(r"(UPDATE|INSERT\s+INTO|DELETE\s+FROM)\s+SC_Data\.Issue", code, re.I):
            bad.append(f"{f.name}:{n}: writes SC_Data.Issue with SQL")
api = (ROOT / "src/BasketGuard/IssueApi.cls").read_text(encoding="utf-8")
if "datamodelAPI.impl).CreateIssue" not in api or "datamodelAPI.impl).UpdateIssue" not in api:
    bad.append("IssueApi.cls no longer calls SCO's CreateIssue/UpdateIssue")
for b in bad:
    print("FAIL", b)
if bad:
    sys.exit(1)
print("OK: every SCO issue write goes through the Issue API; no internal SCO classes named")
