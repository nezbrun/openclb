// Reference dump for the Python port: step sim.js on bitstreams and netsim.js on the netlist with a pseudo-random
// stimulus (and hold cycles); record every output every cycle.
//   node simdump.js <manifest.json> <out.json> [cycles]
// manifest: [{key, synth, bitstreams: [[418 words], ...]}]
'use strict';
const fs = require('fs');
const FE = require('path').join(process.env.CLB_RE_DIR || 'C:/Users/howar/OneDrive/myprojectsshare/VSCode/MPLAB/18f56q35-001-clb/clb-re', 'frontend');
const { createSim } = require(FE + '/sim.js');
const { createNetSim } = require(FE + '/netsim.js');
const { loadNetlist } = require(FE + '/pnr.js');
const man = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const cycles = process.argv[4] ? +process.argv[4] : 3000;
const enc = o => o.pin.join('') + o.pinPulse.join('') + o.swout.join('') + o.irq.join('');
const holdAt = t => (t % 997) < 2;
function run(sim, sources, seed) {
  let s = seed >>> 0;
  const rnd = () => { s ^= s << 13; s >>>= 0; s ^= s >>> 17; s ^= s << 5; s >>>= 0; return s & 1; };
  const tr = [];
  for (let t = 0; t < cycles; t++) {
    const raw = {}; for (const src of sources) raw[src] = rnd();
    const f = x => raw[x] || 0;
    tr.push(enc(sim.step(f, holdAt(t))));
  }
  return tr.join(' ');
}
const out = {};
const all64 = [...Array(64).keys()];
for (const { key, synth, bitstreams } of man) {
  const nl = loadNetlist(JSON.parse(fs.readFileSync(synth, 'utf8')));
  const sources = [...new Set(nl.inputs.map(i => i.src))];
  const r = { net: run(createNetSim(nl), sources, 12345), bits: [] };
  for (const w of bitstreams) {
    const a = createSim(w), b = createSim(w);
    r.bits.push({ nlsrc: run(a, sources, 12345), all: run(b, all64, 777), errors: [...a.errors, '|', ...b.errors] });
  }
  out[key] = r;
}
fs.writeFileSync(process.argv[3], JSON.stringify(out));
console.log(`sim dump: ${man.length} designs`);
