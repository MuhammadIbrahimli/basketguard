// Runs the dashboard script against the live API with a tiny DOM stub (no browser needed).
// Usage: node tests/dashboard_smoke.js [baseUrl] [user:pass]
const fs = require("fs");
const base = process.argv[2] || "http://localhost:42773/api/basketguard";
const auth = "Basic " + Buffer.from(process.argv[3] || "superuser:SYS").toString("base64");
const html = fs.readFileSync(__dirname + "/../dashboard/index.html", "utf8");
const script = html.split("<script>")[1].split("</script>")[0];
const els = {};
const el = id => els[id] || (els[id] = { id, innerHTML: "", textContent: "", value: "", onclick: null });
global.document = { getElementById: el, querySelectorAll: () => [], querySelector: () => null, createElement: () => ({}) };
global.CSS = { escape: s => s };
global.location = { pathname: new URL(base).pathname + "/", hash: "" };
const realFetch = fetch;
global.fetch = (url, opts = {}) => realFetch(new URL(url, base).href, Object.assign({}, opts, { headers: Object.assign({ Authorization: auth }, opts.headers || {}) }));
global.window = global;
eval(script);
setTimeout(() => {
  const errors = Object.values(els).filter(e => /class="err"|class="card err"/.test(e.innerHTML));
  const need = ["tiles", "cases", "shortages", "suppliers", "humidity", "revenue", "zones", "expiring", "lot", "item"];
  const empty = need.filter(k => !els[k] || els[k].innerHTML.length < 40);
  for (const k of need) console.log(k.padEnd(10), (els[k] ? els[k].innerHTML.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim() : "").slice(0, 160));
  console.log("header    ", el("asofText").textContent);
  console.log("lede      ", el("lede").textContent);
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
