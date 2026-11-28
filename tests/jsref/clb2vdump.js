// Reference dump for the Python port: clb2v.js on each design.clb.
//   node clb2vdump.js <manifest.json> <out.json>     manifest: [{key, clb}]
'use strict';
const fs = require('fs');
const FE = require('path').join(process.env.CLB_RE_DIR || 'C:/Users/howar/OneDrive/myprojectsshare/VSCode/MPLAB/18f56q35-001-clb/clb-re', 'frontend');
const { clbToVerilog } = require(FE + '/clb2v.js');
const man = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const out = {};
for (const { key, clb } of man) {
  try { out[key] = clbToVerilog(fs.readFileSync(clb, 'utf8')); } catch (e) { out[key] = { error: e.message }; }
}
fs.writeFileSync(process.argv[3], JSON.stringify(out));
console.log(`clb2v dump: ${man.length} files`);
