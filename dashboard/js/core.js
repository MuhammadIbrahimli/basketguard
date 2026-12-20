// Shared helpers: formatting, the API call (live or saved snapshot), KPI tiles.
// Inlined into dashboard/index.html in this order (core, panels, decisions, demo) when the page is served.
const API = location.pathname.replace(/\/(dashboard)?$/, "").replace(/\/$/, "");
const $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const usd = v => "$" + Number(v || 0).toLocaleString("en-US", {minimumFractionDigits:0, maximumFractionDigits:0});
const num = v => Number(v || 0).toLocaleString("en-US");
const addDays = (s, n) => { const d = new Date(String(s).slice(0, 10) + "T12:00:00Z"); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
const whTime = s => new Date(String(s).replace(" ", "T") + "Z").toLocaleString("en-US", {timeZone: "America/New_York", weekday: "short", hour: "numeric"});
const fmtDay = s => { if (!s) return ""; const d = new Date(s.slice(0,10) + "T12:00:00"); const o = {weekday:"short", month:"short", day:"numeric"}; if (Math.abs(d - Date.now()) > 200 * 864e5) o.year = "numeric"; return d.toLocaleDateString("en-US", o); };
const fmtLong = s => new Date(s.slice(0,10) + "T12:00:00").toLocaleDateString("en-US", {weekday:"long", month:"long", day:"numeric", year:"numeric"});
const tag = (cls, text) => `<span class="tag ${cls}">${esc(text)}</span>`;
const SOURCE = {"open-meteo": "live Open-Meteo forecast", "open-meteo-replay": "Open-Meteo weather for the replayed days", "sample-file": "bundled sample forecast (made-up data, not today's weather)", "what-if": "what-if value"};
const sourceName = s => SOURCE[s] || s;
// Online demo: scripts/build_static_demo.py sets window.BG_STATIC and saves every GET answer as a file.
const STATIC = window.BG_STATIC || null;
let demoBusy = false;
const staticFile = path => "data/" + path.replace(/^\//, "").replace(/[^A-Za-z0-9]+/g, "_") + ".json";
// Bound reads through body parsing. Do not apply this deadline to writes: a cancelled
// POST/PUT/DELETE may still have taken effect on the server. Nothing is retried here.
const GET_DEADLINE_MS = 15000;
async function get(path, opts) {
  const read = (opts?.method || "GET").toUpperCase() === "GET";
  if (STATIC && !read) {
    alert("This is a read-only snapshot. To decide, check and reset, open the live demo at https://basketguard.developer.iris-cloud.app/ or install BasketGuard.");
    throw new Error("read-only demo");
  }
  const options = STATIC ? {...opts} : {credentials: "same-origin", cache: "no-store", ...opts};
  const callerSignal = options.signal, controller = read ? new AbortController() : null;
  const forwardAbort = () => controller.abort(callerSignal.reason);
  let timer, expired = false;
  if (controller) {
    if (callerSignal?.aborted) forwardAbort();
    else callerSignal?.addEventListener("abort", forwardAbort, {once: true});
    options.signal = controller.signal;
    timer = setTimeout(() => { expired = true; controller.abort(); }, GET_DEADLINE_MS);
  }
  const timeoutError = () => new Error("This read timed out. Reload to try again.");
  try {
    const r = await fetch(STATIC ? staticFile(path) : API + path, options);
    if (STATIC) {
      if (!r.ok) throw new Error(path + ": not in the snapshot");
      return await r.json();
    }
    if (r.status === 423) {
      const notice = await r.json();
      showDemoWait(notice);
      throw new Error(notice.error || "The live demo is reserved.");
    }
    if (!r.ok && r.status !== 404) {
      const why = await r.json().then(b => b.error || b.summary).catch(() => "");
      if (read && r.status === 503 && !why) throw new Error("This live read is temporarily unavailable (HTTP 503). Reload to try again.");
      throw new Error(why || path + ": HTTP " + r.status);
    }
    return await r.json();
  } catch (error) {
    if (expired) throw timeoutError();
    throw error;
  } finally {
    if (controller) {
      clearTimeout(timer);
      callerSignal?.removeEventListener("abort", forwardAbort);
    }
  }
}
async function kpi(name, expand) {
  const d = await get("/kpi/" + name + (expand ? "?expandDimension=" + expand : ""));
  return d.values || [];
}
function tile(label, value, cls, kpiName, badWord, target) {
  const word = {good: "On target", warn: "Watch", bad: badWord || "Off target"}[cls];
  return `<div class="kpi"><div class="l">${esc(label)}</div><div class="v">${value}</div>${word ? tag(cls, word) : ""}${target ? `<div class="k">Target: ${esc(target)}</div>` : ""}<div class="k">SCO Business KPI <span>${esc(kpiName)}</span></div></div>`;
}

// Two refreshes can overlap (the page load and the one after a decision).
// Only the newest request of each panel may draw, so an older, slower answer
// never paints yesterday's numbers over the new ones.
const loadSeq = {};
// Every receipt on the way for a short part, late trucks first, so the table and the
// headline name the same delivery.
function inboundList(rows, asOf) {
  if (!rows || !rows.length) return tag("bad", "none");
  const today = String(asOf || "").slice(0, 10);
  const late = r => r.type === "in transit" && r.eta && String(r.eta).slice(0, 10) < today;
  const sorted = rows.slice().sort((a, b) => (late(b) - late(a)) || String(a.eta || a.likely).localeCompare(String(b.eta || b.likely)));
  return sorted.slice(0, 3).map(r => `${esc(r.supplier)}, ${num(r.qty)} units<br><span class="muted">${late(r) ? "truck due " + fmtDay(r.eta) + ", late" : r.type === "in transit" ? "truck on the way" : "open order"}; likely ${fmtDay(r.likely)}${r.kmAway != null ? `; last seen ${num(r.kmAway)} km away` : ""}</span>`).join("<br>") +
    (rows.length > 3 ? `<br><span class="muted">and ${rows.length - 3} more</span>` : "");
}
function latestOnly(name) { const n = (loadSeq[name] = (loadSeq[name] || 0) + 1); return () => loadSeq[name] === n; }
