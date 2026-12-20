// Do this first: SCO issues, their options, Decide, Undo, the crew plan and the self-check.
// Inlined into dashboard/index.html in this order (core, panels, decisions, demo) when the page is served.
let LEDE = "", pollTimer = null;
const KINDS = {zone: ["bad", "Damp air (next 48 h; sample zone sensors)"], shortage: ["bad", "Short part"], expiry: ["warn", "Spoiling stock"]};
// What an option's dollar figure is: money spent, stock still at risk, or stock or orders lost. Never summed across kinds.
function costMeaning(kind, o) {
  if (kind === "zone") return ["modeled at risk", "Value of stock forecast to remain above its humidity limit if you choose this option; not measured damage"];
  if (kind === "expiry") return ["lost", "Stock value lost to expiry after this option (local sales assumed to bring back about half of cost)"];
  if (/^Buy /.test(o.name)) return ["estimated cost", "Estimated cost of the extra units at what CrunchCo usually pays; not a payment"];
  return o.costImpact > 0 ? ["of orders lost", "Store orders that stay unpacked after this option"] : ["spent", "No money spent; the work time is beside it"];
}
const hours = h => h == null || h === "" ? "" : h < 1 ? "under 1 h" : Math.round(h) + " h";
function optionTiming(kind, o) {
  if (kind === "shortage" && /^Buy /.test(o.name)) {
    return o.timeImpact == null || o.timeImpact === "" ?
      ["Lead time unknown", "Confirm the supplier ETA. Meeting the deadline is unverified."] :
      [o.timeImpact === 0 ? "0 h" : hours(o.timeImpact), "Product lead-time estimate, not supplier confirmation"];
  }
  return [hours(o.timeImpact), "Work time"];
}
function workflowNote(w) {
  if (!w || !w.message) return "";
  return `<p class="muted">${esc(w.message)}</p>`;
}
// Only use rows recorded by the decision, not promise dates or projections.
function plannedDispatchProof(changes, undone) {
  const dispatches = new Map(), lines = new Map();
  for (const row of changes) {
    const records = row.table === "SC_Data.SalesShipment" ? dispatches
      : row.table === "SC_Data.SalesShipmentLine" ? lines : null;
    if (!records || row.old !== null || !row.id) continue;
    if (!records.has(row.id)) records.set(row.id, new Map());
    records.get(row.id).set(row.field, row.new);
  }
  const planned = new Set([...dispatches.values()]
    .filter(row => row.get("status") === "Planned" && row.get("uid"))
    .map(row => row.get("uid")));
  if (!planned.size) return "";
  const orders = new Map();
  for (const line of lines.values()) {
    const order = line.get("salesOrderId"), shipment = line.get("salesShipmentId");
    if (!order || !planned.has(shipment)) continue;
    if (!orders.has(order)) orders.set(order, new Set());
    orders.get(order).add(shipment);
  }
  if (!orders.size) return "";
  const orderLabel = orders.size === 1 ? "1 store order" : orders.size + " store orders";
  return `<details><summary>${undone ? "Undone: " : ""}Planned dispatch recorded for ${orderLabel}</summary>
    <p>${undone ? "These links were removed by Undo." : "These are native SCO shipment records marked Planned at decision time, not completed shipments."}</p>
    <ul>${[...orders].map(([order, shipments]) =>
      `<li>Store order <b>${esc(order)}</b> · SCO shipment ${[...shipments].map(esc).join(", ")}</li>`).join("")}</ul></details>`;
}
function truckResponseRecord(r, issue) {
  if (!r?.state) return "";
  const action = (outcome, label) => '<button type="button" class="ghost truckResponseBtn" data-issue="' +
    esc(issue) + '" data-outcome="' + outcome + '" data-proof="' + esc(r.sampleProof ?? "") + '">' + label + '</button>';
  const fields = '<p>Truck ' + esc(r.shipment) + ' · Requested: ' + esc(r.requested ?? "not recorded") +
    ' · Current estimate in this receipt: ' + esc(r.estimatedAfter ?? "not recorded") +
    ' · SCO commitment: ' + esc(r.committed ?? "not recorded") + ' · Actual receipt: ' +
    esc(r.actual ?? "not received") + '.</p>';
  if (r.state === "awaiting") {
    if (r.undone) return "";
    const local = !STATIC && r.localReplyKey ? `<form class="localTruckReply" data-issue="${esc(issue)}" data-shipment="${esc(r.shipment)}" data-proof="${esc(r.localReplyKey)}">
      <h3>Record a reply you already received</h3><p>For this exact truck and SCO Issue. Use only an arrival time the supplier or carrier gave you. BasketGuard sends nothing, does not receive stock, and does not record a commitment.</p>
      <label><input type="checkbox" name="alreadyReceived" required> I received and verified this reply</label><br>
      <label>Reply <select name="outcome"><option value="">Choose…</option><option value="confirmed">Agreed to an arrival time</option><option value="refused">Declined the request</option></select></label><br>
      <label>Reported UTC arrival (agreed replies only) <input name="etaUTC" type="datetime-local" step="1"></label><br>
      <label>Short reference <input name="reference" type="text" maxlength="120" required></label>
      <button type="submit">Record received reply</button><p role="status"></p></form>` : "";
    return '<div><p><b>Waiting for a supplier or carrier reply on this truck.</b> BasketGuard has not made contact.</p>' +
      fields + (!STATIC && r.sampleAvailable ? '<p>Try a fixed fictional reply in this demo warehouse only. ' +
        action("confirmed", "Replay supplier agrees") + " " + action("refused", "Replay supplier declines") + "</p>" : "") + local + "</div>";
  }
  const label = r.sample ? "Fictional reply, test data" : "Operator-reported reply (not a carrier integration)";
  const summary = r.outcome === "confirmed" ? "Agreed to the reported ETA" : "Declined; estimated arrival did not change";
  return '<div><p><b>' + esc(label) + ' · ' + esc(summary) + (r.undone ? " · undone" : "") + '</b></p>' +
    fields + '<p>Previous estimate: ' + esc(r.estimatedBefore ?? "unknown") +
    '. Effect on orders using the item in this Issue (not all cargo on the truck): ' + esc(r.modeledOrdersEarlier) + ' modeled ready earlier, ' +
    esc(r.modeledOrdersLater) + ' later. No message sent, stock received, or store shipment made. ' +
    (r.undone ? "These figures describe the original response." : "Undo reverses this response and the original request together.") + "</p></div>";
}
async function saveSampleTruckResponse(b) {
  const msg = $("undoStatus");
  const outcome = b.dataset.outcome;
  if (!window.confirm("Replay this fictional reply for the same truck? No supplier will be contacted.")) return;
  b.disabled = true;
  try {
    const r = await get("/decisions/" + encodeURIComponent(b.dataset.issue) + "/sample-truck-response/" +
      encodeURIComponent(outcome), {method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({proof: b.dataset.proof})});
    if (r?.state !== "recorded") throw new Error(r?.error || "The response was not recorded.");
    await loadAll(); findLot();
    msg.className = "muted"; msg.textContent = "Fictional reply saved on the same truck and SCO Issue.";
  } catch (e) { msg.className = "err"; msg.textContent = e.message; b.disabled = false; }
}
async function recordLocalTruckReply(event, form) {
  event.preventDefault();
  const outcome = form.elements.outcome.value;
  const reference = form.elements.reference.value.trim();
  const eta = form.elements.etaUTC.value;
  const status = form.querySelector("[role=status]"), button = form.querySelector("button");
  if (button.disabled) return;
  if (!form.elements.alreadyReceived.checked || !reference ||
      (outcome !== "confirmed" && outcome !== "refused") || (outcome === "confirmed" && !eta) || (outcome === "refused" && eta)) {
    status.textContent = "Confirm this is a reply you already received. Enter a UTC arrival only when they agreed to it.";
    return;
  }
  const etaUTC = eta ? eta + (eta.length === 16 ? ":00Z" : "Z") : "";
  button.disabled = true;
  status.textContent = "Recording the operator-reported reply…";
  try {
    const r = await get("/decisions/" + encodeURIComponent(form.dataset.issue) + "/supplier-response/" +
        encodeURIComponent(outcome), {method:"POST", mode:"same-origin", headers:{"Content-Type":"application/json", "X-BasketGuard-Reply":form.dataset.proof},
      body:JSON.stringify({shipment:form.dataset.shipment, etaUTC, reference})});
    if (r?.state !== "recorded") throw new Error(r?.error || "The reply was not recorded.");
    await loadAll();
    const msg = $("undoStatus");
    msg.textContent = "Operator-reported reply recorded on this truck. BasketGuard sent nothing and received no stock.";
  } catch (err) {
    status.textContent = err.message + " Reload the receipt before retrying.";
  }
}
function decisionRecord(x) {
  const title = x.path === "workflow" ? "Completed in SCO by " : x.path === "fallback" ? "Direct SCO fallback by " : "Decided by ";
  const when = x.decidedAt ? x.decidedAt.slice(11, 16) + " UTC" : "";
  const changes = Array.isArray(x.changes) ? x.changes : [];
  const groups = new Map();
  const scoRecords = new Set();
  const type = table => ({
    "SC_Data.ProductInventory": "Inventory", "BasketGuard_Data.ZoneSlot": "Inventory", "BasketGuard_Data.Zone": "Inventory",
    "SC_Data.SupplyShipment": "Inbound", "SC_Data.SupplyShipmentLine": "Inbound",
    "SC_Data.PurchaseOrder": "Purchase order", "SC_Data.PurchaseOrderLine": "Purchase order",
    "SC_Data.SalesOrder": "Store order", "SC_Data.SalesShipment": "Outbound shipment",
    "SC_Data.SalesShipmentLine": "Outbound shipment", "BasketGuard.Document": "Document"
  }[table] || "Other");
  for (const v of changes) {
    const group = type(v.table), key = JSON.stringify([v.table, v.id]);
    if (!groups.has(group)) groups.set(group, {records: new Set(), fields: []});
    groups.get(group).records.add(key);
    groups.get(group).fields.push(v);
    if (v.table.startsWith("SC_Data.")) scoRecords.add(key);
  }
  const detail = changes.length ? `<details><summary>Changed fields (${changes.length})</summary>
    <p>This choice changed ${scoRecords.size} SCO record(s).${x.undoneAt ? " These are the original changes, now undone." : ""}</p>` +
    [...groups].map(([name, g]) => `<p><b>${esc(name)} (${g.records.size})</b></p><ul>` +
      g.fields.map(v => `<li>${esc(v.table)} · ${esc(v.id)} · ${esc(v.field)}: ${esc(v.old ?? "empty")} → ${esc(v.new ?? "empty")}</li>`).join("") + "</ul>").join("") + "</details>" : "";
  const exposureNote = x.kind === "zone" && changes.length
    ? "<p class=\"muted\">Changed fields show what SCO recorded. They do not measure spoilage avoided.</p>" : "";
  const docs = Array.isArray(x.documents) ? x.documents : [];
  const docList = docs.length ? docs.map(d => {
    const label = esc(d.id) + " (" + esc(d.status) + ")";
    const path = API + "/decisions/" + encodeURIComponent(x.issue) + "/documents/" + encodeURIComponent(d.id);
    if (STATIC || x.undoneAt) return label;
    const xml = d.hasUBL ? ` · <a href="${esc(path)}?format=ubl" aria-label="Download UBL XML draft for ${esc(d.id)}" download>UBL XML draft</a>` : "";
    return `<a href="${esc(path)}" download>${label}</a>${xml}`;
  }).join(", ") : "";
  // Many unsent drafts (one per planned dispatch) read as a wall of ids: fold them.
  const docLinks = !docs.length ? "" : docs.length <= 3 ? `<p>Documents: ${docList}</p>`
    : `<details><summary>Documents (${docs.length} unsent drafts${x.undoneAt ? ", cancelled by Undo" : ""})</summary><p>${docList}</p></details>`;
  const undo = x.undoneAt ? `<p class="muted">Undone by ${esc(x.undoneBy ?? "")} at ${esc(x.undoneAt)} UTC. New SCO issue: ${esc(x.reopenedIssue ?? "")}.</p>` :
    (!STATIC && x.canUndo ? `<button type="button" class="undoBtn" data-uid="${esc(x.issue)}">Undo</button>` : "");
  const ck = x.check;
  const checkLine = !ck ? "" : `<p class="check">${ck.state === "kept" ? tag("good", "held") : ck.state === "broken" ? tag("bad", "did not hold") : ck.state === "undone" ? tag("plain", "undone") : tag("plain", "check pending")} ${esc(ck.promise)}` +
    (ck.detail ? ` <b>${esc(ck.detail)}</b>` : "") + (ck.followUpIssue ? ` SCO raised follow-up issue <span class="id">${esc(ck.followUpIssue)}</span> above.` : "") +
    (ck.state === "waiting" && !STATIC ? ` <button type="button" class="ghost checkBtn" data-asof="${esc(String(ck.dueAsOf).slice(0, 10))}">Move the plan date to ${esc(fmtDay(ck.dueAsOf))} and check</button>` : "") + "</p>";
  return `<li>${tag("good", (KINDS[x.kind] || ["", x.kind])[1])} <b>${esc(x.optionName)}</b>: ${esc(x.summary || "")}
    <span class="muted">${esc(title + (x.decidedBy ?? ""))} at ${esc(when)}${x.why ? ", “" + esc(x.why) + "”" : ""}. SCO issue ${esc(x.issue)}.${x.lateCallback ? " SCO accepted this choice but its workflow callback was late, so BasketGuard carried out the accepted choice itself." : ""}</span>${checkLine}${truckResponseRecord(x.truckResponse, x.issue)}${plannedDispatchProof(changes, !!x.undoneAt)}${detail}${exposureNote}${docLinks}${undo}</li>`;
}
async function undoDecision(b) {
  const msg = $("undoStatus");
  if (!window.confirm("Undo this decision and open a new SCO issue?")) return;
  b.disabled = true;
  msg.className = "muted"; msg.textContent = "Reversing the decision…";
  try {
    const r = await get("/decisions/" + encodeURIComponent(b.dataset.uid) + "/undo", {
      method: "POST", headers: {"Content-Type": "application/json"}, body: "{}"
    });
    if (!r?.undone) throw new Error(r?.error || "Undo was not confirmed.");
    await loadAll(); findLot();
    msg.textContent = "Decision reversed. New SCO issue: " + r.reopenedIssue;
  } catch (e) { msg.className = "err"; msg.textContent = e.message; b.disabled = false; }
}
// SCO refreshes all cards while it analyses an issue. Keep the judge's draft
// for any card still present, without carrying it to a different issue.
function decisionDrafts(container) {
  const drafts = new Map();
  for (const card of container.querySelectorAll(".case[data-issue]")) {
    const reason = card.querySelector(".decide input");
    if (!reason) continue;
    const focused = document.activeElement === reason;
    drafts.set(card.dataset.issue, {
      why: reason.value, option: card.querySelector(".opt input:checked")?.value,
      selection: focused ? [reason.selectionStart, reason.selectionEnd, reason.selectionDirection] : null
    });
  }
  return drafts;
}
function restoreDecisionDrafts(container, drafts) {
  for (const card of container.querySelectorAll(".case[data-issue]")) {
    const draft = drafts.get(card.dataset.issue), reason = card.querySelector(".decide input");
    if (!draft || !reason) continue;
    reason.value = draft.why;
    const radio = Array.from(card.querySelectorAll(".opt input")).find(input => input.value === draft.option);
    if (radio) radio.checked = true;
    if (draft.selection) {
      reason.focus({preventScroll: true});
      reason.setSelectionRange(...draft.selection);
    }
  }
}
const submittedDecisions = new Set();
function shiftTaskEvidence(task, isStatic) {
  const ref = task.native || {};
  const status = ({waiting:"SCO Workflow waiting for a decision", pending:"SCO Workflow preparing or applying a decision",
    error:"SCO Workflow could not apply the decision", fallback:"No active Workflow Inbox task; direct SCO fallback"})[ref.workflow];
  const issue = ref.issue ? `SCO issue <code>${esc(ref.issue)}</code>` : "";
  const review = ref.issue && !isStatic ? ` · <a href="#issue-${encodeURIComponent(ref.issue)}">Review this issue</a>` : "";
  const work = task.workOrderState === "done" && task.workOrder
    ? `SCO work order <code>${esc(task.workOrder)}</code> · reported done by the operator`
    : task.workOrder ? `Saved in SCO as <code>${esc(task.workOrder)}</code> · planned, not executed` : "Proposed work · not saved or executed";
  return `<small class="muted" style="overflow-wrap:anywhere">${work}${issue ? "<br>" + issue + (status ? " · " + status : "") + review : "<br>No open SCO issue linked yet"}</small>`;
}
function shiftConfirmPanel(d, isStatic) {
  if (isStatic || !d.confirmation?.enabled) return "";
  const info = d.confirmation;
  const rec = info.eligible.find(r => d.today.some(t => t.workOrder === r.uid));
  const prior = info.history.map(r => `<li>${esc(r.task)} · ${esc(r.uid)} — recorded done by ${esc(r.confirmedBy)} at ${esc(r.confirmedAtUtc)}. ${esc(r.note)}</li>`).join("");
  const form = rec ? `<form id="callConfirmForm" data-uid="${esc(rec.uid)}" data-proof="${esc(rec.proof)}"><h3>Record a call already made</h3><p>${esc(rec.task)} · ${esc(rec.uid)}</p><p>This records your report on the SCO work order only. It does not call the supplier, change an ETA, receive goods, close a case or move stock.</p><label><input type="checkbox" id="callPerformed" required> I made this supplier call</label><br><label>Call note <input type="text" id="callNote" maxlength="200" required></label><button type="submit" id="callSubmit">Record call as done</button><p id="callStatus" role="status"></p></form>` : "";
  return form + (prior ? `<h3>Call history · reported by the operator</h3><ul>${prior}</ul>` : "");
}
function bindShiftConfirm() {
  const form = $("callConfirmForm");
  if (!form?.dataset.uid) return;
  form.onsubmit = async e => {
    e.preventDefault();
    const button = $("callSubmit"), status = $("callStatus");
    const note = $("callNote").value.trim();
    if (!$("callPerformed").checked || !note || button.disabled) return;
    button.disabled = true;
    status.textContent = "Recording the call completed by you…";
    try {
      await get("/shift/" + encodeURIComponent(form.dataset.uid) + "/confirm-call", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({performed:true, proof:form.dataset.proof, note})});
      await loadShift();
    } catch (err) {
      status.textContent = err.message + " Reload the schedule to confirm its current state.";
    }
  };
}
async function loadShift() {
  const fresh = latestOnly("shift"), briefRevision = briefCrewRevision;
  clearBriefCrew();
  $("saveShift").disabled = true;
  $("removeShift").disabled = true;
  $("shift").innerHTML = 'Checking the crew plan…';
  try {
    const crew = STATIC ? 6 : (+$("crew").value || 6), hrs = STATIC ? 8 : (+$("shiftHours").value || 8);
    if (STATIC) ["crew", "shiftHours", "planShift", "saveShift", "removeShift"].forEach(id => $(id).disabled = true);
    const d = await get(`/shift?crew=${crew}&hours=${hrs}`);
    if (!fresh()) return;
    const row = t => `<tr><td class="when">${esc(t.start)}–${esc(t.end.replace(/^\w+ /, ""))}</td><td>${esc(t.task)}${t.lot ? `<br><span class="muted id" style="font-size:12px;word-break:break-all">lot ${esc(t.lot)}</span>` : ""}<br><span class="muted">${esc(t.why)}</span><br>${shiftTaskEvidence(t, STATIC)}</td><td class="n">${t.hours < 0.1 ? "under 0.1" : t.hours} h</td><td class="when">${esc(t.deadline)}${t.late ? " " + tag("bad", "late") : ""}</td><td class="n">${t.protects ? usd(t.protects) : "–"}</td></tr>`;
    const head = `<table><tr><th>When</th><th>Task</th><th class="n">Crew-hours</th><th>Finish by</th><th class="n">Estimated value</th></tr>`;
    const kinds = (d.byKind || []).length ? `<table><tr><th>Work today</th><th class="n">Tasks</th><th class="n">Crew-hours</th><th class="n" title="Average staffing for divisible work; a call reserves one person">Staffing</th><th>Must finish by</th><th class="n">Estimated value</th></tr>` +
      d.byKind.map(g => `<tr><td>${esc(g.work)}</td><td class="n">${g.tasks}</td><td class="n">${g.hours} h</td><td class="n">${g.reservedWorkers === 1 ? `1 person for the call` : g.people}</td><td class="when">${esc(g.finishBy)}</td><td class="n">${g.protects ? usd(g.protects) : "–"}</td></tr>`).join("") + "</table>" : "";
    const later = d.nextShift.length ? `<details><summary>Does not fit today: ${d.nextShift.length} tasks, ${d.nextShiftHours} crew-hours${d.waitCost >= 1 ? `, ${usd(d.waitCost)} modeled order or stock value exposed (not a loss)` : ", no modeled value exposure added"}</summary><table><tr><th>Task</th><th class="n">Crew-hours</th><th>Finish by</th><th>If it waits</th></tr>` +
      d.nextShift.map(t => `<tr><td>${esc(t.task)}<br>${shiftTaskEvidence(t, STATIC)}</td><td class="n">${t.hours} h</td><td class="when">${esc(t.deadline)}</td><td>${t.waitCost >= 1 ? usd(t.waitCost) + " modeled value exposed: " : ""}${esc(t.waitWhy)}</td></tr>`).join("") + "</table></details>" : "";
    const saved = d.saved && d.saved.length ? `<p>${tag("good", d.saved.length + " work orders saved in SCO")} <a href="${STATIC ? staticFile("/shift?crew=6&hours=8") : API + "/sco/bgworkorders"}" target="_blank" rel="noopener">see them as SCO records</a>. Saving records work to do. It does not approve a decision, call a supplier, move stock or mark anything complete.</p>` : "";
    const next = d.today.find(t => t.workOrderState !== "done");
    if (briefRevision === briefCrewRevision && !demoBusy) {
      briefCrewPlan = {asOf: d.asOf, task: next};
      renderBriefCrew();
    }
    const leadTask = next ? `<div><h3>Start here · ${esc(next.deadline)} deadline</h3><p><b>${esc(next.task)}</b><br>${next.reservedWorkers === 1 ? `${esc(next.reservedRole)}: one person, ${esc(next.start)}–${esc(next.end)} (warehouse time).<br>` : ""}${shiftTaskEvidence(next, STATIC)}</p></div>` : "";
    $("shift").className = "";
    $("shift").innerHTML = `<p class="lead">${esc(d.headline)}</p><p class="muted">${usd(d.protectedToday)} in estimated stock and order value addressed by today’s plan, ${d.shiftStart} to ${d.shiftEnd}, ${esc(d.timesAre)}. ${d.lateTasks ? d.lateTasks + " task" + (d.lateTasks === 1 ? "" : "s") + " finish after their deadline; add people or hours. " : "All scheduled tasks fit before their deadlines. "}Tasks run in order of deadline, then estimated value per crew-hour.</p>${leadTask}${saved}` +
      (d.today.length ? `<details><summary>Today: ${d.today.length} timed tasks</summary>${head}${d.today.map(row).join("")}</table></details>` + kinds : `<p>No open problem needs crew time today.</p>`) +
      later + shiftConfirmPanel(d, STATIC) + `<p class="muted" style="font-size:12.5px">${esc(d.assumptions)}</p>`;
    if (!STATIC && !demoBusy) {
      $("saveShift").disabled = false;
      $("removeShift").disabled = false;
      bindShiftConfirm();
    }
  } catch (e) { if (fresh()) $("shift").innerHTML = `<p class="err">${esc(e.message)}</p>`; }
}
// Enrichment is optional: the crew GET is still secondary and may not be available.
let briefCrewRevision = 0, briefCrewCase, briefCrewPlan;
function clearBriefCrew() {
  briefCrewPlan = undefined;
  $("briefCrew")?.remove();
}
function invalidateBriefCrew() {
  ++briefCrewRevision;
  briefCrewCase = undefined;
  clearBriefCrew();
  document.dispatchEvent(new Event("basketguard:decision-refresh"));
}
function renderBriefCrew() {
  $("briefCrew")?.remove();
  const t = briefCrewPlan?.task, issue = briefCrewCase;
  if (STATIC || demoBusy || !issue || $("briefLive").hidden ||
      issue.asOf !== briefCrewPlan?.asOf || !t?.native?.issue || t.native.issue !== issue.uid ||
      t.kind !== "shortage" || t.workOrderState === "done" || t.reservedWorkers !== 1 ||
      !t.reservedRole || !t.deadline) return;
  const span = document.createElement("span"), link = document.createElement("a");
  span.id = "briefCrew";
  // These are the plan's staffing and cutoff, not a named assignment or a supplier ETA.
  span.textContent = " " + t.reservedRole + ": one person · finish by " + t.deadline + " (warehouse time). ";
  link.href = "#shift";
  link.textContent = "See crew plan";
  span.append(link);
  $("briefAction").append(span);
}

// Display existing SCO decisions and the matching Monday totals. No new shift history or planning rules.
function shiftBriefText(decisions, monday) {
  const first = decisions.open[0];
  const choice = first?.analysis?.options?.find(o => o.recommended);
  const shortage = first?.kind === "shortage" && monday?.asOf === decisions.asOf ? monday.shortages?.[0] : null;
  const matched = shortage && first.title.startsWith(shortage.name) && Number(first.atStake) === Number(shortage.valueAtRisk);
  const statement = choice?.description?.startsWith("A truck with ") ? choice.description.split(/\.\s/, 1)[0] + "." : "";
  const requestsArrival = first?.kind === "shortage" && choice?.description?.includes("In SCO this records the requested arrival");
  const requested = requestsArrival ? choice.description.match(/In SCO this records the requested arrival \(([^()\r\n]{1,48})\) on the truck/)?.[1] : null;
  return {
    change: statement || first?.followUp || "No previous-shift comparison is saved. The full plan below shows what is open now.",
    action: requestsArrival ? `${choice.name}. Follow up with the supplier yourself${requested ? "; ask for " + requested : ""}. SCO records a requested arrival, not a message or confirmation.` : choice?.name || (first ? first.analysis?.recommendation || "Review the first open issue." :
      decisions.pending ? "SCO is updating the plan." : "No decision is waiting."),
    orders: matched
      ? `${num(shortage.ordersAtRisk)} ${shortage.ordersAtRisk === 1 ? "order waits" : "orders wait"} for ${shortage.name} · ${Number(shortage.valueAtRisk).toLocaleString("en-US", {style:"currency",currency:"USD"})}. Could be unblocked if the part arrives; delivery is not confirmed.`
      : "No store-order count and value are shown for this decision.",
    review: Boolean(first),
    supplierCall: Boolean(requestsArrival)
  };
}
function renderShiftBrief(decisions, monday) {
  const b = shiftBriefText(decisions, monday);
  $("briefChange").textContent = b.change;
  $("briefAction").textContent = b.action;
  $("briefOrders").textContent = b.orders;
  $("briefReview").hidden = !b.review || !$("firstDecision");
  $("briefSource").textContent = STATIC ? "Saved read-only replay · " + decisions.asOf : ("Current SCO plan" + ($("briefSnapshot") ? " (contest sample)" : "") + " · " + decisions.asOf + " warehouse time.");
  const example = $("briefSnapshot");
  if (example) example.hidden = true;
  $("briefStatus").hidden = true;
  $("briefLive").hidden = false;
  const first = decisions.open[0];
  briefCrewCase = first?.uid && b.supplierCall ? {uid: first.uid, asOf: decisions.asOf} : undefined;
  renderBriefCrew();
}

function showBriefUnavailable(message) {
  invalidateBriefCrew();
  $("briefLive").hidden = true;
  const example = $("briefSnapshot");
  if (example) {
    example.hidden = false;
    $("briefCopyStatus").textContent = message + " Showing the saved example only.";
  }
  $("briefStatus").textContent = message;
  $("briefStatus").hidden = false;
}

async function loadDecisionPair() {
  invalidateBriefCrew();
  const isLatest = latestOnly("shift-brief");
  const decisions = get("/decisions"), monday = get("/monday");
  const cards = loadDecisions(decisions), plan = loadMonday(monday);
  try {
    const [d, m] = await Promise.all([decisions, monday]);
    if (isLatest() && !demoBusy) {
      if (typeof d.asOf !== "string" || d.asOf !== m.asOf || !Array.isArray(d.open) || !Array.isArray(m.shortages)) {
        showBriefUnavailable("The SCO decision and plan do not match yet.");
      } else {
        renderShiftBrief(d, m);
        const first = d.open[0];
        document.dispatchEvent(new CustomEvent("basketguard:decision-ready", {
          detail: { issue: first?.kind === "shortage" ? first.uid : "", asOf: d.asOf }
        }));
      }
    }
  } catch (_) {
    if (isLatest() && !demoBusy) showBriefUnavailable("Could not confirm the warehouse brief.");
  }
  await Promise.all([cards, plan]);
}

async function loadDecisions(response) {
  const isLatest = latestOnly("decisions");
  try {
    const d = await response;
    if (!isLatest()) return;
    LEDE = d.headline;
    // A short heading: the first sentence says what waits; the next sentences say what to do.
    const cut = d.headline.search(/\.\s/);
    $("lede").textContent = cut > 0 ? d.headline.slice(0, cut + 1) : d.headline;
    $("ledeMore").textContent = cut > 0 ? d.headline.slice(cut + 2) : "";
    $("ledeMore").hidden = !(cut > 0);
    // No summed "savings" figure up here: each option shows its own dollars and the assumption behind them.
    const recHours = d.recommendedHours || 0;
    $("stake").innerHTML = d.open.length ? `<span style="text-transform:none;letter-spacing:0;font:13px var(--sans)">Dollar figures are estimates from the contest data, not measured savings; "$0" means no money spent, and work time is shown beside it${recHours ? ` (the recommended options take about ${Math.round(recHours)} crew-hours in all; the crew plan below fits them into today's shift)` : ""}. Each option says what it assumes. Order: short parts first, because those store orders are already past their due day and the fix is quick; then damp air, which peaks within 48 hours; then spoiling lots, which expire over days.</span>` : "";
    const cases = $("cases"), drafts = decisionDrafts(cases);
    // Redraw only what changed, so a poll never closes a fold or moves a button under the pointer.
    const casesHtml = d.open.length ? d.open.map((c, i) => {
      const firstId = i === 0 ? ' id="firstDecision" tabindex="-1"' : "";
      const issueAnchor = `<span id="issue-${encodeURIComponent(c.uid)}"></span>`;
      const k = KINDS[c.kind] || ["plain", c.kind], a = c.analysis;
      const head = `${tag(k[0], k[1])} <span title="SCO issue ${esc(c.uid)}">${tag("plain", c.raisedBy ? "Raised by SCO's issue KPI " + c.raisedBy : "SCO issue")}</span><h3>${esc(c.title)}</h3>`;
      const fu = c.followUp ? `<p class="err">Follow-up: an earlier decision on this problem did not hold by the next shift. ${esc(c.followUp)}</p>` : "";
      const preview = a.status !== "ready" && a.preview && a.options && a.options.length;
      if (a.status !== "ready" && !preview) return `<div class="case"${firstId}>${issueAnchor}${head}${fu}${workflowNote(c.workflow)}<p class="${a.status === "failed" ? "err" : "muted"}">${esc(a.message)}</p></div>`;
      const off = preview ? " disabled" : "";
      const opts = a.options.map(o => `<label class="opt${o.recommended ? " rec" : ""}"><input type="radio" name="opt-${esc(c.uid)}" value="${esc(o.number)}"${o.recommended ? " checked" : ""}${off}>` +
        `<span class="nm">${esc(o.name)}${o.recommended ? " " + tag("good", "recommended") : ""}</span><span class="c" title="${esc(costMeaning(c.kind, o)[1])}">${usd(o.costImpact)} ${costMeaning(c.kind, o)[0]}</span><span class="t" title="${esc(optionTiming(c.kind, o)[1])}">${esc(optionTiming(c.kind, o)[0])}</span><span class="ds">${esc(c.kind === "zone" ? o.description.replace(/Protects (\$[\d,.]+) of stock/, "Moves $1 of modeled stock exposure to dry zones") : o.description)}</span></label>`).join("");
      const handoff = c.kind === "zone"
        ? '<p class="muted">The outside forecast is not an indoor reading. These are modeled exposure estimates from synthetic indoor logger data, not confirmed spoilage. Check the named zone before moving stock.</p>'
        : "";
      const effect = c.kind === "shortage" && a.options.some(o => o.description?.includes("In SCO this records the requested arrival"))
        ? `<p class="muted"><b>If you choose the truck chase:</b> SCO changes the truck’s requested arrival date only. The estimate and receipt stay unchanged. Nobody is contacted. Undo restores the prior requested date. <a href="https://github.com/MuhammadIbrahimli/basketguard/blob/main/docs/native-decision-proof.md">See the tested before / after / Undo values</a>.</p>` : "";
      const wait = preview ? `<p class="muted">${esc(a.message)} These are the options SCO is storing; you can choose one in about a minute.</p>` : "";
      return `<div class="case"${firstId} data-issue="${esc(c.uid)}">${issueAnchor}${head}${fu}${workflowNote(c.workflow)}<p class="why">${esc(a.rootCause)}</p>${wait}${handoff}${effect}<div class="opts">${opts}</div>
        <div class="decide"><input type="text" maxlength="400" placeholder="Why this option (saved on the SCO issue)" id="why-${esc(c.uid)}" aria-label="Why">
        <button data-uid="${esc(c.uid)}" class="decideBtn"${preview || ["pending", "error"].includes(c.workflow?.status) ? " disabled" : ""}>${preview ? "SCO is storing the options…" : "Decide and close the issue"}</button></div><p class="muted" id="msg-${esc(c.uid)}"></p></div>`;
    }).join("") : `<p class="lead">${esc(d.headline)}</p>`;
    if (casesHtml !== cases.dataset.drawn) {
      cases.innerHTML = casesHtml; cases.dataset.drawn = casesHtml;
      restoreDecisionDrafts(cases, drafts);
      document.querySelectorAll(".decideBtn").forEach(b => b.onclick = () => decide(b));
      if (STATIC) document.querySelectorAll(".decideBtn, .decide input, .opt input").forEach(x => x.disabled = true);
    }
    const fail = d.lastFailure && d.lastFailure.issue
      ? `<p class="err">SCO did not carry out the choice on issue ${esc(d.lastFailure.issue)}: ${esc(d.lastFailure.message)} Nothing was changed; the problem is open again above.</p>` : "";
    $("done").hidden = !d.done.length && !fail;
    const doneHtml = fail + (d.done.length ? `<h2 class="sec" style="border:0;padding:0">Done today</h2><ul class="also">` + d.done.map(decisionRecord).join("") + "</ul>" : "");
    if (doneHtml !== $("done").dataset.drawn) {
      $("done").innerHTML = doneHtml; $("done").dataset.drawn = doneHtml;
      document.querySelectorAll(".undoBtn").forEach(b => b.onclick = () => undoDecision(b));
      document.querySelectorAll(".truckResponseBtn").forEach(b => b.onclick = () => saveSampleTruckResponse(b));
      if (!STATIC) document.querySelectorAll(".localTruckReply").forEach(form => form.onsubmit = event => recordLocalTruckReply(event, form));
      document.querySelectorAll(".checkBtn").forEach(b => b.onclick = async () => {
        b.disabled = true;
        try {
          await get("/asof", {method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify({asOf: b.dataset.asof})});
          $("asof").value = b.dataset.asof;
          await loadAll(); findLot();
        } catch (e) { $("undoStatus").className = "err"; $("undoStatus").textContent = "Date not changed: " + e.message; b.disabled = false; }
      });
    }
    let refresh = false;
    for (const rec of d.done) {
      if (submittedDecisions.delete(rec.issue)) refresh = true;
    }
    if (refresh && !STATIC) {
      await Promise.all([loadChristmas(), loadTiles(), loadHumidity(), loadRevenue(), loadZones(), loadShift(), loadDemoState()]);
      findLot();
    }
    clearTimeout(pollTimer);
    for (const c of d.open) if (c.workflow?.status === "error") submittedDecisions.delete(c.uid);
    if (d.lastFailure) submittedDecisions.delete(d.lastFailure.issue);
    const awaiting = d.open.some(c => submittedDecisions.has(c.uid));
    if ((d.pending || awaiting) && !STATIC) pollTimer = setTimeout(loadDecisionPair, 5000);
  } catch (e) {
    if (!isLatest()) return;
    const cases = $("cases"), done = $("done");
    cases.innerHTML = `<p class="err" role="status">Could not confirm current SCO decisions. ${esc(e.message)}</p>`;
    $("stake").innerHTML = "";
    done.hidden = true;
    done.innerHTML = "";
    // The old controls are no longer present. A valid response must redraw, even if
    // its markup equals the last successful response before the failed read.
    delete cases.dataset.drawn;
    delete done.dataset.drawn;
  }
}
async function decide(b) {
  const uid = b.dataset.uid, pick = document.querySelector(`input[name="opt-${CSS.escape(uid)}"]:checked`);
  const msg = $("msg-" + uid);
  if (!pick) { msg.textContent = "Pick an option first."; return; }
  b.disabled = true; msg.textContent = "Carrying it out and closing the issue in SCO…";
  try {
    const r = await get("/decisions/" + encodeURIComponent(uid), {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({option: pick.value, why: $("why-" + uid).value})});
    if (r.error) throw new Error(r.error);
    if (r.pending) submittedDecisions.add(uid);
    await loadAll(); findLot();
  } catch (e) { msg.className = "err"; msg.textContent = e.message; b.disabled = false; }
}
async function selfTest() {
  const box = $("checks");
  box.hidden = false; box.innerHTML = `<h2 class="sec" style="border:0;padding:0">Check everything</h2><p class="muted">Running the checks on the server…</p>`;
  const d = await get("/selftest");
  box.innerHTML = `<h2 class="sec" style="border:0;padding:0">Check everything: ${d.allPassed ? tag("good", `all ${d.passed} passed`) + (d.skipped ? " " + tag("plain", `${d.skipped} skipped`) : "") : tag("bad", `${d.failed} of ${d.passed + d.failed + (d.skipped || 0)} failed`)}</h2>` +
    `<table><tr><th>Result</th><th>Task</th><th>What is checked</th><th>Found</th></tr>` +
    d.checks.map(c => `<tr><td>${c.skipped ? tag("plain", "skipped") : c.pass ? tag("good", "pass") : tag("bad", "fail")}</td><td>${esc(c.task)}</td><td>${esc(c.name)}</td><td class="muted">${esc(c.detail)}</td></tr>`).join("") +
    `</table><p class="muted">Ran on the server at ${esc(d.ranAt)} in ${esc(d.seconds)} s. API: GET ${esc(API)}/selftest</p>`;
}
