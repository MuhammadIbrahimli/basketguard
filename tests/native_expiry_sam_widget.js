const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const read = p => fs.readFileSync(p,"utf8");
const source = read("dashboard/js/native-expiry-sam.js");
const html = read("dashboard/index.html");
assert.match(html,/id="expirySam" hidden/);
assert.match(html,/id="openCurrentSam" href="#currentSam" hidden/);
assert.match(html,/BG_FILE:js\/native-expiry-sam\.js/);
assert.ok(html.indexOf('id="expirySam"')<html.indexOf('<main id="warehouse">'));
const ipm=read("module.xml");
assert.match(ipm,/<SourcesRoot>src<\/SourcesRoot>/);
assert.match(ipm,/<Resource Name="BasketGuard.PKG"/);
assert.match(ipm,/<FileCopy Name="dashboard\/" Target="\$\{mgrdir\}basketguard\/dashboard\//);
assert.match(read("Dockerfile"),/^COPY \. \/opt\/basketguard$/m);
assert.ok(fs.existsSync("src/BasketGuard/NativeExpirySam.cls"));

function fixture(isStatic=false) {
  const el=()=>({hidden:true,listeners:{},textContent:"",addEventListener(n,f){this.listeners[n]=f}});
  const report=el(),button=el(),details=el(),notice=el(),evidence=el();
  const rows={list:[],replaceChildren(){this.list=[]},insertRow(){const cells=[];this.list.push(cells);return {insertCell(){const c={};cells.push(c);return c;}};}};
  const inner={details,button,"[role=status]":notice,"[data-expiry-result]":report,tbody:rows,"[data-expiry-evidence]":evidence};
  const section={hidden:true,querySelector:key=>inner[key]};
  const receipt=JSON.parse(read("dashboard/native-expiry-sam.v1.json"));
  const fixedUid="01234567-890a-1234-bcde-567890abcdef";
  const st={section,report,button,notice,rows,calls:0,events:{},openUid:fixedUid,
    reply:{status:"matched",issueUid:fixedUid,caseKey:receipt.model.caseKey,result:receipt}};
  vm.runInNewContext(source, {STATIC:isStatic,API:"/api/basketguard-3",AbortController,
    clearTimeout:()=>{},setTimeout:()=>1,
    document:{getElementById:()=>section,querySelector:s=>st.openUid&&s.includes(st.openUid)?{}:null,addEventListener:(n,f)=>st.events[n]=f},
    fetch:async (url,opts)=>{assert.equal(url,"/api/basketguard-3/native-sam-expiry");assert.equal(opts.redirect,"error");assert.equal(opts.cache,"no-store");++st.calls;return {ok:true,json:async()=>st.reply}}
  });
  return st;
}
(async()=>{
  const off=fixture({savedAt:"fixture"}); assert.equal(off.section.hidden,true); assert.equal(off.calls,0); assert.equal(off.button.listeners.click,undefined);
  const on=fixture(); assert.equal(on.section.hidden,false); assert.equal(on.calls,0,"standalone landing requires no expiry GET");
  await on.button.listeners.click(); assert.equal(on.report.hidden,false);
  assert.deepEqual(on.rows.list.map(row=>row.slice(1).map(t=>t.textContent)),[[14,50],[14,0],[0,0]]);
  assert.match(on.rows.list[0][0].textContent,/SCO ranked first/);
  on.openUid="different"; await on.button.listeners.click(); assert.equal(on.report.hidden,true);
  on.reply={status:"stale"}; await on.button.listeners.click(); assert.equal(on.report.hidden,true);assert.match(on.notice.textContent,/No recorded native run/);
  on.events.click({target:{closest:()=>({})}});assert.equal(on.report.hidden,true);
  console.log("PASS exact widget rows, stale/mismatched issue hidden, static has no controls or requests, packaging mounts dashboard and class.");
})().catch(e=>{console.error(e);process.exitCode=1});
