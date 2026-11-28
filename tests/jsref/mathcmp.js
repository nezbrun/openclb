'use strict';
// node mathcmp.js in.json out.json : in = {exp: [hex], pow: [[hexx, hexy]]}
const fs = require('fs');
const d = h => Buffer.from(h, 'hex').readDoubleBE(0);
const hex = x => { const b = Buffer.alloc(8); b.writeDoubleBE(x); return b.toString('hex'); };
const inp = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
fs.writeFileSync(process.argv[3], JSON.stringify({ exp: inp.exp.map(h => hex(Math.exp(d(h)))), pow: inp.pow.map(([a, b]) => hex(Math.pow(d(a), d(b)))) }));
