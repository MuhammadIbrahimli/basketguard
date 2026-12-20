// Runs the dashboard script against the live API with a tiny DOM stub (no browser needed).
// Usage: node tests/dashboard_smoke.js [baseUrl] [user:pass]
const fs = require("fs");
const base = process.argv[2] || "http://localhost:42773/api/basketguard";
const auth = "Basic " + Buffer.from(process.argv[3] || "superuser:SYS").toString("base64");
// The page is kept in parts and put together by the server (BasketGuard.API ServeFile).
const dir = __dirname + "/../dashboard/";
const html = fs.readFileSync(dir + "index.html", "utf8")
  .replace(/\/\*BG_FILE:([A-Za-z0-9_.\/-]+)\*\//g, (m, name) => fs.readFileSync(dir + name, "utf8"))
  .replace("/*BG_CASES*/", '<p class="muted">Loading…</p>');
const script = html.split("<script>")[1].split("</script>")[0];
const els = {};
const fakeNode = id => ({ id, innerHTML: "", textContent: "", value: "", onclick: null, dataset: {},
  querySelectorAll: () => [],
  append(child) { if (child.id) els[child.id] = child; },
  remove() { if (this.id) delete els[this.id]; }
});
const el = id => els[id] || (els[id] = fakeNode(id));
global.document = {
  getElementById: id => id === "briefCrew" ? els[id] || null : el(id),
  querySelectorAll: () => [], querySelector: () => null, createElement: () => fakeNode(),
  dispatchEvent: () => true
};
global.CSS = { escape: s => s };
global.location = { pathname: new URL(base).pathname + "/", hash: "" };
const assert = require("node:assert/strict");
const timingSource = script.slice(script.indexOf("const hours ="), script.indexOf("function workflowNote("));
const timing = new Function(timingSource + "\nreturn optionTiming;")();
assert.equal(timing("shortage", {name:"Buy extra",timeImpact:null})[0], "Lead time unknown");
assert.equal(timing("shortage", {name:"Buy extra",timeImpact:0})[0], "0 h");
assert.equal(timing("zone", {name:"Move stock",timeImpact:0.5})[0], "under 1 h");
// The shift brief reuses the current card and matching budget; absent or stale plans never promise a saved order.
const briefCode = script.slice(script.indexOf("function shiftBriefText("), script.indexOf("function renderShiftBrief("));
const shiftBrief = new Function("num", briefCode + "\nreturn shiftBriefText;")(n => String(n));
const asOf = "2026-12-14 08:00:00";
const current = {asOf, open:[{kind:"shortage", title:"Candy Canes short", atStake:1994.58, analysis:{options:[
  {name:"Chase Cocoa Ridge Chocolatiers' late truck", recommended:1, description:"A truck with 440 units was due Tue, Dec 8; it is now likely Tue, Dec 15. In SCO this records the requested arrival."}
]}}]};
const plan = {asOf, shortages:[{name:"Candy Canes", ordersAtRisk:23, valueAtRisk:1994.58}]};
const brief = shiftBrief(current, plan);
assert.match(brief.change, /440 units.*Dec 8.*Dec 15/);
assert.ok(brief.action.startsWith(current.open[0].analysis.options[0].name));
assert.match(brief.action, /Follow up with the supplier yourself.*requested arrival, not a message or confirmation/);
assert.doesNotMatch(brief.action, /ask for/, "no date is invented if the recommendation does not say");
const dated = {...current, open:[{...current.open[0], analysis:{options:[
  {...current.open[0].analysis.options[0], description:"In SCO this records the requested arrival (Mon, Dec 14) on the truck."}
]}}]};
assert.match(shiftBrief(dated, plan).action, /ask for Mon, Dec 14.*not a message or confirmation/);
const buy = shiftBrief({asOf, open:[{...current.open[0], analysis:{options:[{name:"Buy 50 units", recommended:1, description:"Buy units from another supplier."}]}}]}, plan);
assert.equal(buy.action, "Buy 50 units");
assert.equal(shiftBrief({asOf, open:[{...current.open[0], kind:"zone"}]}, plan).action, current.open[0].analysis.options[0].name);
assert.match(html, /id="partnerReplayLink" hidden><a href="#partnerReplay"/);
assert.match(html, /id="partnerReplay" tabindex="-1"/);
const replayCode = script.slice(script.indexOf("function syncPartnerReplayLink("), script.indexOf("async function loadInbound("));
const demoLinkHidden = new Function("STATIC", "demoBusy", "partnerReplayReady", "inboundHidden", replayCode + '\nconst e = {partnerReplayLink:{hidden:true},inboundDemo:{hidden:inboundHidden}}; const $ = id => e[id]; syncPartnerReplayLink(); return e.partnerReplayLink.hidden;');
assert.equal(demoLinkHidden(false, false, true, false), false);
assert.equal(demoLinkHidden(true, false, true, false), true);
assert.equal(demoLinkHidden(false, true, true, false), true);
assert.equal(demoLinkHidden(false, false, false, false), true);
assert.equal(demoLinkHidden(false, false, true, true), true);
assert.match(brief.orders, /23 orders wait.*\$1,994\.58.*not confirmed/);
assert.equal(brief.review, true);
assert.doesNotMatch(shiftBrief(current, {...plan, asOf:"2026-12-15"}).orders, /1994|1,994|23 orders/);
assert.doesNotMatch(shiftBrief(current, {...plan, shortages:[{name:"Other part", ordersAtRisk:23,valueAtRisk:1994.58}]}).orders, /23 orders/);
assert.equal(shiftBrief({open:[]}, plan).review, false);
assert.match(shiftBrief({open:[]}, plan).change, /No previous-shift comparison/);
assert.match(html, /href="#firstDecision" hidden>Review first decision/);
assert.match(html, /href="#shiftSec">Open the shift queue/);
assert.match(html, /Read the crew plan as JSON/);
const evidenceCode = script.slice(script.indexOf("function shiftTaskEvidence("), script.indexOf("async function loadShift("));
const taskEvidence = new Function("esc", evidenceCode + "\nreturn shiftTaskEvidence;")(s => String(s).replace(/</g, "&lt;"));
const taskRecord = {native:{issue:"SCO-issue-123", workflow:"waiting"}, workOrder:"WO-sample-001"};
assert.match(taskEvidence(taskRecord, false), /WO-sample-001.*planned, not executed/);
assert.match(taskEvidence(taskRecord, false), /SCO-issue-123.*SCO Workflow waiting.*href="#issue-SCO-issue-123"/);
assert.doesNotMatch(taskEvidence(taskRecord, true), /href=/);
assert.match(taskEvidence({}, false), /Proposed work.*not saved or executed.*No open SCO issue linked/);
assert.match(taskEvidence({native:{issue:"i", workflow:"fallback"}}, false), /No active Workflow Inbox task/);
assert.match(script, /SCO changes the truck’s requested arrival date only.*Undo restores the prior requested date/);
const lotCode = script.slice(script.indexOf("async function findLot("), script.indexOf("async function whatIf("));
(async () => {
  const nodes = {item:{value:"PARTX"}, asof:{value:""}, lot:{}};
  const lot = new Function("$", "get", "STATIC", "num", "esc", "fmtDay", "API", lotCode + "\nreturn findLot;")(
    id => nodes[id], async () => ({found:true, nextLot:{lot:"L1", quantity:50, uom:"EA", expirationDate:"2027-01-11", daysToExpiry:28}, pickZones:[{name:"Dock A",sharePct:60},{name:"Mezzanine C",sharePct:40}], summary:{shippableLots:1,shippableUnits:50,expiredLots:0,tooSoonLots:0}, shipWindowDays:21, skipped:[]}),
    false, String, String, String, "/api/basketguard");
  await lot();
  assert.match(nodes.lot.innerHTML, /Item-level.*Dock A \(60%\), Mezzanine C \(40%\).*does not identify this lot’s exact bin/);
})().catch(error => { console.error(error); process.exitCode = 1; });
// The HTML-first example is generated from the saved evidence, rather than a second set of numbers.
const {execFileSync} = require("node:child_process");
execFileSync("python3", [dir + "../scripts/build_shift_brief.py", "--check"]);
const initial = fs.readFileSync(dir + "brief-snapshot.html", "utf8");
assert.match(initial, /Saved contest example · 2026-12-14 08:00.*Not current warehouse state/);
assert.match(initial, /ask for Mon, Dec 14.*delivery is not confirmed/);
assert.match(initial, /23 orders wait .*\$1,994.58/);
assert.doesNotMatch(initial, /Review first decision/);
assert.match(fs.readFileSync(dir + "brief-links.html", "utf8"), /native-decision-proof\.md/);
assert.match(fs.readFileSync(dir + "../docs/index.html", "utf8"), /id="briefSnapshot"/);
const pairCode = script.slice(script.indexOf("async function loadDecisionPair("), script.indexOf("async function loadDecisions("));
function pairFixture(blocked = false) {
  let onDecisions, onMonday;
  const requests = {
    "/decisions": new Promise(resolve => { onDecisions = resolve; }),
    "/monday": new Promise((resolve, reject) => { onMonday = {resolve, reject}; })
  };
  const drawn = [], unavailable = [];
  const run = new Function("latestOnly", "get", "loadDecisions", "loadMonday", "demoBusy", "renderShiftBrief", "showBriefUnavailable", "invalidateBriefCrew", "document", "CustomEvent",
    pairCode + "\nreturn loadDecisionPair;")(() => () => true, p => requests[p], p => p.catch(() => {}), p => p.catch(() => {}),
    blocked, (d, m) => drawn.push([d, m]), message => unavailable.push(message), () => {}, {dispatchEvent() {}}, Event);
  return {onDecisions, onMonday, drawn, unavailable, run};
}
(async () => {
  const p = pairFixture(), work = p.run();
  p.onDecisions(current);
  await Promise.resolve();
  assert.deepEqual(p.drawn, [], "a partial response cannot replace the sample");
  p.onMonday.resolve(plan);
  await work;
  assert.deepEqual(p.drawn, [[current, plan]], "one matching pair replaces the complete brief");
  const late = pairFixture(), staggered = late.run();
  late.onDecisions(current);
  late.onMonday.resolve({...plan, asOf: "2026-12-15"});
  await staggered;
  assert.equal(late.drawn.length, 0);
  assert.match(late.unavailable[0], /do not match/);
  const failed = pairFixture(), rejected = failed.run();
  failed.onDecisions(current);
  failed.onMonday.reject(new Error("temporary"));
  await rejected;
  assert.equal(failed.drawn.length, 0);
  assert.match(failed.unavailable[0], /Could not confirm/);
  const busy = pairFixture(true), blocked = busy.run();
  busy.onDecisions(current);
  busy.onMonday.resolve(plan);
  await blocked;
  assert.equal(busy.drawn.length, 0, "blocked warehouses must stay on the sample");
})().catch(e => { console.error(e); process.exitCode = 1; });
console.log("SHIFT BRIEF OK");
const startupCode = script.slice(script.indexOf("let loadAllGeneration ="), script.indexOf('$("findLot").onclick'));
function loadingFixture(demoBusy = false, failCatalogOnce = false) {
  const events = [], pairs = [], batches = [], nodes = {}, retired = [];
  const queue = kind => new Promise((resolve, reject) => {
    events.push(kind);
    (kind === "decision pair" ? pairs : batches).push({resolve, reject});
  });
  const names = ["loadShift","loadChristmas","loadItems","findLot","loadHumidity","loadRevenue","loadTiles","loadZones","loadInbound","loadPartnerSample"];
  const load = new Function("wireSources", "loadDecisionPair", "loadDemoState", "demoBusy", ...names, "$", "esc", "latestOnly",
    startupCode + "\nreturn {load: loadAll, block: () => { demoBusy = true; }};")(() => {}, () => queue("decision pair"), () => { events.push("lease"); }, demoBusy,
    ...names.map(n => () => {
      if (n === "loadShift") return queue(n);
      events.push(n);
      if (n === "loadItems" && failCatalogOnce) {
        failCatalogOnce = false;
        throw new Error("catalog temporarily unavailable");
      }
    }), id => nodes[id] ||= {}, String, name => { retired.push(name); });
  return {events, pairs, batches, nodes, retired, load: load.load, block: load.block};
}
(async () => {
  const flush = () => new Promise(resolve => setImmediate(resolve));
  const startup = loadingFixture();
  const first = startup.load({initial:true});
  assert.deepEqual(startup.events, ["decision pair"], "fresh navigation already checked lease; no optional panel competes with the first action");
  startup.pairs[0].resolve();
  await flush();
  assert.deepEqual(startup.events, ["decision pair","loadShift","loadChristmas"]);
  startup.batches[0].reject(new Error("optional panel failed"));
  await first;
  assert.equal(startup.events.filter(n => n === "loadItems" || n === "findLot").length, 2);
  assert.ok(startup.events.includes("loadPartnerSample"), "a failed optional panel does not block later reads");

  const overlap = loadingFixture();
  const old = overlap.load({initial:true});
  overlap.pairs[0].resolve();
  await flush();
  const current = overlap.load();
  assert.deepEqual(overlap.retired, ["shift","shift"], "older shift reads invalidated synchronously");
  assert.equal(overlap.nodes.saveShift.disabled, true);
  assert.equal(overlap.nodes.removeShift.disabled, true);
  assert.deepEqual(overlap.events.slice(-2), ["decision pair","lease"], "a new decision and lease read do not wait for an older optional panel");
  overlap.pairs[1].resolve();
  await flush();
  assert.equal(overlap.batches.length, 1, "only one optional queue drains at a time");
  overlap.batches[0].resolve();
  await flush();
  assert.equal(overlap.batches.length, 2);
  overlap.batches[1].resolve();
  await Promise.all([old, current]);
  assert.equal(overlap.events.filter(n => n === "loadTiles").length, 1, "superseded batches are skipped");

  assert.equal(overlap.events.filter(n => n === "loadItems" || n === "findLot").length, 2,
    "the current refresh initializes the catalog after a superseded page startup");

  const failed = loadingFixture(false, true);
  const initial = failed.load({initial: true});
  failed.pairs[0].resolve();
  await flush();
  failed.batches[0].resolve();
  await initial;
  assert.equal(failed.events.filter(n => n === "findLot").length, 0);
  const retried = failed.load();
  failed.pairs[1].resolve();
  await flush();
  failed.batches[1].resolve();
  await retried;
  assert.equal(failed.events.filter(n => n === "loadItems").length, 2);
  assert.equal(failed.events.filter(n => n === "findLot").length, 1);

  const blocked = loadingFixture(true);
  const work = blocked.load();
  blocked.pairs[0].resolve();
  await work;
  assert.deepEqual(blocked.events, ["decision pair","lease"], "blocked warehouse stops optional reads");
  const leased = loadingFixture();
  const abandoned = leased.load({initial:true});
  leased.pairs[0].resolve();
  await flush();
  leased.block();
  leased.batches[0].resolve();
  await abandoned;
  assert.deepEqual(leased.events, ["decision pair","loadShift","loadChristmas"], "lease blocking mid-flight stops all further optional batches");
  const stateCode = script.slice(script.indexOf("async function loadDemoState("), script.indexOf("// A separate replay;"));
  let settle;
  const state = {sharedDemo: {hidden:true}, freshDemo:{hidden:true}};
  const read = new Function("STATIC", "$", "get", "latestOnly", "showDemoWait", "ageLabel",
    "let demoBusy = false;\n" + stateCode + "\nreturn {run: loadDemoState, block: () => { demoBusy = true; }};")(
    false, id => state[id], () => new Promise(resolve => { settle = resolve; }), () => () => true, () => {}, () => "");
  const preBlock = read.run();
  read.block();
  settle({shared:true, used:true});
  await preBlock;
  assert.equal(state.sharedDemo.hidden, true, "late unblocked lease cannot restore a blocked view");
  assert.equal(state.freshDemo.hidden, true, "late unblocked lease cannot restore reset controls");
  console.log("STARTUP ORDER OK");
})().catch(e => { console.error(e); process.exitCode = 1; });

// Two overlapping refreshes: only the newer one may draw its panel.
const seqHelpers = script.slice(script.indexOf("const loadSeq = {};"), script.indexOf("async function loadTiles()"));
const latestOnlyFixture = new Function(seqHelpers + "\nreturn latestOnly;")();
const olderLoad = latestOnlyFixture("christmas"), newerLoad = latestOnlyFixture("christmas");
assert.equal(olderLoad(), false, "an older refresh must not draw over a newer one");
assert.equal(newerLoad(), true, "the newest refresh draws");
assert.equal(latestOnlyFixture("monday")(), true, "panels are counted separately");
// Simulate SCO updating one card while a judge is typing in another.
const draftHelpers = script.slice(script.indexOf("function decisionDrafts("), script.indexOf("const submittedDecisions"));
const { decisionDrafts: captureDraftFixture, restoreDecisionDrafts: restoreDraftFixture } = new Function(draftHelpers + "\nreturn { decisionDrafts, restoreDecisionDrafts };")();
function draftCard(uid, why, options, selected) {
  const reason = { value: why, selectionStart: 2, selectionEnd: 5, selectionDirection: "forward",
    focus(opts) { this.focusOptions = opts; }, setSelectionRange(...range) { this.restoredRange = range; } };
  const radios = options.map(value => ({value, checked: value === selected}));
  return {dataset: {issue: uid}, reason, radios, querySelector: selector =>
    selector === ".decide input" ? reason : radios.find(radio => radio.checked),
    querySelectorAll: () => radios};
}
const prior = draftCard("shortage-1", "Use the earlier receipt", ["1", "2"], "2");
document.activeElement = prior.reason;
const drafts = captureDraftFixture({querySelectorAll: () => [prior]});
const same = draftCard("shortage-1", "", ["1", "2"], "1");
const newIssue = draftCard("shortage-2", "", ["1", "2"], "1");
restoreDraftFixture({querySelectorAll: () => [same, newIssue]}, drafts);
assert.equal(same.reason.value, "Use the earlier receipt");
assert.equal(same.radios[1].checked, true);
assert.deepEqual(same.reason.focusOptions, {preventScroll: true});
assert.deepEqual(same.reason.restoredRange, [2, 5, "forward"]);
assert.equal(newIssue.reason.value, "");
assert.equal(newIssue.radios[1].checked, false);
const optionRemoved = draftCard("shortage-1", "", ["1"], "1");
restoreDraftFixture({querySelectorAll: () => [optionRemoved]}, drafts);
assert.equal(optionRemoved.radios[0].checked, true);
assert.equal(optionRemoved.reason.value, "Use the earlier receipt");
delete document.activeElement;
console.log("DECISION DRAFTS OK");
// Judge proof must join actual inserted Planned headers to their native lines.
const proofSource = script.slice(script.indexOf("function plannedDispatchProof("), script.indexOf("function decisionRecord("));
const renderProofFixture = new Function("esc", proofSource + "\nreturn plannedDispatchProof;")(
  s => String(s).replace(/[<>]/g, c => c === "<" ? "&lt;" : "&gt;")
);
const shipmentField = (table, id, field, value, old = null) => ({table: "SC_Data." + table, id, field, old, new: value});
const header = (id, uid, status, old = null) => [shipmentField("SalesShipment", id, "uid", uid, old), shipmentField("SalesShipment", id, "status", status, old)];
const line = (id, uid, order) => [shipmentField("SalesShipmentLine", id, "salesShipmentId", uid), shipmentField("SalesShipmentLine", id, "salesOrderId", order)];
const receipt = [...header("1", "P-1", "Planned"), ...header("2", "P-2", "Planned"), ...header("3", "S-3", "Shipped"),
  ...header("4", "U-4", "Planned", "existing"), ...line("5", "P-1", "<A>"), ...line("6", "P-1", "<A>"),
  ...line("7", "P-2", "B"), ...line("8", "S-3", "SHIPPED"), ...line("9", "U-4", "UPDATED"), ...line("10", "MISSING", "ORPHAN")];
const shownProof = renderProofFixture(receipt, false);
assert.match(shownProof, /Planned dispatch recorded for 2 store orders/);
assert.match(shownProof, /&lt;A&gt;<\/b> · SCO shipment P-1/);
assert.match(shownProof, /<b>B<\/b> · SCO shipment P-2/);
assert.equal((shownProof.match(/&lt;A&gt;/g) || []).length, 1);
assert.doesNotMatch(shownProof, /SHIPPED|UPDATED|ORPHAN|<A>/);
assert.match(renderProofFixture(receipt, true), /Undone: Planned dispatch.*These links were removed by Undo\./s);
assert.equal(renderProofFixture(line("5", "P-1", "A"), false), "");
console.log("Planned dispatch receipt proof passed");
// The static snapshot never fetches receipt state nor exposes a replay button.
const inboundSource = script.slice(script.indexOf("async function loadInbound("), script.indexOf("async function loadAll("));
const staticElement = {hidden: true};
let staticInboundCalls = 0;
const staticLoadInbound = new Function("STATIC", "demoBusy", "$", "get", inboundSource + "\nreturn loadInbound;")(
  true, false, () => staticElement, () => { staticInboundCalls++; return {}; });
staticLoadInbound().then(() => { assert.equal(staticInboundCalls, 0); assert.equal(staticElement.hidden, true); });
const partnerSource = script.slice(script.indexOf("async function loadPartnerSample("), script.indexOf("async function loadAll("));
const staticPartner = new Function("STATIC", "demoBusy", "get", partnerSource + "\nreturn loadPartnerSample;")(
  true, false, () => { throw new Error("Static snapshot tried to preview the public partner despatch"); });
staticPartner().catch(e => { console.error(e); process.exitCode = 1; });
const realFetch = fetch;
global.fetch = (url, opts = {}) => realFetch(new URL(url, base).href, Object.assign({}, opts, { headers: Object.assign({ Authorization: auth }, opts.headers || {}) }));
global.window = global;
eval(script);
setTimeout(() => {
  const errors = Object.values(els).filter(e => /class="err"|class="card err"/.test(e.innerHTML));
  const need = ["tiles", "cases", "shortages", "suppliers", "humidity", "revenue", "zones", "shift", "expiring", "lot", "item"];
  const empty = need.filter(k => !els[k] || els[k].innerHTML.length < 40);
  for (const k of need) console.log(k.padEnd(10), (els[k] ? els[k].innerHTML.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim() : "").slice(0, 160));
  console.log("header    ", el("asofText").textContent);
  console.log("lede      ", el("lede").textContent);
  console.log("christmas ", el("xmasLede").textContent, "|", el("xmasWhy").innerHTML);
  if (!/Christmas orders|No open store orders ask/.test(el("xmasLede").textContent)) { console.error("FAIL: Christmas Eve countdown missing:", el("xmasLede").textContent); process.exit(1); }
  if (errors.length || empty.length) { console.error("FAIL errors:", errors.map(e => e.id), "empty:", empty); process.exit(1); }
  // a refused date must be explained on the page, and the button must work again
  (async () => {
    el("asof").value = "2026-13-45";
    await el("applyAsof").onclick();
    const msg = el("asofText").textContent;
    console.log("bad date  ", msg.slice(0, 120));
    if (!/Date not changed: .*real date/.test(msg) || el("applyAsof").disabled) { console.error("FAIL: refused date not explained"); process.exit(1); }
    // what if the short part arrives: the panel shows which orders can ship
    if (el("whatif").hidden) { console.error("FAIL: what-if panel hidden while a part is short"); process.exit(1); }
    el("wiPart").value = (el("wiPart").innerHTML.match(/value="([^"]+)"/) || [])[1];
    await el("wiTry").onclick();
    const wi = el("wiOut").innerHTML.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim();
    console.log("what-if   ", wi.slice(0, 160));
    if (!/can ship|still wait|nothing changes/.test(wi) || /class="err"/.test(el("wiOut").innerHTML)) { console.error("FAIL: what-if answer missing"); process.exit(1); }
    console.log("DASHBOARD OK");
  })();
}, 6000);
