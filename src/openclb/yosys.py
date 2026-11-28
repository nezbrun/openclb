"""Yosys for the CLB flows: Verilog -> LUT1..4 / DFF / IB / OB netlist (Yosys JSON), the same script as the original
frontend/synth.mjs. Yosys runs as WebAssembly (yowasp-yosys), so no native Yosys install is needed.

  synthesize({'main.v': text, ...}, top='main') -> (netlist dict, log text)
"""
import json
import os
import shutil
import tempfile

CELLS = r"""
(* blackbox *) module LUT1(input I0, output O); parameter [1:0] INIT = 0; endmodule
(* blackbox *) module LUT2(input I0, I1, output O); parameter [3:0] INIT = 0; endmodule
(* blackbox *) module LUT3(input I0, I1, I2, output O); parameter [7:0] INIT = 0; endmodule
(* blackbox *) module LUT4(input I0, I1, I2, I3, output O); parameter [15:0] INIT = 0; endmodule
(* blackbox *) module DFF(input CLK, D, output Q); endmodule
(* blackbox *) module IB(input P, output O); endmodule
(* blackbox *) module OB(input I, output P); endmodule
(* blackbox *) module CLB_COUNTER(input CLK, STOP, RESET, output COUNT_IS_0, COUNT_IS_1, COUNT_IS_2, COUNT_IS_3,
  COUNT_IS_4, COUNT_IS_5, COUNT_IS_6, COUNT_IS_7); endmodule
"""
# (CLB_COUNTER is the PIC16F131xx hardware counter; the Q35 has none, and its back end rejects the cell.)

MAP = r"""
module \$lut (A, Y);
  parameter WIDTH = 0;
  parameter LUT = 0;
  input [WIDTH-1:0] A;
  output Y;
  generate
    if (WIDTH == 1) LUT1 #(.INIT(LUT)) _TECHMAP_REPLACE_ (.I0(A[0]), .O(Y));
    else if (WIDTH == 2) LUT2 #(.INIT(LUT)) _TECHMAP_REPLACE_ (.I0(A[0]), .I1(A[1]), .O(Y));
    else if (WIDTH == 3) LUT3 #(.INIT(LUT)) _TECHMAP_REPLACE_ (.I0(A[0]), .I1(A[1]), .I2(A[2]), .O(Y));
    else if (WIDTH == 4) LUT4 #(.INIT(LUT)) _TECHMAP_REPLACE_ (.I0(A[0]), .I1(A[1]), .I2(A[2]), .I3(A[3]), .O(Y));
    else wire _TECHMAP_FAIL_ = 1;
  endgenerate
endmodule
module \$_DFF_P_ (input D, C, output Q);
  DFF _TECHMAP_REPLACE_ (.CLK(C), .D(D), .Q(Q));
endmodule
"""


def _script(vfiles, top):
    return '; '.join([
        f"read_verilog -sv {' '.join(vfiles)}",
        'read_verilog -lib clb_cells.v',
        f'hierarchy -check -top {top}',
        'proc', 'flatten', 'delete t:$scopeinfo', 'opt_expr', 'opt_clean', 'check',
        'opt -nodffe -nosdff', 'fsm', 'opt -nodffe -nosdff', 'wreduce', 'peepopt', 'opt_clean',
        'memory -nomap', 'opt_clean', 'memory_map', 'opt -nodffe -nosdff',   # LUT tables / ROMs -> logic
        'techmap', 'opt -nodffe -nosdff',
        'dfflegalize -cell $_DFF_P_ 0',   # the CLB FF is a plain rising-edge DFF, init 0: enables/resets -> logic
        'opt -nodffe -nosdff',            # (plain opt would merge them back into $_SDFFE_ etc.)
        'abc -lut 4', 'opt_clean',
        'techmap -map clb_map.v', 'opt_clean',
        'iopadmap -bits -inpad IB O:P -outpad OB I:P',
        'setundef -zero', 'hierarchy -check', 'check -assert',
        'stat',
        'write_json synth.json',
    ])


class YosysError(RuntimeError):
    pass


def synthesize(files, top='main'):
    """files: {file name: Verilog text}. Returns (netlist as a dict, Yosys log text)."""
    import yowasp_yosys
    vfiles = [f for f in files if f.endswith('.v') or f.endswith('.sv')]
    work = tempfile.mkdtemp(prefix='openclb-yosys-')
    try:
        for name, text in files.items():
            with open(os.path.join(work, name), 'w', encoding='utf-8', newline='\n') as fh:
                fh.write(text)
        for name, text in (('clb_cells.v', CELLS), ('clb_map.v', MAP)):
            with open(os.path.join(work, name), 'w', encoding='utf-8', newline='\n') as fh:
                fh.write(text)
        cwd = os.getcwd()
        os.chdir(work)
        try:
            rc = yowasp_yosys.run_yosys(['-q', '-l', 'yosys.log', '-p', _script(vfiles, top)])
        finally:
            os.chdir(cwd)
        log = ''
        if os.path.exists(os.path.join(work, 'yosys.log')):
            with open(os.path.join(work, 'yosys.log'), encoding='utf-8', errors='replace') as fh:
                log = fh.read()
        if rc != 0 or not os.path.exists(os.path.join(work, 'synth.json')):
            tail = '\n'.join(l for l in log.splitlines() if 'ERROR' in l or 'Error' in l) or log[-2000:]
            raise YosysError(f'Yosys failed (exit {rc}):\n{tail}')
        with open(os.path.join(work, 'synth.json'), encoding='utf-8') as fh:
            return json.load(fh), log
    finally:
        shutil.rmtree(work, ignore_errors=True)
