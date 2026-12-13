// Runs the API explorer (dashboard/docs.html) against the live API with a tiny DOM stub:
// it must list every operation of the generated OpenAPI spec, and "Try it" must call the API.
// Usage: node tests/docs_smoke.js [baseUrl] [user:pass]
const fs = require("fs");
const base = process.argv[2] || "http://localhost:52773/api/basketguard";
const auth = "Basic " + Buffer.from(process.argv[3] || "superuser:SYS").toString("base64");
const html = fs.readFileSync(__dirname + "/../dashboard/docs.html", "utf8");
const script = html.split("<script>")[1].split("</script>")[0];
const els = {};
const parts = {};
const mk = id => ({ id, innerHTML: "", textContent: "", value: "", href: "",
  querySelector(sel) {
    const k = id + " " + sel;
    if (sel === "textarea") return null;
    if (!parts[k]) parts[k] = { innerHTML: "", textContent: "", value: sel.includes("item") ? "PART003" : "", onclick: null };
    return parts[k];
  } });
const el = id => els[id] || (els[id] = mk(id));
global.document = { getElementById: el };
global.location = { pathname: new URL(base).pathname + "/docs", search: "", origin: new URL(base).origin };
const realFetch = fetch;
global.fetch = (url, opts = {}) => realFetch(new URL(url, base).href, Object.assign({}, opts, { headers: Object.assign({ Authorization: auth }, opts.headers || {}) }));
eval(script.replace("(async () => {", "global.__main = (async () => {"));
setTimeout(async () => {
  const spec = await (await fetch(base + "/openapi.json")).json();
  const want = Object.values(spec.paths).reduce((a, p) => a + Object.keys(p).length, 0);
  const got = (el("ops").innerHTML.match(/<details class="op"/g) || []).length;
  console.log("operations listed:", got, "of", want);
  const lotOp = spec.paths["/lots/next/{item}"].get;
  await tryIt("probe", "get", "/lots/next/{item}", lotOp, spec.servers[0].url);
  const st = parts["probe .status"].innerHTML.replace(/<[^>]+>/g, "");
  const out = parts["probe .out"].textContent;
  console.log("try it:", st);
  if (got !== want || !st.startsWith("HTTP 200") || !out.includes('"found"')) { console.error("FAIL"); process.exit(1); }
  console.log("DOCS OK");
}, 3000);
