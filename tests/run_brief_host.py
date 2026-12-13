"""Run the brief from the host against a running SCO (native driver)."""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))
import iris
from basketguard_logic import brief, scorecard

conn = iris.connect(os.environ.get("IRIS_HOST", "localhost"), 1972, "SC", os.environ.get("IRIS_USER", "superuser"), os.environ.get("IRIS_PASSWORD", "SYS"))
cur = conn.cursor()

def q(sql, *args):
    cur.execute(sql, list(args))
    return cur.fetchall()

as_of = sys.argv[1] if len(sys.argv) > 1 else "2026-12-14 08:00:00"
print(json.dumps(brief(q, as_of), indent=1, default=str))
