"""Offline CLB back end for the PIC18-Q35: Yosys netlist -> place & route -> FASM -> 418-word bitstream, and the output
files (out.fasm, bitstream.json, bitstream.S, clb_output_mappings.h).

Port of clb-re/frontend/run.js (library part; its --selftest is tests/selftest_q35.py).

  build(netlist, opts=None, **kw) -> dict(fasm, words, nl, pk, pl, rt, attempt)
      opts / kw: seed (default 1), attempts (8), top ('main'), maxIter (60), edgeCost (feature -> cost >= 0)
  write_outputs(r, out_dir, name, sym='clb_config')
  bitstream_s(words, name, sym='clb_config') -> text
  output_mappings(nl, name) -> text
  bitstream_json(words) -> text
"""
import json as _json
import os

from .pnr import placeAndRoute
from .assemble import assemble
from ..util import ClbError
from ..autoload import s_lines as autoload_end


def build(json, opts=None, **kw):
    opts = dict(opts or {}, **kw)
    r = placeAndRoute(json, opts)
    a = assemble(r['fasm'])
    if a['unhandled']:
        raise ClbError('assembler did not understand:\n  ' + '\n  '.join(a['unhandled']))
    return {**r, 'words': a['words']}


def _hex4(v):
    return f'0x{v:04X}'


# sym: name stem of the labels/psect (default clb_config -> _start_clb_config/_end_clb_config, as MCC uses).
# Use distinct stems to link several bitstreams into one firmware (C side: extern uint32_t start_<sym>;).
def bitstream_s(words, name, sym=None, autoload=None):
    """autoload: byte address for the CLB's automatic configuration at start-up (CLBSU = ON, CLBSA = address >> 8):
    an absolute psect at that address (openclb build --autoload). None (default): relocatable, 256-byte aligned."""
    if sym is None:   # (JS default parameter: undefined -> 'clb_config')
        sym = 'clb_config'
    body = '\n'.join('    DW  ' + _hex4(v) for v in words)
    psect = (f'PSECT  {sym},global,class=CONST,delta=1,noexec,keep,reloc=100h\n' if autoload is None else
             f'PSECT  {sym},global,class=CONST,delta=1,abs,ovrld,noexec,keep\nORG  0x{autoload:X}\n')
    return (f'/* CLB bitstream for PIC18F56Q35 family, generated offline by clb-re/frontend (design: {name}) */\n'
            f'#include <xc.inc>\n'
            f'GLOBAL  _start_{sym}\n'
            f'GLOBAL  _end_{sym}\n'
            + psect +
            f'_start_{sym}:\n'
            f'{body}\n'
            f'_end_{sym}:\n'
            + (autoload_end() if autoload is not None else ''))


def bitstream_json(words):
    """bitstream.json text, as JSON.stringify writes it"""
    return _json.dumps({'clb': 'pic18fxxq35', 'bitstream': [_hex4(v) for v in words]}, separators=(',', ':'))


def _write(path, text):
    with open(path, 'w', encoding='utf-8', newline='') as fh:
        fh.write(text)


def write_outputs(r, out_dir, name, sym=None, fmt='S', autoload=None):
    """fmt 'S' (default, as the JS): bitstream.S; 'c': bitstream.c instead (the words as a const array, see
    csource.py), and clb_output_mappings.h then also declares start_<sym> / end_<sym>"""
    os.makedirs(out_dir, exist_ok=True)
    _write(os.path.join(out_dir, 'out.fasm'), r['fasm'])
    _write(os.path.join(out_dir, 'bitstream.json'), bitstream_json(r['words']))
    s_text = bitstream_s(r['words'], name, sym, autoload)
    h_text = output_mappings(r['nl'], name)
    if fmt == 'c':
        from ..csource import from_asm, add_decl
        _write(os.path.join(out_dir, 'bitstream.c'), from_asm(s_text, 'q35', sym))
        h_text = add_decl(h_text, 'q35', sym, len(r['words']), autoload is not None)
    else:
        _write(os.path.join(out_dir, 'bitstream.S'), s_text)
    _write(os.path.join(out_dir, 'clb_output_mappings.h'), h_text)


# Like the vendor's clb1_output_mappings.h: where each peripheral signal (TRISxn, TMRnRST) was placed, and the
# firmware lines that connect it. Empty (comment only) if the design uses none.
def output_mappings(nl, name):
    maps = [o['mapping'] for o in nl['outputs'] if o.get('mapping')]
    lines = [f"// Device signal {m['signal']} was mapped to clb port {m['out']}\n//   firmware: {m['firmware']}\n"
             f"#define CLB_MAP_{m['signal']}_INDEX {m['index']}   /* {m['out']}: 0-7 = CLBOUTL0-7, 8-15 = CLBOUTH0-7 */"
             for m in maps]
    return (f'/* CLB output mappings for peripheral signals, generated offline by clb-re/frontend (design: {name}).\n'
            f'   If no peripheral signals are used, this file is empty. */\n#ifndef CLB_OUTPUT_MAPPINGS_H\n'
            f'#define CLB_OUTPUT_MAPPINGS_H\n'
            + ('\n'.join(lines) + '\n' if lines else '') + '#endif\n')


# JS names
bitstreamS, writeOutputs, outputMappings = bitstream_s, write_outputs, output_mappings
