"""Monday shift plan: fit the recommended decisions into the crew and the clock.

The recommended options of the three problems add up to more work than one shift holds.
This plan turns them into timed tasks for the crew Sam has today, in order of deadline and
then of dollars protected per crew-hour, and says plainly what does not fit and what waiting
leaves exposed. Crew size, shift length and the work rates are assumptions Sam can
change; the contest data has no labour data.
"""
from datetime import datetime, timedelta

from basketguard_decisions import LOCAL_RECOVERY, MOVE_UNITS_PER_HOUR, PULL_UNITS_PER_HOUR, expiry_lots
from basketguard_logic import LOCAL, PULLED, dt, money, unit_costs, usd

WAREHOUSE_UTC_OFFSET = -5   # America/New_York in December
SHIFT_START_HOUR = 8        # warehouse time
CHASE_HOURS = 1.0           # one call to the supplier, the same hour the decision card shows


def wh(utc):
    """A UTC time as warehouse time."""
    return utc + timedelta(hours=WAREHOUSE_UTC_OFFSET)


def clock(t):
    return t.strftime("%a %-I:%M %p").replace(":00 ", " ")


def tasks_for(q, brief, plan, cases, as_of, window_days, shift_start, next_shift):
    """Every task of the recommended options, with crew-hours, deadline (warehouse time),
    the dollars it protects and the modeled value exposed if it waits."""
    out = []
    rec = {c["kind"]: next((o for o in c["options"] if o["recommended"]), None) for c in cases}
    short = rec.get("shortage")
    if short and brief.get("shortages"):
        s = brief["shortages"][0]
        a = short["action"]
        call = a.get("type") == "expedite"
        label = ("Call %s about the late truck (requested arrival today)" % a.get("supplier") if call
                 else "Order %s extra %s from %s" % (format(int(a.get("units") or s["unitsShort"]), ","), s["name"], a.get("supplier")) if a.get("type") == "buy"
                 else "Tell the stores their %s orders wait for the next delivery" % s["ordersAtRisk"])
        out.append({"kind": "shortage", "task": label, "hours": CHASE_HOURS, "deadline": shift_start + timedelta(hours=1),
                    "protects": money(s["valueAtRisk"]), "why": "%s store orders are already late" % s["ordersAtRisk"],
                    "waitCost": money(s["valueAtRisk"]),
                    "waitWhy": "the store orders are already waiting; the earlier arrival is not confirmed",
                    **({"reservedRole": "Supplier follow-up", "reservedWorkers": 1} if call else {})})
    zone = rec.get("zone")
    if zone and zone["action"].get("moves") in ("all", "worst"):
        moves = plan["moves"] if zone["action"]["moves"] == "all" else [m for m in plan["moves"] if m["overBy"] >= 15]
        peaks = {z["zoneId"]: z.get("peakAt") for z in plan.get("zones", [])}
        for m in moves:
            peak = dt(peaks.get(m["fromZone"]))
            deadline = wh(peak) - timedelta(hours=1) if peak else next_shift
            out.append({"kind": "zone", "task": "Move %s %s from %s to %s" % (format(m["unitsToMove"], ","), m["name"], m["fromZoneName"], m["toZoneName"]),
                        "hours": round(m["unitsToMove"] / MOVE_UNITS_PER_HOUR, 2), "deadline": deadline,
                        "protects": money(m["value"]), "why": "%s reaches %s%% before %s; %s" % (m["fromZoneName"], m["fromPeakRH"], clock(deadline + timedelta(hours=1)), m["whatGoesWrong"].lower()),
                        "waitCost": money(m["value"]) if deadline < next_shift else 0.0,
                        "waitWhy": "the damp peak comes before the next shift" if deadline < next_shift else "the peak is after the next shift starts"})
    exp = rec.get("expiry")
    if exp:
        costs = unit_costs(q)
        lots = expiry_lots(q, as_of, window_days)
        names = {u: n for u, n in q("SELECT %EXACT(uid), name FROM SC_Data.Product") if n}
        a = exp["action"]
        for x in sorted(lots, key=lambda x: (x["days"], -x["quantity"])):
            value = x["quantity"] * costs.get(x["item"], 0)
            if x["days"] <= 0 and a.get("pull") and x["status"] != PULLED:
                out.append({"kind": "expiry", "task": "Pull expired %s, %s units" % (names.get(x["item"], x["item"]), format(int(x["quantity"]), ",")), "lot": x["lot"],
                            "hours": round(x["quantity"] / PULL_UNITS_PER_HOUR, 2), "deadline": shift_start + timedelta(hours=4),
                            "protects": 0.0, "why": "expired stock must not reach a store basket",
                            "waitCost": 0.0, "waitWhy": "no extra loss, but the lot stays where pickers can reach it"})
            elif x["days"] > 0 and a.get("local") and x["status"] not in (PULLED, LOCAL):
                expires = datetime.combine(dt(as_of).date() + timedelta(days=x["days"]), datetime.min.time()) + timedelta(hours=SHIFT_START_HOUR)
                recover = value * LOCAL_RECOVERY
                out.append({"kind": "expiry", "task": "Send %s, %s units, to a local outlet" % (names.get(x["item"], x["item"]), format(int(x["quantity"]), ",")), "lot": x["lot"],
                            "hours": round(x["quantity"] / PULL_UNITS_PER_HOUR, 2), "deadline": expires,
                            "protects": money(recover), "why": "expires in %d day%s; a local sale brings back about half its cost" % (x["days"], "" if x["days"] == 1 else "s"),
                            "waitCost": money(recover) if expires <= next_shift + timedelta(days=1) else 0.0,
                            "waitWhy": "it expires before a local outlet could sell it" if expires <= next_shift + timedelta(days=1) else "it still has days to sell"})
    return out


def plan_shift(q, brief, plan, cases, as_of, window_days, crew=6, hours=8):
    crew = max(1, min(int(crew), 50))
    hours = max(1.0, min(float(hours), 12.0))
    day0 = dt(as_of).date()
    shift_start = datetime.combine(day0, datetime.min.time()) + timedelta(hours=SHIFT_START_HOUR)
    shift_end = shift_start + timedelta(hours=hours)
    next_shift = shift_start + timedelta(days=1)
    capacity = crew * hours
    tasks = tasks_for(q, brief, plan, cases, as_of, window_days, shift_start, next_shift)
    # Deadline first, then the dollars each crew-hour protects.
    order = sorted(tasks, key=lambda t: (t["deadline"].date() > day0, t["deadline"], -(t["protects"] / max(t["hours"], 0.01))))
    call = next((t for t in order if t.get("reservedRole")), None)
    reserved = call["hours"] if call else 0.0
    # One crew member makes the whole call. Other workers may move stock in parallel.
    # Preserve the same overall crew-hours and ordering among divisible tasks.
    free_during_call = (crew - 1) * reserved
    flex_capacity = capacity - reserved

    def flex_time(work, starting=False):
        if reserved and crew > 1 and (work < free_during_call or (not starting and work <= free_during_call)):
            return shift_start + timedelta(hours=work / (crew - 1))
        return shift_start + timedelta(hours=reserved + (work - free_during_call) / crew)

    used, today, later = 0.0, [], []
    if call:
        end = shift_start + timedelta(hours=reserved)
        today.append(dict(call, start=shift_start, end=end, late=end > call["deadline"]))
    for t in order:
        if t is call:
            continue
        if used + t["hours"] <= flex_capacity + 1e-9:
            start = flex_time(used, starting=True)
            used += t["hours"]
            end = flex_time(used, starting=True)
            today.append(dict(t, start=start, end=end, late=end > t["deadline"]))
        else:
            later.append(t)
    wait_cost = sum(t["waitCost"] for t in later)
    def show(t):
        r = {k: v for k, v in t.items() if k not in ("deadline", "start", "end")}
        r["hours"] = round(t["hours"], 1)
        utc = lambda x: (x - timedelta(hours=WAREHOUSE_UTC_OFFSET)).strftime("%Y-%m-%dT%H:%M:%SZ")
        r["deadline"], r["deadlineAt"], r["deadlineUtc"] = clock(t["deadline"]), t["deadline"].strftime("%Y-%m-%d %H:%M:%S"), utc(t["deadline"])
        if "start" in t:
            r["start"], r["end"] = clock(t["start"]), clock(t["end"])
            r["startAt"], r["endAt"] = t["start"].strftime("%Y-%m-%d %H:%M:%S"), t["end"].strftime("%Y-%m-%d %H:%M:%S")
            r["startUtc"], r["endUtc"] = utc(t["start"]), utc(t["end"])
        return r
    need = sum(t["hours"] for t in tasks)
    later_hours = round(sum(t["hours"] for t in later), 1)
    # What the crew does today, by kind of work: what a shift lead hands out at 8 AM.
    labels = {"shortage": "Call the supplier", "zone": "Move stock to dry zones", "pull": "Pull expired lots off the pick face", "local": "Send lots to local outlets"}
    groups = {}
    for t in today:
        key = t["kind"] if t["kind"] != "expiry" else ("pull" if t["task"].startswith("Pull") else "local")
        g = groups.setdefault(key, {"work": labels[key], "tasks": 0, "hours": 0.0, "protects": 0.0, "finishBy": t["deadline"], "doneAt": t["end"]})
        if t.get("reservedRole"):
            g["reservedRole"] = t["reservedRole"]
            g["reservedWorkers"] = t["reservedWorkers"]
        g["tasks"] += 1; g["hours"] += t["hours"]; g["protects"] += t["protects"]
        g["finishBy"] = min(g["finishBy"], t["deadline"]); g["doneAt"] = max(g["doneAt"], t["end"])
    by_kind = [{**({"reservedRole": g["reservedRole"], "reservedWorkers": g["reservedWorkers"]} if g.get("reservedRole") else {}),
                "work": g["work"], "tasks": g["tasks"], "hours": round(g["hours"], 1), "people": round(g["hours"] / hours, 1),
                "finishBy": clock(g["finishBy"]), "doneBy": clock(g["doneAt"]), "protects": money(g["protects"])}
               for g in sorted(groups.values(), key=lambda g: g["finishBy"])]
    headline = ("Your crew of %d for %g hours (%g crew-hours) fits all %d tasks, %g hours of work." % (crew, hours, capacity, len(tasks), round(need, 1))
                if not later else
                "Your crew of %d for %g hours (%g crew-hours) fits %d of %d tasks. %d task%s (%g crew-hours) wait for the next shift; %s."
                % (crew, hours, capacity, len(today), len(tasks), len(later), "" if len(later) == 1 else "s",
                   later_hours,
                   "%s in modeled order or stock value exposed (not a loss)" % usd(wait_cost) if wait_cost >= 1 else "no modeled value exposure added"))
    return {"asOf": as_of, "crew": crew, "hoursPerPerson": hours, "crewHours": capacity,
            "shiftStart": clock(shift_start), "shiftEnd": clock(shift_end), "timesAre": "warehouse time, America/New_York",
            "workNeededHours": round(need, 1), "headline": headline,
            "byKind": by_kind, "today": [show(t) for t in today], "nextShift": [show(t) for t in later],
            "nextShiftHours": later_hours, "protectedToday": money(sum(t["protects"] for t in today)), "waitCost": money(wait_cost),
            "lateTasks": sum(1 for t in today if t["late"]),
            "assumptions": "Crew, shift length and work rates are assumptions you can change: a crew member moves %d units an hour between zones and tags and moves %d units an hour off the pick face; one crew member handles the full %g-hour supplier call. The contest data has no labour data."
                           % (MOVE_UNITS_PER_HOUR, PULL_UNITS_PER_HOUR, CHASE_HOURS)}
