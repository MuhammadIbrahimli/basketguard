/* Render measured native SAM output into a static, read-only disclosure. */
const fs = require('node:fs');
const crypto = require('node:crypto');
const path = require('node:path');
const root = path.resolve(__dirname, '..');
const BEGIN = '    <!-- NATIVE_SAM_EXAMPLE_BEGIN -->';
const END = '    <!-- NATIVE_SAM_EXAMPLE_END -->';
const KEYS = ['wait', 'early', 'buy'];
const titles = {
  wait: 'Wait for scheduled receipts',
  early: 'Existing truck arrives early',
  buy: 'Buy the missing units'
};
const esc = s => String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c]);

function render(p) {
  if (p.schemaVersion !== 1 || p.sampleOnly !== true || p.sourceUnchanged !== true ||
      p.forecast?.partId !== 'PART001' || !/^2026-12-14[ T]/.test(p.forecast.asOf) ||
      !/^[a-f0-9]{40}$/.test(p.provenance.checkedOutCommit) ||
      !/^https:\/\/github\.com\/[^/]+\/[^/]+\/actions\/runs\/[0-9]+$/.test(p.provenance.run) ||
      p.options?.length !== 3 || !KEYS.includes(p.recommendation)) throw Error('Unexpected SAM proof schema');
  const f = p.forecast;
  if (f.orderWindowDays !== 14 || f.shelfLifeDays !== 21 || f.buyUnits !== 50 || f.buyArrival.slice(0,10) !== '2026-12-15')
    throw Error('Unexpected contest case');
  const ids = new Set();
  const rows = p.options.map((o, i) => {
    if (o.key !== KEYS[i] || !Number.isInteger(o.readyByDay) || o.readyByDay < 0 ||
        !/^[0-9]+\.[0-9]{2}$/.test(o.purchaseCostUsd) ||
        !/^[0-9a-f-]{36}$/i.test(o.snapshotId)) throw Error('Incomplete native snapshot');
    ids.add(o.snapshotId);
    // A US currency display, not a business calculation in the browser.
    const cost = o.purchaseCostUsd.endsWith('.00') ? o.purchaseCostUsd.slice(0,-3) : o.purchaseCostUsd;
    return '          <tr><th scope="row">' + esc(titles[o.key]) + (o.key === 'buy' ? ' (next day)' : '') +
      '</th><td>' + o.readyByDay + '</td><td>$' + cost + '</td></tr>';
  });
  if (ids.size !== 3) throw Error('Native snapshots are not distinct');
  return [
    BEGIN,
    '    <section class="judgepath" id="scoSamExample">',
    '      <details><summary><b>Compare the first decision in SCO</b> · saved contest example</summary>',
    '        <p>Dec 14, 2026 · Candy Canes. SCO made one warehouse snapshot per option. BasketGuard calculated readiness from each one, then SCO ranked the options.</p>',
    '        <p>Counts are modeled packing readiness by the end of Dec 14, across open orders needing this part in the 14-day plan. They are not actual dispatches or just the orders in the first card.</p>',
    '        <table>',
    '          <thead><tr><th scope="col">Scenario</th><th scope="col">Orders ready</th><th scope="col">Estimated purchase cost</th></tr></thead>',
    '          <tbody>', ...rows, '          </tbody>',
    '        </table>',
    '        <p><b>SCO ranked first:</b> ' + esc(titles[p.recommendation]) + '. This assumes the supplier brings the truck in that day. It is not a confirmation.</p>',
    '        <p class="src">Saved from a clean test. No purchase was committed or sent, and the source warehouse did not change. <a href="' + esc(p.provenance.run) + '">Test run</a> · <a href="https://github.com/MuhammadIbrahimli/basketguard/blob/main/docs/native-sam-receipt.v1.json">Machine-readable results</a> · <a href="https://github.com/MuhammadIbrahimli/basketguard/tree/main/examples/native-sam">Reproduce the comparison</a></p>',
    '      </details>',
    '    </section>',
    END
  ].join('\n');
}

function assertSameInput(proof) {
  const collect = dir => fs.readdirSync(path.join(root,dir), {withFileTypes:true}).flatMap(f => {
    const relative = dir + '/' + f.name;
    return f.isDirectory() ? collect(relative) : f.isFile() && f.name.endsWith('.csv') ? [relative] : [];
  });
  const paths = [
    'Dockerfile','docker-compose.yml','python/basketguard_action_chain_plan.py','python/basketguard_logic.py',
    'examples/native-sam/Shortage.cls','examples/native-sam/Compare.cls','examples/native-sam/replay.py',...collect('data')
  ].sort();
  const recorded = proof.provenance.inputSha256;
  if (!recorded || Object.keys(recorded).sort().join('\n') !== paths.join('\n'))
    throw Error('Known native SAM replay inputs changed. Re-run the opt-in replay first.');
  for (const p of paths) {
    const got = crypto.createHash('sha256').update(fs.readFileSync(path.join(root,p))).digest('hex');
    if (got !== recorded[p]) throw Error('Native SAM receipt does not match ' + p + '. Re-run the opt-in replay first.');
  }
}

if (require.main === module) {
  const proof = JSON.parse(fs.readFileSync(path.join(root, 'docs/native-sam-receipt.v1.json'),'utf8'));
  const htmlPath = path.join(root,'dashboard/index.html');
  const html = fs.readFileSync(htmlPath,'utf8');
  const start = html.indexOf(BEGIN), end = html.indexOf(END);
  const fragment = render(proof);
  assertSameInput(proof);
  if (process.argv.includes('--print')) {
    process.stdout.write(fragment);
  } else if (process.argv.includes('--check')) {
    if (start < 0 || end <= start || html.slice(start,end+END.length) !== fragment)
      throw Error('Embedded native SAM example differs from the measured CI receipt');
    if (start >= html.indexOf('<main id="warehouse">') || !html.includes('<main id="warehouse">'))
      throw Error('The frozen comparison must be visible without a warehouse lease');
    const compare = process.argv.indexOf('--compare');
    if (compare !== -1) {
      const fresh = JSON.parse(fs.readFileSync(process.argv[compare+1], 'utf8'));
      render(fresh); // Validate version, source evidence, and all three distinct native snapshot IDs.
      assertSameInput(fresh);
      const stable = receipt => ({
        forecast: receipt.forecast,
        values: receipt.options.map(o => [o.key,o.readyByDay,o.purchaseCostUsd]),
        recommendation: receipt.recommendation,
        digest: receipt.provenance.containerDigest
      });
      if (JSON.stringify(stable(fresh)) !== JSON.stringify(stable(proof)))
        throw Error('A fresh native replay did not reproduce the frozen recommendation and impacts');
    }
  } else {
    const hook = '  <section class="hello">';
    if ((start < 0 && !html.includes(hook)) || (start >= 0 && end <= start)) throw Error('Expected insertion point missing');
    const next = start < 0 ? html.replace(hook, fragment + '\n\n' + hook) : html.slice(0,start) + fragment + html.slice(end+END.length);
    fs.writeFileSync(htmlPath,next,'utf8');
  }
}

module.exports = {render, BEGIN, END};
