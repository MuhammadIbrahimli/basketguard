// Shared live demo state, supplier despatch samples, page start-up and button wiring.
// Inlined into dashboard/index.html in this order (core, panels, decisions, demo) when the page is served.
function ageLabel(seconds) {
  const min = Math.floor(Math.max(0, Number(seconds) || 0) / 60);
  if (!min) return "just now";
  if (min < 60) return min + " min ago";
  const h = Math.floor(min / 60);
  return h + (h === 1 ? " hour ago" : " hours ago");
}
function showDemoWait(d) {
  demoBusy = true;
  showBriefUnavailable("The live demo is temporarily read-only.");
  syncPartnerReplayLink();
  $("judgePath").hidden = true;
  $("sharedDemo").hidden = false;
  $("demoWaitLinks").hidden = false;
  $("freshDemo").hidden = true;
  $("warehouse").style.display = "none";
  $("checks").hidden = true;
  ["asof", "applyAsof", "pollWeather", "resetDemo", "selftest"].forEach(id => $(id).disabled = true);
  const when = Number(d.expiresUnix || 0);
  const clock = when ? new Date(when * 1000).toLocaleTimeString([], {hour:"2-digit", minute:"2-digit"}) : "";
  $("asofText").textContent = "Live demo is temporarily read-only.";
  const free = typeof d.freeUrl === "string" && /^\/api\/basketguard(-\d+)?\/$/.test(d.freeUrl) ? d.freeUrl : "";
  $("freeWarehouse").hidden = $("freeSep").hidden = !free;
  if (free) $("freeWarehouse").href = free;
  $("sharedDemoText").textContent = free
    ? "Someone else is using this copy of the warehouse. Another copy is free for you."
    : Number(d.secondsRemaining) > 0 && clock
    ? "Someone is trying the demo right now. It frees up at " + clock + ". Meanwhile, see the read-only snapshot."
    : "The shared demo is resetting. Try reloading in a moment, or see the read-only snapshot.";
}
async function loadDemoState() {
  if (STATIC || demoBusy) return;
  const isLatest = latestOnly("demo-state");
  const box = $("sharedDemo"), fresh = $("freshDemo");
  try {
    const d = await get("/demo/state");
    if (!isLatest() || demoBusy) return;
    if (d.blocked) { showDemoWait(d); return; }
    box.hidden = d.shared !== true;
    fresh.hidden = !d.shared || !d.used;
    if (box.hidden) return;
    const minutes = Math.max(1, Math.ceil(d.idleSeconds / 60));
    const copy = d.warehouse && d.warehouse.of > 1 ? " (copy " + d.warehouse.number + " of " + d.warehouse.of + ")" : "";
    const left = Math.max(1, Math.ceil(d.secondsRemaining / 60));
    let msg = d.heldByYou && !d.used
      ? "This warehouse" + copy + " is fresh. This browser changed or reset it recently, so it stays with this browser for another " + left + " min; then it goes to the next visitor. Reading the page alone never reserves a copy."
      : d.heldByYou
      ? "This warehouse" + copy + " is yours for another " + left + " min. It resets for the next visitor."
      : d.warehouse && d.warehouse.of > 1
      ? "Live demo: " + d.warehouse.of + " separate SCO warehouses. Your first change makes this one" + copy + " yours for " + minutes + " minutes; other visitors get another copy."
      : "Shared demo: your first change reserves the warehouse for " + minutes + " minutes.";
    if (d.used && d.lastChange) {
      msg += " Last change: " + ageLabel(d.lastChange.secondsAgo) + " by " + d.lastChange.by + ". This warehouse has already been used.";
    } else {
      msg += " Last change: none since the last reset.";
    }
    $("sharedDemoText").textContent = msg;
  } catch (_) { if (isLatest() && !demoBusy) { box.hidden = true; fresh.hidden = true; } }
}
// A separate replay; the ordinary December 14 tour does not change unless you click it.
let partnerReplayReady = false;
function syncPartnerReplayLink() {
  $("partnerReplayLink").hidden = STATIC || demoBusy || !partnerReplayReady || $("inboundDemo").hidden;
}
async function loadInbound() {
  if (STATIC || demoBusy) return;
  try {
    const d = await get("/demo/inbound-notice");
    $("inboundDemo").hidden = false;
    $("applyInbound").hidden = d.active === true;
    $("undoInbound").hidden = d.active !== true;
    $("inboundResult").textContent = d.active
      ? d.ordersReadyLater + " orders ready to pack later; " + d.newMissedShipDates + " newly miss their ship date. SCO estimated arrival for " + d.sampleQuantity + " × " + d.productName + " from " + d.supplierName + ": " + d.oldEta + " → " + d.newEta + "."
      : "These are modeled packing dates, not completed shipments.";
    $("inboundDetails").innerHTML = !d.active || !d.examples.length ? "" :
      "<details><summary>See example store orders</summary><ul>" + d.examples.map(o =>
        "<li>" + esc(o.store) + " · " + esc(o.order) + ": " + esc(o.readyBefore || "not covered") + " → " + esc(o.readyAfter || "not covered") +
        " (ship by " + esc(o.shipBy) + ")</li>").join("") + "</ul></details>";
  } catch (_) { $("inboundDemo").hidden = true; }
  syncPartnerReplayLink();
}
let sampleProof = "", ownProof = "", ownSent = "";
function showPartnerSample(d) {
  const proof = d.confirmation || "";
  sampleProof = d.own ? "" : proof;
  ownProof = d.own ? proof : "";
  $("previewPartnerSample").hidden = !!d.active;
  $("applyPartnerSample").hidden = !sampleProof || !!d.active;
  $("previewOwn").disabled = !!d.active;
  $("applyOwn").hidden = !ownProof || !!d.active;
  $("undoPartnerSample").hidden = !d.active;
  $("partnerSampleResult").textContent = !d.active && !proof ? "No sample despatch recorded." :
    (d.own ? "Your document " + d.document + (d.mode === "update" ? " (revised arrival estimate)" : "") + ". " : "")
    + (d.active ? "Recorded in SCO. " : "Preview only. ") + d.changed + " store orders change their modeled ready date. "
    + "On the Dec 14 replay, store orders projected to miss their ship date (late ones included): " + d.missedBefore + " → " + d.missedAfter + ". "
    + "The \"Store orders past ship date\" tile above counts only orders already late today, so it does not change.";
  $("partnerSampleDetails").innerHTML = !d.active && !proof ? "" :
    "<p>Native shipment " + esc(d.shipment) + " · " + esc(d.quantity) + " units · ETA " + esc(d.estimatedArrival) + " · PO " + esc(d.purchaseOrder) + (d.own ? " · your document" : " · sample only") + "</p>"
    + "<details><summary>See changed store orders</summary><ul>" + d.orders.map(o => "<li>"
      + esc(o.store) + " · " + esc(o.order) + ": " + esc(o.before || "not covered") + " → " + esc(o.after || "not covered")
      + " (ship by " + esc(o.due) + ")</li>").join("") + "</ul></details>";
}
async function loadPartnerSample() {
  if (STATIC || demoBusy) return;
  $("ownDespatch").hidden = false;
  try { showPartnerSample(await get("/demo/partner-sample")); partnerReplayReady = true; }
  catch (_) { partnerReplayReady = false; $("previewPartnerSample").hidden = true; $("ownDespatch").hidden = true; }
  syncPartnerReplayLink();
}
let loadAllGeneration = 0;
let secondaryTail = Promise.resolve();
let catalogReady = false;

async function loadAll({initial = false} = {}) {
  const generation = ++loadAllGeneration;
  // Invalidate an in-flight crew plan and retire its controls before any new read.
  latestOnly("shift");
  $("saveShift").disabled = $("removeShift").disabled = true;
  $("shift").textContent = "Checking the crew plan…";
  wireSources();
  // The entry point has already checked its lease before reading the warehouse.
  // On a refresh, check it alongside the first decision, not behind optional reads.
  await Promise.all([loadDecisionPair(), initial ? Promise.resolve() : loadDemoState()]);
  if (generation !== loadAllGeneration || demoBusy) return;

  // Only the latest refresh may start additional batches. Share the queue across
  // refreshes so an overlapping mutation does not stack two sets of optional reads.
  const stillCurrent = () => generation === loadAllGeneration && !demoBusy;
  const readItems = async () => {
    if (catalogReady) return;
    try {
      await loadItems();
      if (stillCurrent()) {
        await findLot();
        if (stillCurrent()) catalogReady = true;
      }
    } catch (e) {
      if (stillCurrent()) $("lot").innerHTML = `<p class="err">${esc(e.message)}</p>`;
    }
  };
  const batches = [
    [loadShift, loadChristmas],
    [readItems, loadHumidity],
    [loadTiles], // Tiles already fan out to five parallel SCO KPI GETs.
    [loadRevenue, loadZones],
    [loadInbound, loadPartnerSample],
  ];
  const drain = secondaryTail.then(async () => {
    for (const batch of batches) {
      if (!stillCurrent()) break;
      await Promise.allSettled(batch.map(load => Promise.resolve().then(load)));
    }
  });
  secondaryTail = drain.catch(() => {});
  await drain;
}
$("findLot").onclick = findLot;
$("planShift").onclick = () => run("planShift", loadShift, why => $("shift").innerHTML = `<p class="err">${esc(why)}</p>`);
$("saveShift").onclick = () => run("saveShift", async () => {
  const r = await get(`/shift?crew=${+$("crew").value || 6}&hours=${+$("shiftHours").value || 8}`, {method: "POST"});
  await loadShift(); await loadDemoState();
  $("shift").insertAdjacentHTML("afterbegin", `<p role="status">${esc(r.message)}</p>`);
}, why => $("shift").insertAdjacentHTML("afterbegin", `<p class="err">Not saved: ${esc(why)}</p>`));
$("removeShift").onclick = () => run("removeShift", async () => {
  const r = await get("/shift", {method: "DELETE"});
  await loadShift(); await loadDemoState();
  $("shift").insertAdjacentHTML("afterbegin", `<p role="status">${r.removed} saved work orders removed.</p>`);
}, why => $("shift").insertAdjacentHTML("afterbegin", `<p class="err">${esc(why)}</p>`));
$("wiTry").onclick = whatIf;
$("wiPart").onchange = () => { const o = document.querySelector("#wiPart option:checked"); if (o) $("wiUnits").value = o.dataset.units; };
// Run a button action: block double clicks, and say what went wrong instead of hanging.
async function run(buttonId, action, showError) {
  const b = $(buttonId);
  b.disabled = true;
  try { await action(); } catch (e) { showError(e.message); }
  if (!demoBusy) b.disabled = false;
}
$("applyAsof").onclick = () => run("applyAsof", async () => {
  if (!$("asof").value) throw new Error("Pick a date first.");
  $("asofText").textContent = "Recalculating for " + $("asof").value + "…";
  await get("/asof", {method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify({asOf: $("asof").value})});
  await loadAll(); findLot();
}, why => $("asofText").textContent = "Date not changed: " + why);
$("applyInbound").onclick = () => run("applyInbound", async () => {
  if (!window.confirm("Set the plan date to Dec 15 and replay the sample notice? Reset demo returns to Dec 14.")) return;
  await get("/asof", {method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify({asOf: "2026-12-15"})});
  await get("/demo/inbound-notice", {method: "POST"});
  await loadAll();
}, why => $("inboundResult").textContent = why);
$("undoInbound").onclick = () => run("undoInbound", async () => {
  await get("/demo/inbound-notice/undo", {method: "POST"});
  await loadAll();
  $("inboundResult").textContent = "Previous native SCO estimated arrival restored. The plan date is still Dec 15.";
}, why => $("inboundResult").textContent = why);
$("previewPartnerSample").onclick = () => run("previewPartnerSample", async () => {
  showPartnerSample(await get("/demo/partner-sample/preview"));
}, why => $("partnerSampleResult").textContent = why);
$("applyPartnerSample").onclick = () => run("applyPartnerSample", async () => {
  if (!sampleProof) throw new Error("Run a fresh preview first.");
  await get("/demo/partner-sample/apply/" + encodeURIComponent(sampleProof), {method: "POST"});
  await loadAll();
}, why => { sampleProof = ""; $("applyPartnerSample").hidden = true; $("partnerSampleResult").textContent = why; });
$("loadOwnSample").onclick = () => run("loadOwnSample", async () => {
  $("ownXml").value = (await get("/demo/partner-despatch/sample")).xml;
}, why => $("partnerSampleResult").textContent = why);
const sendOwn = (path, xml) => get(path, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({xml})});
$("previewOwn").onclick = () => run("previewOwn", async () => {
  ownProof = ""; $("applyOwn").hidden = true;
  const xml = $("ownXml").value.trim();
  if (!xml) throw new Error("Paste a UBL 2.1 DespatchAdvice first, or load the sample to edit.");
  showPartnerSample(await sendOwn("/demo/partner-despatch/preview", xml));
  ownSent = xml;
}, why => { $("partnerSampleResult").textContent = why; $("partnerSampleDetails").innerHTML = ""; });
$("applyOwn").onclick = () => run("applyOwn", async () => {
  if (!ownProof || $("ownXml").value.trim() !== ownSent) throw new Error("The document changed since the preview. Preview it again.");
  await sendOwn("/demo/partner-despatch/apply/" + encodeURIComponent(ownProof), ownSent);
  await loadAll();
}, why => { ownProof = ""; $("applyOwn").hidden = true; $("partnerSampleResult").textContent = why; });
$("undoPartnerSample").onclick = () => run("undoPartnerSample", async () => {
  await get("/demo/partner-sample/undo", {method: "POST"});
  await loadAll();
  $("partnerSampleResult").textContent = "Native SCO shipment records restored to their prior state.";
}, why => $("partnerSampleResult").textContent = why);
$("pollWeather").onclick = () => run("pollWeather", async () => {
  $("humidity").textContent = "Checking the forecast…";
  await get("/humidity/poll", {method: "POST", headers: {"Content-Type": "application/json"}, body: "{}"});
  await Promise.all([loadHumidity(), loadTiles(), loadZones(), loadDemoState()]);
}, why => $("humidity").innerHTML = `<p class="err">Weather check failed: ${esc(why)}</p>`);
$("selftest").onclick = () => run("selftest", selfTest, why => $("checks").innerHTML = `<p class="err">Checks did not run: ${esc(why)}</p>`);
const resetWarehouse = id => run(id, async () => {
  if (!confirm("Put the demo back as installed? Moved stock goes back, pulled lots return to the racks and the date resets.")) return;
  await get("/demo/reset", {method: "POST", headers: {"Content-Type": "application/json"}, body: "{}"});
  $("undoStatus").textContent = ""; $("undoStatus").className = "";
  const a = await get("/asof"); $("asof").value = a.asOf.slice(0, 10);
  await loadAll(); findLot();
}, why => $("asofText").textContent = "Reset failed: " + why);
$("resetDemo").onclick = () => resetWarehouse("resetDemo");
$("printSheet").onclick = () => { document.body.classList.add("sheet"); window.print(); };
window.onafterprint = () => document.body.classList.remove("sheet");
$("freshDemo").onclick = () => resetWarehouse("freshDemo");
(async () => {
  if (STATIC) {
    ["asof", "applyAsof", "pollWeather", "resetDemo", "freshDemo"].forEach(id => $(id).disabled = true);
    const b = document.createElement("div");
    b.className = "demo";
    b.innerHTML = `<b>Online demo:</b> a read-only snapshot of a real BasketGuard run on SCO, saved ${esc(STATIC.savedAt || "")}. The plan came from the live API; the logger backtest uses the bundled readings. Date and weather changes need an installed copy (see the README).`;
    const mast = document.querySelector(".mast");
    mast.parentNode.insertBefore(b, mast.nextSibling);
  }
  try {
    if (!STATIC) $("docsLink").href = API + "/docs";
    else $("docsLink").href = "https://github.com/MuhammadIbrahimli/basketguard#api";
    await loadDemoState();
    if (demoBusy) return;
    const a = await get("/asof"); $("asof").value = a.asOf.slice(0, 10);
    if (location.hash === "#check") $("selftest").click();
    await loadAll({initial: true});
  } catch (e) {
    if (!demoBusy) {
      showBriefUnavailable("Could not load the current warehouse plan.");
      $("asofText").textContent = "BasketGuard is not answering (" + e.message + "). Check that the containers are running, then reload.";
    }
  }
})();
