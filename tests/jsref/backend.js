// Reference dump for the Python port: run the JS back end (run.js build) on each synth.json, seed given.
//   node backend.js <manifest.json> <out.json> [seed]
// manifest: [{key, synth}]
'use strict';
const fs = require('fs');
const FE = require('path').join(process.env.CLB_RE_DIR || 'C:/Users/howar/OneDrive/myprojectsshare/VSCode/MPLAB/18f56q35-001-clb/clb-re', 'frontend');
const { build, bitstreamS } = require(FE + '/run.js');
const man = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const seed = process.argv[4] ? +process.argv[4] : 1;
const out = {};
let total = 0;
for (const { key, synth } of man) {
  const json = JSON.parse(fs.readFileSync(synth, 'utf8'));
  const t0 = process.hrtime.bigint();
  try {
    const r = build(json, { seed });
    const ms = Number(process.hrtime.bigint() - t0) / 1e6; total += ms;
    out[key] = { fasm: r.fasm, words: r.words, attempt: r.attempt, iter: r.rt.iter, bles: r.pk.bles.length, cost: r.pl.cost,
      pos: r.pl.pos, ms, s: bitstreamS(r.words, 'x'), mappings: r.nl.outputs.filter(o => o.mapping).map(o => o.mapping) };
  } catch (e) { out[key] = { error: e.message }; }
}
out.__total_ms = total;
fs.writeFileSync(process.argv[3], JSON.stringify(out));
console.log(`JS back end: ${man.length} designs, ${total.toFixed(0)} ms`);
