/* Dedicated static/browser contract for the current-case native SAM widget. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const source = fs.readFileSync("dashboard/js/native-sam.js", "utf8");
const html = fs.readFileSync("dashboard/index.html", "utf8");
assert.match(html, /id="currentSam" hidden/);
assert.ok(html.indexOf('id="currentSam"') < html.indexOf('<main id="warehouse">'));
assert.match(html, /BG_FILE:js\/native-sam\.js/);

function mocked() {
  const el = () => ({hidden:true,listeners:{},textContent:"",addEventListener(event, fn) {this.listeners[event]=fn}});
  const feedback = el(), results = el(), verify = el(), details = el(), judgeLink = el(), scope = el(), shortcut = el();
  const rows = {list:[], replaceChildren(){ this.list=[]; },
    insertRow(){ const cells=[]; this.list.push(cells); return {insertCell(){const c={}; cells.push(c); return c;}};}};
  const caseCard = {dataset:{issue:"issue-1"}};
  const els = {details, "[role=status]":feedback,"[data-results]":results,"[data-evidence]":judgeLink,
    tbody:rows, "[data-scope]":scope, button:verify};
  const section = {hidden:true,querySelector:k=>els[k]};
  const bag = {calls:0, section, rows, verify, details, shortcut, feedback, results, docEvents:{}, judgeLink, caseCard};
  const context = vm.createContext({
    STATIC:null, demoBusy:false, API:"/api/basketguard-2", AbortController,
    clearTimeout:()=>{}, setTimeout:()=>1,
    document: {getElementById:id=>id==="openCurrentSam"?shortcut:section, querySelector:()=>caseCard, addEventListener:(n,f)=>bag.docEvents[n]=f },
    fetch: async (url, options)=>{
      assert.equal(url,"/api/basketguard-2/native-sam-case");
      assert.equal(options.redirect,"error");
      assert.equal(options.cache,"no-store");
      bag.calls++;
      if (bag.pending) await bag.pending(options.signal);
      return {ok:true,json:async()=>bag.reply};
    }
  });
  vm.runInContext(source, context);
  return bag;
}
(async ()=>{
  let m = mocked();
  assert.equal(m.section.hidden,false);
  assert.equal(m.calls,0,"does not query or block first paint");
  m.reply={status:"stale"};
  await m.verify.listeners.click();
  assert.equal(m.results.hidden,true);
  assert.match(m.feedback.textContent,/No native run matches/);
  const model={caseKey:"abc123",inputDigest:"fixture",partName:"Candy Canes",asOf:"2026-12-14 08:00:00",buyUnits:50,buyArrival:"2026-12-15 08:00:00"};
  m.reply={status:"matched",issueUid:"issue-1",caseKey:model.caseKey,inputDigest:model.inputDigest,result:{
    model,recommended:"early",evidence:{run:"12345"},outcomes:[
      {key:"wait",ready:36,purchaseCostUsd:"0.00"},
      {key:"early",ready:90,purchaseCostUsd:"0.00"},
      {key:"buy",ready:50,purchaseCostUsd:"120.00"}]}};
  const beforeClick = m.calls;
  await m.shortcut.listeners.click();
  assert.equal(m.details.open,true);
  assert.equal(m.calls,beforeClick+1,"one shortcut click initiates exactly one GET");
  assert.equal(m.results.hidden,false);
  assert.equal(m.rows.list.length,3);
  assert.match(m.rows.list[1][0].textContent,/SCO ranked first/);
  assert.match(m.feedback.textContent,/not a fresh calculation/);
  m.caseCard.dataset.issue="new-issue";
  await m.verify.listeners.click();
  assert.equal(m.results.hidden,true,"old current-case proof must not attach to a new card");
  m.caseCard.dataset.issue="issue-1";
  await m.verify.listeners.click();
  assert.equal(m.results.hidden,false);
  m.docEvents.click({target:{closest:()=>({})}});
  assert.equal(m.results.hidden,true,"potential warehouse change hides the match");
  let signal, resolve;
  m.pending = s => new Promise(r => { signal=s; resolve=r; });
  const late = m.shortcut.listeners.click();
  m.docEvents["basketguard:decision-refresh"]();
  assert.equal(signal.aborted,true,"refresh aborts the old read");
  resolve();
  await late;
  assert.equal(m.results.hidden,true,"late verification cannot restore stale proof");
  console.log("PASS read-only matching widget: no startup request; stale/different issues hidden; action invalidation");
})().catch(e=>{console.error(e);process.exitCode=1});
