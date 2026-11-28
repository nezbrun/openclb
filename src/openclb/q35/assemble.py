"""FASM -> PIC18-Q35 CLB bitstream assembler, using only the decoded rules in clb-re/FORMAT.md.

Port of clb-re/tools/assemble.js (library part; the --verify loop lives in tests/equiv_q35.py).

  assemble(fasm_text) -> {'words': [418 ints], 'unhandled': [lines]}
"""
import re

N_WORDS = 418


def ROW_BASE(r):
    return 34 + 24 * r


SYNC = {'ASYNC': 0, 'SYNC': 1, 'POSEDGE': 3, 'NEGEDGE': 7}
# LUT input select codes per input LI0..LI3 (FORMAT.md table). Keys are FASM source names. LI0 8, LI1 6/10, LI2 11
# and LI3 8/10 were measured on silicon (clb-route-test; no vendor sample uses them; names follow the vendor pattern).
LI = [
    {'ROW_R_SIB_IN_A': 1, 'SELF': 2, 'N': 3, 'NE': 4, 'W': 5, 'ROW_R_ROW_IN_A': 6, 'ROW_R_ROW_IN_E': 7,
     'ROW_N_ROW_IN_H': 8, 'ROW_S_ROW_IN_E': 9, 'ROW_N_ROW_IN_F': 10, 'ROW_S_ROW_IN_C': 11},
    {'ROW_R_SIB_IN_B': 1, 'SELF': 2, 'E': 3, 'W': 4, 'NW': 5, 'ROW_R_ROW_IN_B': 6, 'ROW_R_ROW_IN_F': 7,
     'ROW_N_ROW_IN_D': 8, 'ROW_S_ROW_IN_G': 9, 'ROW_N_ROW_IN_B': 10, 'ROW_S_ROW_IN_A': 11},
    {'ROW_R_SIB_IN_C': 1, 'SELF': 2, 'S': 3, 'E': 4, 'SE': 5, 'ROW_R_ROW_IN_C': 6, 'ROW_R_ROW_IN_G': 7,
     'ROW_N_ROW_IN_H': 8, 'ROW_S_ROW_IN_E': 9, 'ROW_N_ROW_IN_F': 10, 'ROW_S_ROW_IN_C': 11},
    {'ROW_R_SIB_IN_D': 1, 'SELF': 2, 'N': 3, 'S': 4, 'SW': 5, 'ROW_R_ROW_IN_D': 6, 'ROW_R_ROW_IN_H': 7,
     'ROW_N_ROW_IN_D': 8, 'ROW_S_ROW_IN_G': 9, 'ROW_N_ROW_IN_B': 10, 'ROW_S_ROW_IN_A': 11},
]


def LINE(l):
    return 'ABCDEFGH'.find(l)


_A = re.ASCII
_RE = {k: re.compile(p, _A) for k, p in {
    'in_mux': r"PINCFG\.IN(\d+)\.MUX\[5:0\] = 6'b([01]{6})",
    'in_sync': r'PINCFG\.IN(\d+)\.SYNCMODE\.(\w+)',
    'sig_out': r'PINCFG\.SIG_OUT(\d+)\.SYNCMODE\.(\w+)',
    'lut': r"BLE_C(\d)R(\d+)\.BLE0\.LUT\.INIT\[15:0\] = 16'b([01]{16})",
    'flopsel': r'BLE_C(\d)R(\d+)\.BLE0\.FLOPSEL\.(ENABLE|DISABLE)',
    'li': r'BLE_C(\d)R(\d+)\.BLE0_LI(\d)\.(\w+)',
    'sib': r'ROW_X1R(\d+)\.SIB_IN_([A-D])\.IN(\d+)',
    'row_out': r'ROW_X1R(\d+)\.ROW_OUT_([A-H])\.BLE_C(\d)',
    'row_in': r'ROW_X1R(\d+)\.ROW_IN_([A-H])\.ROW_(\d+S|R)_ROW_OUT_[A-H]',
    'opad0_ble': r'OPAD_C8R(\d+)\.OPAD0_O\.BLE_C(\d)',
    'opad0_row': r'OPAD_C8R(\d+)\.OPAD0_O\.ROW_R_ROW_IN_([A-D])',
    'opad1_ble': r'OPAD_C8R(\d+)\.OPAD1_O\.BLE_C(\d)',
    'opad1_row': r'OPAD_C8R(\d+)\.OPAD1_O\.ROW_R_ROW_IN_([A-D])',
    'irq': r'INTPAD_C0Y0\.OPAD(\d)_O\.BLE_C(\d)R(\d+)',
    'data_out': r'PINCFG\.DATA_OUT(\d+)\.SYNCMODE\.(SYNC|POSEDGE|NEGEDGE)',
    'data_out_async': r'PINCFG\.DATA_OUT\d+\.SYNCMODE\.ASYNC',
}.items()}
_COMMENT = re.compile('#[^\n\r\u2028\u2029]*')   # JS /#.*/ (. stops at any JS line terminator)
_NL = re.compile(r'\r?\n')
_JS_WS = ' \t\n\v\f\r             ' \
         '    　﻿'


def assemble(fasmText):
    w = [0] * N_WORDS
    for i in range(32):
        w[i] = 0x0040
    unhandled = []

    def setField(word, shift, width, val):
        # JS: m = ((1 << width) - 1) << shift; w[word] = (w[word] & ~m) | ((val << shift) & m)  (all < 2^31 here)
        m = ((1 << width) - 1) << shift
        w[word] = (w[word] & ~m) | ((val << shift) & m)

    R = _RE
    for line in _NL.split(fasmText):
        line = _COMMENT.sub('', line, count=1).strip(_JS_WS)
        if not line:
            continue
        m = R['in_mux'].fullmatch(line)
        if m:
            setField(int(m[1]), 0, 6, int(m[2], 2)); continue
        m = R['in_sync'].fullmatch(line)
        if m and m[2] in SYNC:
            setField(int(m[1]), 6, 3, SYNC[m[2]]); continue
        # pin output r mode: U23 bits 6:4, same 3-bit code as the inputs (O01, O02, P07)
        m = R['sig_out'].fullmatch(line)
        if m and m[2] in SYNC:
            setField(ROW_BASE(int(m[1])) + 23, 4, 3, SYNC[m[2]]); continue
        m = R['lut'].fullmatch(line)
        if m:
            w[ROW_BASE(int(m[2])) + 2 + int(m[1])] = int(m[3], 2); continue
        m = R['flopsel'].fullmatch(line)
        if m:
            setField(ROW_BASE(int(m[2])) + 18, int(m[1]), 1, 1 if m[3] == 'DISABLE' else 0); continue
        m = R['li'].fullmatch(line)
        if m and int(m[3]) >= len(LI):
            raise TypeError(f"Cannot use 'in' operator to search for '{m[4]}' in undefined")   # as JS
        if m and m[4] in LI[int(m[3])]:
            setField(ROW_BASE(int(m[2])) + 10 + int(m[1]), 4 * int(m[3]), 4, LI[int(m[3])][m[4]]); continue
        m = R['sib'].fullmatch(line)
        if m:
            l = LINE(m[2]); setField(ROW_BASE(int(m[1])) + (l >> 1), 5 * (l & 1), 5, int(m[3])); continue
        m = R['row_out'].fullmatch(line)
        if m:
            l = LINE(m[2])
            setField(ROW_BASE(int(m[1])) + (19 if l < 5 else 20), 3 * (l if l < 5 else l - 5), 3, int(m[3])); continue
        m = R['row_in'].fullmatch(line)
        if m:
            l = LINE(m[2])
            # parseInt('12S') = 12
            setField(ROW_BASE(int(m[1])) + 21 + (l >> 2), 4 * (l & 3), 4, 0 if m[3] == 'R' else int(m[3][:-1])); continue
        m = R['opad0_ble'].fullmatch(line)
        if m:
            setField(ROW_BASE(int(m[1])) + 23, 0, 4, int(m[2]) + 1); continue
        # pads from a row line: ROW_IN_A..D only (codes 9-12; 13-15 read 0, measured for both pads, clb-route-test)
        m = R['opad0_row'].fullmatch(line)
        if m:
            setField(ROW_BASE(int(m[1])) + 23, 0, 4, 9 + LINE(m[2])); continue
        m = R['opad1_ble'].fullmatch(line)
        if m:
            setField(ROW_BASE(int(m[1])) + 23, 8, 4, int(m[2]) + 1); continue
        m = R['opad1_row'].fullmatch(line)
        if m:
            setField(ROW_BASE(int(m[1])) + 23, 8, 4, 9 + LINE(m[2])); continue
        # IRQ k <- BLE index 8r+c; IRQ0/1 = W32 low/high byte, IRQ2/3 = W33 low/high byte
        m = R['irq'].fullmatch(line)
        if m:
            k = int(m[1]); setField(32 + (k >> 1), 8 * (k & 1), 8, 8 * int(m[3]) + int(m[2])); continue
        # DATA_OUT r (CLBSWOUT) mode: U23 bits 14:12 of row r = the input code without its SYNC bit (always synced):
        # SYNC = 000 (P17, I03b), POSEDGE = 010 (O03), NEGEDGE = 110 (O04). ASYNC is invalid in the vendor generator.
        m = R['data_out'].fullmatch(line)
        if m:
            setField(ROW_BASE(int(m[1])) + 23, 12, 3, SYNC[m[2]] & 6); continue
        if R['data_out_async'].fullmatch(line):
            raise ValueError(f'invalid: {line} (software outputs cannot be async)')
        unhandled.append(line)
    return {'words': w, 'unhandled': unhandled}
