// The read-only panels: KPI tiles, Monday sheet, humidity, Christmas countdown, revenue, next lot, zones.
// Inlined into dashboard/index.html in this order (core, panels, decisions, demo) when the page is served.
async function loadTiles() {
  const isLatest = latestOnly("tiles");
  try {
    const [ot, us, lo, lv, hu] = await Promise.all(["BG_SupplierOnTime","BG_UnshippableStock","BG_LateStoreOrders","BG_LateOrderValue","BG_WarehouseHumidity"].map(k => kpi(k)));
    if (!isLatest()) return;
    const v = a => a[0] ? a[0].value : null;
    // Percent KPIs: one decimal from SCO's own numerator and denominator, so two KPIs never look like the same rounded number.
    const pct = a => a[0] && a[0].details && a[0].details.baseValue ? Math.round(1000 * a[0].details.rawValue / a[0].details.baseValue) / 10 : v(a);
    const of = (a, what) => a[0] && a[0].details && a[0].details.baseValue ? ` (${num(a[0].details.rawValue)} of ${num(a[0].details.baseValue)} ${what})` : "";
    const h = v(hu);
    const none = x => x == null || x === "";
    const show = (x, f) => none(x) ? "–" : f(x);
    const rate = (x, cls) => none(x) ? "" : cls;
    $("tiles").innerHTML =
      tile("Suppliers on time (delivered by promised date)" + of(ot, "deliveries"), show(pct(ot), x => x.toFixed(1) + "%"), rate(v(ot), v(ot) >= 90 ? "good" : v(ot) >= 75 ? "warn" : "bad"), "BG_SupplierOnTime", null, "90% or more") +
      tile("Share of stock units that can no longer ship" + of(us, "units"), show(pct(us), x => x.toFixed(1) + "%"), rate(v(us), v(us) <= 10 ? "good" : v(us) <= 25 ? "warn" : "bad"), "BG_UnshippableStock", null, "10% or less") +
      tile("Store orders past ship date", show(v(lo), num), rate(v(lo), v(lo) == 0 ? "good" : v(lo) < 20 ? "warn" : "bad"), "BG_LateStoreOrders", null, "0") +
      tile("Value of those late orders", show(v(lv), usd), rate(v(lv), v(lv) == 0 ? "good" : "bad"), "BG_LateOrderValue", null, "$0") +
      tile("Peak outside humidity, next 48 h", show(h, x => x + "%"), rate(h, h >= 80 ? "bad" : h >= 70 ? "warn" : "good"), "BG_WarehouseHumidity", "Above alert", "under 80%");
  } catch (e) { $("tiles").innerHTML = `<p class="err">${esc(e.message)}</p>`; }
}

async function loadMonday(response) {
  const isLatest = latestOnly("monday");
  try {
    const d = await response;
    if (!isLatest()) return;
    const h = d.headline;
    $("today").textContent = "Sam's shipping sheet · " + fmtLong(d.asOf);
    const s0 = d.shortages[0];
    if (!LEDE) $("lede").textContent = h.ordersAtRisk > 0 && s0
      ? `${num(h.ordersAtRisk)} store ${h.ordersAtRisk === 1 ? "order is" : "orders are"} at risk: ${s0.name} is ${num(Math.round(s0.unitsShort))} units short.`
      : h.ordersAlreadyLate > 0 ? `${num(h.ordersAlreadyLate)} store ${h.ordersAlreadyLate === 1 ? "order is" : "orders are"} past the ship date; everything due next can be packed.`
      : `Every store order due in the next ${d.horizonDays} days can be packed.`;
    const until = new Date(new Date(d.asOf.slice(0, 10) + "T12:00:00Z").getTime() + d.horizonDays * 864e5).toISOString().slice(0, 10);
    // One line that reconciles the counts Sam sees elsewhere: the late ones are part of the open ones, the blocked ones too.
    $("asofText").textContent = `${num(h.openOrdersDue)} open store orders ship by ${fmtDay(until)}, worth ${usd(h.openValueDue)}; ` +
      `${num(h.ordersAlreadyLate)} of them are already past their ship date and go on the first trucks. ` +
      (h.ordersAtRisk ? `${num(h.ordersAtRisk)} of the ${num(h.openOrdersDue)} (${usd(h.valueAtRisk)}) cannot be packed until a missing part arrives.` : `None is blocked by a missing part.`);
    // The decisions above cover short parts, damp air and spoiling stock; late orders stay a note.
    const also = d.actions.filter(a => a.kind === "orders");
    $("actions").innerHTML = also.map(a => `<li>${tag("bad", "Late orders")} ${esc(a.text)}</li>`).join("");
    $("shortages").innerHTML = d.shortages.length ? `<table><tr><th>Part</th><th class="n">Short</th><th class="n">Orders</th><th class="n">Value</th><th>First due</th><th>On the way</th></tr>` +
      d.shortages.map(s => `<tr><td><b>${esc(s.name)}</b><br><span class="muted">${esc(s.baskets.join(", "))}</span></td><td class="n">${num(Math.round(s.unitsShort))}</td><td class="n">${s.ordersAtRisk}</td><td class="n">${usd(s.valueAtRisk)}</td><td>${fmtDay(s.firstShipBy)}</td><td>${inboundList(s.inboundSoon, d.asOf)}</td></tr>`).join("") + "</table>"
      + `<p class="muted">Arrival dates are likely dates: the supplier's promised date plus their average delay so far.</p>`
      : "<p>Every store order due in the next two weeks can be packed from stock and deliveries on the way.</p>";
    $("whatif").hidden = !d.shortages.length;
    if (d.shortages.length) {
      const keep = $("wiPart").value;
      $("wiPart").innerHTML = d.shortages.map(s => `<option value="${esc(s.part)}" data-units="${Math.ceil(s.unitsShort)}">${esc(s.name)}</option>`).join("");
      if (d.shortages.some(s => s.part === keep)) $("wiPart").value = keep;
      const s = d.shortages.find(x => x.part === $("wiPart").value) || d.shortages[0];
      $("wiUnits").value = Math.ceil(s.unitsShort);
      $("wiDate").value = $("wiDate").min = d.asOf.slice(0, 10);
      if (STATIC) { ["wiPart", "wiUnits", "wiDate", "wiTry"].forEach(id => $(id).disabled = true); $("wiOut").textContent = "Try it in the live demo or an installed copy."; }
    }
    const exp = d.expiringLots;
    $("expiring").innerHTML = exp.length ? `<table><tr><th>Item</th><th>Lot</th><th class="n">Units</th><th class="n">Value</th><th>Expires</th><th>State</th></tr>` +
      exp.slice(0, 12).map(e => `<tr><td>${esc(e.itemName)}</td><td class="id" style="word-break:break-all;font-size:12px">${esc(e.lot)}</td><td class="n">${num(e.quantity)}</td><td class="n">${usd(e.value)}</td><td>${fmtDay(e.expirationDate)}</td><td>${tag(e.state === "expired" ? "bad" : e.state.startsWith("expires") ? "warn" : "plain", e.state)}</td></tr>`).join("") + `</table>` +
      (h.valueExpired != null ? `<p>${usd(h.valueExpired)} already expired; ${usd(h.valueExpiring)} more expires inside the ship window. <span class="muted">Value at what CrunchCo pays per unit (its purchase orders).</span></p>` : "") +
      (d.headline.lotsExpiringOrExpired > 12 ? `<p class="muted">${d.headline.lotsExpiringOrExpired - 12} more lots in the API: GET ${esc(API)}/monday</p>` : "") : "<p>No lots are expired or inside the ship window.</p>";
    const sup = d.suppliers;
    const byName = Object.fromEntries((await kpi("BG_SupplierOnTime", "supplier")).map(x => [x.label, x.details && x.details.baseValue ? (100 * x.details.rawValue / x.details.baseValue).toFixed(1) : x.value]));
    $("suppliers").innerHTML = `<table><tr><th class="n">#</th><th>Supplier</th><th style="width:32%">On time</th><th class="n" title="Delivered by the date CrunchCo asked for">By requested date</th><th class="n">Late, avg days</th><th class="n">In transit past promise</th></tr>` +
      sup.map(s => { const p = byName[s.supplier] ?? s.onTimePct; const c = s.rating === "better than most" ? "var(--pine)" : s.rating === "worse than most" ? "var(--brick)" : "var(--ink)";
        return `<tr><td class="n">${s.rank ?? ""}</td><td>${esc(s.supplier)} <span class="muted">${esc(s.rating || "")}</span></td><td><div class="bar"><span style="width:${p}%;background:${c}"></span></div><span class="muted">${p}% of ${s.delivered}</span></td><td class="n">${s.byRequestedPct != null ? s.byRequestedPct + "%" : "–"}</td><td class="n">${s.avgDaysLateWhenLate}</td><td class="n">${s.inTransitPastPromise} of ${s.inTransit}</td></tr>`; }).join("") + "</table><p class=\"muted\">Ranked best first. On time means by the date the supplier committed to; the next column is against the date CrunchCo asked for. Every supplier misses its own promise often, so each is compared with the average (" + (d.suppliersAverageOnTimePct ?? "–") + "%).</p>";
  } catch (e) { $("actions").innerHTML = `<li class="err">${esc(e.message)}</li>`; }
}

async function loadHumidity() {
  const isLatest = latestOnly("humidity");
  try {
    const d = await get("/humidity");
    if (!isLatest()) return;
    const hrs = d.hours;
    if (!hrs.length) { $("humidity").innerHTML = "<p>No readings yet. Press “Check weather now”.</p>"; return; }
    const W = 520, H = 190, pad = 36, t0 = Date.parse(hrs[0].time.replace(" ", "T") + "Z"), t1 = Date.parse(hrs[hrs.length - 1].time.replace(" ", "T") + "Z");
    const x = t => pad + (t - t0) / Math.max(1, t1 - t0) * (W - pad - 6), y = v => H - 22 - v / 100 * (H - 36);
    const at = r => Date.parse(r.time.replace(" ", "T") + "Z");
    const pts = hrs.map(r => `${x(at(r)).toFixed(1)},${y(r.rh).toFixed(1)}`).join(" ");
    const now = Date.parse(d.now.replace(" ", "T") + "Z");
    const peak = hrs.filter(r => at(r) >= now).reduce((a, r) => r.rh > a.rh ? r : a, {rh: -1});
    const local = s => new Date(s.replace(" ", "T") + "Z").toLocaleString("en-US", {timeZone: "America/New_York", weekday: "short", hour: "numeric"});
    $("humidity").className = "";
    $("humidity").innerHTML = `<svg class="chart" viewBox="0 0 ${W} ${H}" width="100%" role="img" aria-label="Relative humidity, 72 hours">
      ${[0, 50, 100].map(v => `<line x1="${pad}" x2="${W}" y1="${y(v)}" y2="${y(v)}" stroke="var(--rule)" stroke-width="1"/><text x="${pad - 6}" y="${y(v) + 3.5}" text-anchor="end">${v}%</text>`).join("")}
      <line x1="${pad}" x2="${W}" y1="${y(d.threshold)}" y2="${y(d.threshold)}" stroke="var(--brick)" stroke-width="1" stroke-dasharray="3 3"/>
            <line x1="${x(now)}" x2="${x(now)}" y1="8" y2="${H - 22}" stroke="var(--ink)" stroke-width=".75"/><text x="${x(now) + 4}" y="16">now</text>
      <polyline fill="none" stroke="var(--pine)" stroke-width="1.5" stroke-linejoin="round" points="${pts}"/>
      <text x="${W}" y="${y(d.threshold) + 13}" text-anchor="end" style="fill:var(--brick);stroke:var(--paper);stroke-width:4px;paint-order:stroke">alert at ${d.threshold}%</text>
      ${peak.rh >= 0 ? `<circle cx="${x(at(peak))}" cy="${y(peak.rh)}" r="3" fill="var(--pine)"/>` : ""}
      <text x="${pad}" y="${H - 5}">${esc(local(hrs[0].time))}</text><text x="${W}" y="${H - 5}" text-anchor="end">${esc(local(hrs[hrs.length - 1].time))}</text>
    </svg>
    <p>${peak.rh >= 0 ? `Highest humidity ahead: <b>${peak.rh}%</b> on ${esc(local(peak.time))} (warehouse time).` : ""} Each zone peaks at its own hour, when the outside air is both warm and damp; the zone table below gives each one. <span class="muted">Source: ${esc(sourceName(hrs[hrs.length - 1].source))}.${hrs[hrs.length - 1].source === "open-meteo-replay" ? " The weather follows the replayed day, like the rest of the sheet." : hrs[hrs.length - 1].source === "open-meteo" ? " Today's live forecast." : ""}</span></p>` +
    (d.openIssues.length ? d.openIssues.map(i => `<p>${tag("bad", "SCO issue " + i.uid)}<br>${esc(i.description)}</p>`).join("") : `<p class="muted">No open humidity issue.</p>`);
  } catch (e) { $("humidity").innerHTML = `<p class="err">${esc(e.message)}</p>`; }
}

// Christmas Eve countdown: every open store order whose store asked for delivery by Dec 24.
async function loadChristmas() {
  const isLatest = latestOnly("christmas");
  try {
    const d = await get("/christmas");
    if (!isLatest()) return;
    const n = d.orders, eve = fmtDay(d.christmasEve);
    $("xmasDays").textContent = d.daysLeft > 0 ? `Christmas Eve countdown · ${d.daysLeft} day${d.daysLeft === 1 ? "" : "s"} left` : "Christmas Eve countdown";
    if (!n) { $("xmasLede").textContent = "No open store orders ask for delivery by Christmas Eve."; $("xmasWhy").textContent = ""; $("xmasDaysStrip").innerHTML = ""; $("xmasStores").textContent = ""; $("xmasDef").textContent = d.definition || ""; return; }
    $("xmasLede").textContent = d.byChristmasEve === n
      ? (d.onAskedDate === n ? `All ${num(n)} Christmas orders (${usd(d.value)}) reach their stores by the day asked, before ${eve}.`
        : `${num(d.onAskedDate)} of ${num(n)} Christmas orders land by the day the store asked; all ${num(n)} (${usd(d.value)}) reach their stores by ${eve}.`)
      : `${num(d.byChristmasEve)} of ${num(n)} Christmas orders reach their stores by ${eve}; ${num(n - d.byChristmasEve)} would miss it.`;
    // Two separate questions, answered apart so they don't read as a contradiction:
    // does the order make Christmas Eve, and does it land by the day the store asked for?
    const L = d.lateAgainstAsked || {}, parts = (d.lateParts || []).map(p => p.part).join(", ");
    const late = (L.dateGone || 0) + (L.parts || 0) + (L.queue || 0);
    const why = [];
    if (L.dateGone) why.push(`${num(L.dateGone)} asked for a day that has passed or that a truck can no longer reach`);
    if (L.parts) why.push(`${num(L.parts)} ${L.parts === 1 ? "waits" : "wait"} for ${esc(parts) || "parts"}`);
    if (L.queue) why.push(`${num(L.queue)} ${L.queue === 1 ? "waits its" : "wait their"} turn for stock`);
    let whyText = `${num(d.onAskedDate)} land on or before the day the store asked for.`;
    if (late) whyText += ` ${num(late)} land later than that day${d.byChristmasEve === n ? ", but still before Christmas Eve" : ""}: ${why.join("; ")}.`;
    if (d.noStock) whyText += ` ${num(d.noStock)} ${d.noStock === 1 ? "has" : "have"} no stock coming.`;
    // Explain the empty first days of the strip: nothing leaving today can land before the shortest truck time.
    const truck = Object.values(d.truckDays || {}).filter(x => x > 0);
    if (truck.length) {
      const fast = Math.min(...truck), slow = Math.max(...truck);
      whyText += ` Trucks to the stores take ${fast === slow ? fast : fast + " to " + slow} days, so nothing that leaves today lands before ${esc(fmtDay(addDays(d.asOf, fast)))}.`;
    }
    $("xmasWhy").innerHTML = whyText;
    const wb = d.wantedBefore && d.wantedBefore.wanted ? d.wantedBefore : null;
    const days = (wb ? [{ date: null, before: wb.before, arrive: 0, wanted: wb.wanted }] : []).concat(d.days || []), top = Math.max(1, ...days.map(x => Math.max(x.arrive, x.wanted)));
    if ($("xmasDaysStrip").style) $("xmasDaysStrip").style.gridTemplateColumns = `repeat(${Math.max(1, days.length)},minmax(0,1fr))`;
    $("xmasDaysStrip").innerHTML = days.map(x => x.before ? `<div class="d" title="Asked for before ${esc(fmtDay(x.before))}: ${x.wanted} orders whose day had already passed on the as-of date">
      <div class="col"><span class="want" style="height:${(x.wanted / top * 100).toFixed(1)}%"></span></div>
      <span>Earlier</span><span class="muted">asked ${x.wanted}<br>(overdue)</span></div>` : `<div class="d${x.date === d.christmasEve ? " eve" : ""}" title="${esc(fmtDay(x.date))}: stores asked for ${x.wanted}, ${x.arrive} land">
      <div class="col"><span class="want" style="height:${(x.wanted / top * 100).toFixed(1)}%"></span><span class="land" style="height:${(x.arrive / top * 100).toFixed(1)}%"></span></div>
      <span>${esc(fmtDay(x.date).replace(/^\w+, /, ""))}</span><span class="muted">asked ${x.wanted}<br>land ${x.arrive}</span></div>`).join("");
    const stores = (d.stores || []).filter(s => s.late).slice(0, 3);
    $("xmasStores").innerHTML = stores.length ? "Stores to call first, because their orders land after the day they asked for: " + stores.map(s => `<b>${esc(s.store)}</b> (${s.late} of ${s.orders})`).join(", ") + "." : "Every Christmas order lands on the day its store asked for.";
    $("xmasDef").textContent = d.definition || "";
  } catch (e) { $("xmasLede").textContent = "Couldn't load the countdown: " + e.message; }
}
// "Where does this number come from": every section links to the exact API answer it was drawn from.
function wireSources() {
  document.querySelectorAll("a[data-src]").forEach(a => { a.href = STATIC ? staticFile(a.dataset.src) : API + a.dataset.src; a.target = "_blank"; a.rel = "noopener"; });
}
async function loadRevenue() {
  const isLatest = latestOnly("revenue");
  try {
    const d = await get("/revenue");
    if (!isLatest()) return;
    const max = Math.max(...d.products.map(p => p.shippedRevenue + p.openRevenue));
    $("revenue").innerHTML = `<p class="muted"><span class="key" style="background:var(--pine)"></span>shipped <span class="key" style="background:var(--pine-soft);margin-left:6px"></span>still open</p><table><tr><th>Basket</th><th style="width:30%" aria-label="Shipped and open revenue"></th><th class="n">Shipped</th><th class="n">Open</th></tr>` +
      d.products.map(p => `<tr><td>${esc(p.name)}</td><td><div class="bar" style="display:flex"><span style="width:${p.shippedRevenue / max * 100}%;background:var(--pine)"></span><span style="width:${p.openRevenue / max * 100}%;background:var(--pine-soft)"></span></div></td><td class="n">${usd(p.shippedRevenue)}</td><td class="n">${usd(p.openRevenue)}</td></tr>`).join("") +
      `<tr><td><b>All baskets</b></td><td></td><td class="n"><b>${usd(d.products.reduce((a, p) => a + p.shippedRevenue, 0))}</b></td><td class="n"><b>${usd(d.products.reduce((a, p) => a + p.openRevenue, 0))}</b></td></tr></table>` +
      `<p class="muted" style="font-size:12.5px">Open counts every open store order line, whatever its ship date; the first line of the sheet counts only the open orders that ship in the next 14 days.</p>`;
  } catch (e) { $("revenue").innerHTML = `<p class="err">${esc(e.message)}</p>`; }
}

async function loadItems() {
  const items = await get("/items");
  $("item").innerHTML = items.map(i => `<option value="${esc(i.id)}">${esc(i.name)} (${esc(i.id)})</option>`).join("");
  if (items.length) $("item").value = items[0].id;
}
async function findLot() {
  const id = $("item").value;
  if (!id) return;
  try {
    const d = await get("/lots/next/" + encodeURIComponent(id) + (!STATIC && $("asof").value ? "?asOf=" + encodeURIComponent($("asof").value) : ""));
    let h = d.found
      ? `<div class="lotpick">Pick lot <b class="id" style="word-break:break-all">${esc(d.nextLot.lot)}</b>: ${num(d.nextLot.quantity)} ${esc(d.nextLot.uom)}, expires ${fmtDay(d.nextLot.expirationDate)} (${Math.floor(d.nextLot.daysToExpiry)} days left)${d.nextLot.lastShipDate ? `; it can ship to stores until ${fmtDay(d.nextLot.lastShipDate)}` : ""}.${d.pickZones && d.pickZones.length ? ` Item-level stock by zone: ${d.pickZones.map(z => `${esc(z.name)} (${esc(z.sharePct)}%)`).join(", ")}.` : ""} SCO does not identify this lot’s exact bin; verify the lot label before picking.</div>`
      : `<div class="lotpick err">${esc(d.message)}</div>`;
    h += `<p class="muted">${d.summary.shippableLots} shippable lots (${num(d.summary.shippableUnits)} units). Skipped ${d.summary.expiredLots} expired and ${d.summary.tooSoonLots} expiring within ${d.shipWindowDays} days.${d.summary.disposedLots ? " " + num(d.summary.disposedLots) + " already pulled or assigned to local sales." : ""}</p>`;
    if (d.skipped.length) h += `<table><tr><th>Skipped lot</th><th class="n">Units</th><th>Expires</th><th>Why</th></tr>` + d.skipped.slice(0, 6).map(s => `<tr><td class="id" style="word-break:break-all;font-size:12px">${esc(s.lot)}</td><td class="n">${num(s.quantity)}</td><td>${fmtDay(s.expirationDate)}</td><td>${esc(s.reason)}</td></tr>`).join("") + "</table>";
    h += `<p class="muted">API: GET ${esc(API)}/lots/next/${esc(id)}</p>`;
    $("lot").innerHTML = h;
  } catch (e) { $("lot").innerHTML = `<p class="err">${esc(e.message)}</p>`; }
}

async function whatIf() {
  const part = $("wiPart").value, units = $("wiUnits").value, arrives = $("wiDate").value;
  if (!part) return;
  $("wiOut").innerHTML = "Working it out…";
  try {
    const path = `/shortages/whatif?part=${encodeURIComponent(part)}&units=${encodeURIComponent(units)}&arrives=${encodeURIComponent(arrives)}`;
    const d = await get(path);
    const b = d.before, a = d.after;
    $("wiOut").innerHTML = `<p class="wiresult">${esc(d.summary)}</p>` +
      `<p>Store orders waiting on this part: <b>${num(b.ordersWaiting)}</b> (${usd(b.valueWaiting)}) now, <b>${num(a.ordersWaiting)}</b> (${usd(a.valueWaiting)}) with this delivery.</p>` +
      `<p class="muted">API: GET ${esc(API)}${esc(path)}</p>`;
  } catch (e) { $("wiOut").innerHTML = `<p class="err">${esc(e.message)}</p>`; }
}

async function loadZoneAccuracy() {
  const box = $("zone-accuracy");
  try {
    const d = await get("/zones/accuracy");
    if (!Array.isArray(d.zones) || !d.summary) throw new Error("No accuracy data");
    const limitChecks = z => (Array.isArray(z.limits) ? z.limits : []).map(l =>
      `<div>&gt; ${esc(l.limitRH)}% RH: ${num(l.hits)} hits, ${num(l.misses)} misses, ${num(l.falseAlarms)} false alarms,
        ${num(l.correctBelow)} correctly below</div>`).join("") || "No applicable limits";
    const rows = d.zones.map(z => `<tr><td>${esc(z.name)}${z.confidence === "low" ? " " + tag("warn", "Low confidence") : ""}</td>
       <td>${z.maeRH == null ? "Not enough readings" : esc(z.maeRH) + " pp"}</td>
       <td>${z.worstMissRH == null ? "n/a" : esc(z.worstMissRH) + " pp"}</td>
       <td>${num(z.testSamples)}</td><td>${limitChecks(z)}</td></tr>`).join("");
    box.innerHTML = `<p><b>${esc(d.summary)}</b></p><details><summary>Accuracy by zone</summary>
      <p>Held-out last ${esc(d.windowHours)} hours per zone. Errors are humidity percentage points (pp). This is a test on synthetic loggers, not a guarantee.</p>
      <table><tr><th>Zone</th><th>Average error</th><th>Worst miss</th><th>Readings tested</th><th>Limit checks</th></tr>${rows}</table></details>`;
  } catch (_) {
    box.textContent = STATIC ? "Accuracy data was not included in this saved snapshot." : "The logger accuracy report is unavailable.";
  }
}

async function loadZones() {
  const isLatest = latestOnly("zones");
  try {
    const d = await get("/zones");
    if (!isLatest()) return;
    const f = d.forecast;
    if (f.peakOutdoorRH == null) { $("zones").innerHTML = `<p>${esc(d.headline)}</p>`; return; }
    const zc = v => v >= 75 ? "var(--brick)" : v >= 65 ? "var(--ink)" : "var(--pine)";
    const forecastHeadline = STATIC ? d.headline
      .replace("will sit above its humidity limit", "is forecast to exceed its humidity limit")
      .replace(/to protect (\$[\d,.]+) of it/, "to move $1 of modeled exposure out of those zones") : d.headline;
    let h = `<p><b>${esc(forecastHeadline)}</b><br><span class="muted">Highest outside humidity: ${f.peakOutdoorRH}%${f.at ? ` on ${esc(whTime(f.at))}` : ""}${f.dewPointC != null ? ` at ${f.tempC}°C, dew point ${f.dewPointC}°C` : ""} (${esc(sourceName(f.source))}). Inside, each zone's humidity is the moisture it takes in from outside (plus a little of its own, from door traffic and pallets) over saturation at its own temperature, for every hour ahead; both lines are learned from two weeks of logger readings. A zone peaks when the outside air is both warm and damp, which need not be the hour of the outside humidity peak: the table shows the outside air at each zone's own peak.</span><br>${tag("warn", "Sample data")} <span class="muted">Indoor logger data are synthetic. The dollar figures estimate exposure from the displayed forecast, not measured spoilage or savings.</span></p>`;
    h += `<table><tr><th>Zone</th><th style="width:30%">Expected peak inside</th><th class="n">Zone temperature then</th><th class="n" title="Outside air at the zone's own peak hour">Outside then</th><th class="n">Takes in outside moisture</th><th class="n">Training fit (R²)</th><th class="n">Stock above its limit</th></tr>` +
      d.zones.map(z => `<tr><td><b>${esc(z.zoneId)}</b><br><span class="muted">${esc(z.name)}</span></td><td><div class="bar"><span style="width:${z.predictedPeakRH}%;background:${zc(z.predictedPeakRH)}"></span></div><span class="muted">${z.predictedPeakRH}%${z.peakAt ? " · " + esc(whTime(z.peakAt)) : ""}</span></td><td class="n">${z.tempAtPeakC != null ? z.tempAtPeakC + "°C" : "–"}${z.dewPointAtPeakC != null ? `<br><span class="muted">dew point ${z.dewPointAtPeakC}°C</span>` : ""}</td><td class="n">${z.outsideAtPeak ? `${z.outsideAtPeak.rh}% at ${z.outsideAtPeak.tempC}°C<br><span class="muted">dew point ${z.outsideAtPeak.dewPointC}°C</span>` : "–"}</td><td class="n" title="Slope of the fitted line from outside to inside moisture">${z.gain >= 0.97 ? "all of it" : Math.round(z.gain * 100) + "%"}</td><td class="n">${z.r2}</td><td class="n">${z.unitsAtRisk ? `${num(z.unitsAtRisk)} units, ${z.productsAtRisk} item${z.productsAtRisk === 1 ? "" : "s"}` : "none"}</td></tr>`).join("") + "</table>";
    if (d.moves.length) h += `<table style="margin-top:28px"><tr><th>Move</th><th class="n">Units</th><th class="n">Value</th><th>From</th><th>To</th><th>Why</th></tr>` +
      d.moves.map(m => `<tr><td>${esc(m.name)}</td><td class="n">${num(m.unitsToMove)}</td><td class="n">${usd(m.value)}</td><td>${esc(m.fromZoneName || m.fromZone)} <span class="muted">${m.fromPeakRH}%</span></td><td>${esc(m.toZoneName || m.toZone)} <span class="muted">${m.toPeakRH}%</span></td><td class="muted">${esc(m.whatGoesWrong)} above ${m.limitRH}%${m.confidenceNote ? `<br>${tag("warn", m.confidence === "low" ? "Low confidence" : "Not checked")} ${esc(m.confidenceNote)}` : ""}</td></tr>`).join("") + "</table>";
    if (d.unmoved.length) h += `<p style="color:var(--brick)"><b>No dry zone has room for ${num(d.unmoved.reduce((a, u) => a + u.unitsLeft, 0))} more units</b> (${usd(Math.round(d.valueAtRisk) - Math.round(d.valueMoved))}): close the bay doors and run the dehumidifiers in the zones they stay in.</p>`;
    h += `<p class="muted">Sample dataset (synthetic): warehouse zones and logger readings in data/own. API: GET ${esc(API)}/zones?outdoorPeak=95</p>`;
    $("zones").innerHTML = h;
  } catch (e) { $("zones").innerHTML = `<p class="err">${esc(e.message)}</p>`; }
  finally { await loadZoneAccuracy(); }
}

