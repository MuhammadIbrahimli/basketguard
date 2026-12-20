// Deterministic HTTP/browser-state fixture. No server, credentials or real writes.
// Run with Node 20+: node tests/loading_smoke.js
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const dir = __dirname + "/../dashboard/js/";
const core = fs.readFileSync(dir + "core.js", "utf8");
const decisions = fs.readFileSync(dir + "decisions.js", "utf8");
const briefSource = decisions.slice(decisions.indexOf("let briefCrewRevision ="), decisions.indexOf("async function loadDecisions("));
const shiftSource = decisions.slice(decisions.indexOf("async function loadShift("), decisions.indexOf("let briefCrewRevision ="));
const casesSource = decisions.slice(decisions.indexOf("function decisionDrafts("), decisions.indexOf("async function loadShift("))
  + decisions.slice(decisions.indexOf("async function loadDecisions("), decisions.indexOf("async function decide("));
const asOf = "2026-12-14 08:00:00";
const r = (value, status = 200) => ({status, ok: status < 400, json: async () => value});
function abortable(signal) {
  return new Promise((_, reject) => {
    if (signal.aborted) reject(signal.reason);
    else signal.addEventListener("abort", () => reject(signal.reason), {once: true});
  });
}
function fixture(handle, isStatic = false) {
  const requests = [], elements = new Map(), timers = new Map(), waits = [], alerts = [];
  let nextTimer = 1;
  const node = id => {
    if (!elements.has(id)) elements.set(id, {hidden: false, innerHTML: "", textContent: "", value: "", dataset: {}, remove() {}, querySelectorAll: () => []});
    return elements.get(id);
  };
  function createElement() {
    const element = {children: [], append(child) {
      this.children.push(child);
      if (child.id) elements.set(child.id, child);
    }, remove() { elements.delete(this.id); }};
    return element;
  }
  node("briefAction").append = child => { elements.set(child.id, child); };
  // This node, unlike the HTML's permanent IDs, only exists after an exact match.
  const findNode = id => id === "briefCrew" ? elements.get(id) : node(id);
  node("briefLive").hidden = true;
  const context = {
    AbortController, Event, CustomEvent: Event, location: {pathname: "/api/basketguard/"}, window: {BG_STATIC: isStatic || null},
    document: {getElementById: findNode, createElement, querySelectorAll: () => [], dispatchEvent: () => {}}, alert: text => alerts.push(text), showDemoWait: notice => waits.push(notice),
    fetch: async (url, opts) => { requests.push([url, opts]); return handle(url, opts); },
    setTimeout: (fn, ms) => { const id = nextTimer++; timers.set(id, {fn, ms}); return id; },
    clearTimeout: id => timers.delete(id),
    loadMonday: promise => promise.catch(() => {})
  };
  const methods = vm.runInNewContext(core + "\n" + briefSource + "\n" + shiftSource + "\nlet LEDE, pollTimer;\n" + casesSource + "\n({get,loadDecisionPair,loadDecisions,loadShift,showBriefUnavailable,GET_DEADLINE_MS})", context);
  return {node, findNode, requests, timers, waits, alerts, ...methods,
    deadline() {
      assert.ok(timers.size > 0, "expected at least one deadline");
      for (const {fn, ms} of [...timers.values()]) {
        assert.equal(ms, methods.GET_DEADLINE_MS);
        fn();
      }
    }};
}
(async () => {
  let finish;
  const delayed = fixture(url => url.endsWith("/decisions") ? r({asOf, headline:"No decision", open: [], done: []}) : new Promise(resolve => {finish = resolve;}));
  const pair = delayed.loadDecisionPair();
  await Promise.resolve();
  assert.equal(delayed.node("briefLive").hidden, true, "do not use half a brief");
  assert.equal(delayed.node("briefSnapshot").hidden, false);
  finish(r({asOf, shortages: []}));
  await pair;
  assert.equal(delayed.node("briefLive").hidden, false);
  assert.equal(delayed.node("briefSnapshot").hidden, true);
  assert.equal(delayed.timers.size, 0);

  const decision = {
    uid:"issue-a", kind:"shortage", title:"Candy Canes", atStake:100,
    analysis:{status:"ready", options:[{recommended:true,name:"Chase supplier truck",
      description:"In SCO this records the requested arrival (Mon 08:00) on the truck"}]}
  };
  const crewTask = {
    kind: "shortage", native: {issue: decision.uid}, reservedWorkers: 1, reservedRole: "Supplier follow-up",
    task:"Call supplier", start: "Mon 08:00", end: "Mon 09:00", deadline: "Mon 09:00", hours: 1
  };
  let finishCrew, respondCrew;
  const crew = fixture(url => {
    if (url.endsWith("/decisions")) return r({asOf, headline:"Candy Canes are short.", open:[decision], done:[]});
    if (url.endsWith("/monday")) return r({asOf,shortages:[]});
    return new Promise(resolve => { finishCrew = resolve; });
  });
  const shift = (changed = {}) => r({asOf, today:[crewTask], nextShift:[], ...changed});
  await crew.loadDecisionPair();
  assert.equal(crew.requests.length,2,"first brief does not request crew");
  assert.equal(crew.findNode("briefCrew"),undefined);
  respondCrew=crew.loadShift(); finishCrew(shift()); await respondCrew;
  const staffing = crew.findNode("briefCrew");
  assert.match(staffing.textContent,/Supplier follow-up: one person · finish by Mon 09:00/);
  assert.equal(staffing.children[0].href,"#shift");
  for (const changed of [
    {asOf:"2026-12-15 08:00:00"},
    {today:[{...crewTask,native:{issue:"another-truck"}}]},
    {today:[{...crewTask,workOrderState:"done"}]}
  ]) {
    respondCrew=crew.loadShift(); finishCrew(shift(changed)); await respondCrew;
    assert.equal(crew.findNode("briefCrew"),undefined,"unmatched or completed task is not enriched");
  }
  respondCrew=crew.loadShift(); finishCrew(shift()); await respondCrew;
  assert.ok(crew.findNode("briefCrew"));
  respondCrew=crew.loadShift();
  const oldCrew = finishCrew;
  const refresh = crew.loadDecisionPair();
  assert.equal(crew.findNode("briefCrew"),undefined,"refresh clears the prior owner immediately");
  oldCrew(shift()); await Promise.all([respondCrew,refresh]);
  assert.equal(crew.findNode("briefCrew"),undefined,"superseded crew reply cannot restore old owner");
  respondCrew=crew.loadShift(); finishCrew(shift()); await respondCrew;
  crew.showBriefUnavailable("The demo is read-only.");
  assert.equal(crew.findNode("briefCrew"),undefined);
  const staticCrew = fixture(url => url.includes("decisions") ? r({asOf,headline:"Sample",open:[decision],done:[]})
      : url.includes("shift") ? shift() : r({asOf,shortages:[]}),true);
  await staticCrew.loadDecisionPair(); await staticCrew.loadShift();
  assert.equal(staticCrew.findNode("briefCrew"),undefined,"saved brief never implies a current role/cutoff");

  const stalled = fixture((url, {signal}) => url.endsWith("/decisions")
    ? {status: 200, ok: true, json: () => abortable(signal)}
    : r({asOf, shortages: []}));
  const stalledPair = stalled.loadDecisionPair();
  await Promise.resolve(); // headers arrived; the body remains stalled
  stalled.deadline();
  await stalledPair;
  assert.match(stalled.node("briefCopyStatus").textContent, /Could not confirm.*saved example/);
  assert.equal(stalled.node("briefLive").hidden, true);
  assert.equal(stalled.node("briefSnapshot").hidden, false);
  assert.equal(stalled.timers.size, 0);
  assert.match(stalled.node("cases").innerHTML, /Could not confirm current SCO decisions.*timed out/);
  const previous = delayed.node("cases").dataset.drawn;
  assert.match(previous, /No decision/);
  delayed.node("done").innerHTML = '<button class="undoBtn">Undo</button>';
  delayed.node("done").hidden = false;
  await delayed.loadDecisions(Promise.reject(new Error("temporary")));
  assert.equal(delayed.node("done").hidden, true);
  assert.equal(delayed.node("done").innerHTML, "");
  assert.equal(delayed.node("cases").dataset.drawn, undefined);
  await delayed.loadDecisions(Promise.resolve({asOf, headline:"No decision", open:[], done:[]}));
  assert.equal(delayed.node("cases").innerHTML, previous, "unchanged results redraw after a failed read");


  const unavailable = fixture(() => r({}, 503));
  await unavailable.loadShift();
  assert.match(unavailable.node("shift").innerHTML, /temporarily unavailable.*503/);
  assert.equal(unavailable.requests.length, 1, "no automated retry on 503");
  await unavailable.loadDecisionPair();
  assert.equal(unavailable.node("briefSnapshot").hidden, false);

  const stalledShift = fixture((url, {signal}) => abortable(signal));
  const pendingShift = stalledShift.loadShift();
  stalledShift.deadline();
  await pendingShift;
  assert.match(stalledShift.node("shift").innerHTML, /timed out/);
  assert.equal(stalledShift.requests.length, 1);

  let completeWrite;
  const writer = fixture(() => new Promise(resolve => {completeWrite = resolve;}));
  for (const method of ["POST", "PUT", "DELETE"]) {
    const writing = writer.get("/write", {method});
    assert.equal(writer.timers.size, 0);
    assert.equal(writer.requests.at(-1)[1].signal, undefined, "no artificial signal on writes");
    completeWrite(r({saved: true}));
    assert.equal((await writing).saved, true);
  }
  assert.equal(writer.requests.length, 3, "no automatic replay of a write");

  const locked = fixture(() => r({blocked: true, error: "Reserved"}, 423));
  await assert.rejects(locked.get("/decisions"), /Reserved/);
  assert.equal(locked.waits[0].blocked, true);
  const noLot = fixture(() => r({found: false}, 404));
  assert.equal((await noLot.get("/lots/next/unknown")).found, false);

  const offline = fixture(() => r({loaded: true}), true);
  assert.equal((await offline.get("/decisions")).loaded, true);
  assert.equal(offline.requests[0][0], "data/decisions.json");
  await assert.rejects(offline.get("/write", {method:"POST"}), /read-only demo/);
  assert.equal(offline.requests.length, 1, "static replay never makes a write");
  console.log("GET deadlines, delayed/stalled warehouse brief, 503, write and static boundaries passed");
})().catch(error => { console.error(error); process.exitCode = 1; });
