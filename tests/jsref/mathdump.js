// Math.pow / Math.exp bit patterns at the arguments the annealer uses, to compare with Python's math.pow / math.exp.
//   node mathdump.js <out.json>
'use strict';
const fs = require('fs');
const hex = x => { const b = Buffer.alloc(8); b.writeDoubleBE(x); return b.toString('hex'); };
const pw = [], ex = [];
for (const iters of [20400, 21200, 26400, 71200]) {
  for (let it = 0; it < iters; it++) pw.push(hex(2.0 * Math.pow(0.002, it / iters)));
}
// exp((cur - c) / T) for integer deltas -1..-60 and T over the schedule of the largest design
const iters = 71200;
for (let it = 0; it < iters; it += 7) { const T = 2.0 * Math.pow(0.002, it / iters); for (let dc = 1; dc <= 60; dc += 1 + (it % 5)) ex.push(hex(Math.exp(-dc / T))); }
fs.writeFileSync(process.argv[2], JSON.stringify({ pw, ex }));
console.log(`pow ${pw.length}, exp ${ex.length}`);
