"""PIC18-Q35 CLB architecture model, as decoded in clb-re/FORMAT.md and measured by tools/neighbors.js.

Port of clb-re/frontend/arch.js.
"""
import re

COLS, ROWS, SLOTS, LINES = 8, 16, 32, 'ABCDEFGH'

# LUT-input menus. Per input LI0..LI3: FASM source name -> { code, kind, ... }
#   kind 'sib'  : this row's SIB line (letter fixed per input)
#   kind 'ble'  : neighbour BLE at (c+dc mod 8, r+dr mod 16): columns and rows both wrap (rows measured on silicon,
#                 clb-route-test, 2026-11-25)
#   kind 'row'  : row line `line` of row r+dr mod 16 (R = 0, N = -1, S = +1; also wraps)
# Cells measured on silicon (clb-route-test): LI0 8, LI1 6 and 10, LI2 11, LI3 8 and 10. Codes 12-15 read 0 on every input.
N, S, E, W = (0, -1), (0, 1), (1, 0), (-1, 0)
NE, NW, SE, SW, SELF = (1, -1), (-1, -1), (1, 1), (-1, 1), (0, 0)


def ble(code, d):
    return {'code': code, 'kind': 'ble', 'dc': d[0], 'dr': d[1]}


def sib(code, line):
    return {'code': code, 'kind': 'sib', 'line': line}


def row(code, dr, line):
    return {'code': code, 'kind': 'row', 'dr': dr, 'line': line}


LI_MENU = [
    {'ROW_R_SIB_IN_A': sib(1, 'A'), 'SELF': ble(2, SELF), 'N': ble(3, N), 'NE': ble(4, NE), 'W': ble(5, W),
     'ROW_R_ROW_IN_A': row(6, 0, 'A'), 'ROW_R_ROW_IN_E': row(7, 0, 'E'), 'ROW_N_ROW_IN_H': row(8, -1, 'H'),
     'ROW_S_ROW_IN_E': row(9, 1, 'E'), 'ROW_N_ROW_IN_F': row(10, -1, 'F'), 'ROW_S_ROW_IN_C': row(11, 1, 'C')},
    {'ROW_R_SIB_IN_B': sib(1, 'B'), 'SELF': ble(2, SELF), 'E': ble(3, E), 'W': ble(4, W), 'NW': ble(5, NW),
     'ROW_R_ROW_IN_B': row(6, 0, 'B'), 'ROW_R_ROW_IN_F': row(7, 0, 'F'), 'ROW_N_ROW_IN_D': row(8, -1, 'D'),
     'ROW_S_ROW_IN_G': row(9, 1, 'G'), 'ROW_N_ROW_IN_B': row(10, -1, 'B'), 'ROW_S_ROW_IN_A': row(11, 1, 'A')},
    {'ROW_R_SIB_IN_C': sib(1, 'C'), 'SELF': ble(2, SELF), 'S': ble(3, S), 'E': ble(4, E), 'SE': ble(5, SE),
     'ROW_R_ROW_IN_C': row(6, 0, 'C'), 'ROW_R_ROW_IN_G': row(7, 0, 'G'), 'ROW_N_ROW_IN_H': row(8, -1, 'H'),
     'ROW_S_ROW_IN_E': row(9, 1, 'E'), 'ROW_N_ROW_IN_F': row(10, -1, 'F'), 'ROW_S_ROW_IN_C': row(11, 1, 'C')},
    {'ROW_R_SIB_IN_D': sib(1, 'D'), 'SELF': ble(2, SELF), 'N': ble(3, N), 'S': ble(4, S), 'SW': ble(5, SW),
     'ROW_R_ROW_IN_D': row(6, 0, 'D'), 'ROW_R_ROW_IN_H': row(7, 0, 'H'), 'ROW_N_ROW_IN_D': row(8, -1, 'D'),
     'ROW_S_ROW_IN_G': row(9, 1, 'G'), 'ROW_N_ROW_IN_B': row(10, -1, 'B'), 'ROW_S_ROW_IN_A': row(11, 1, 'A')},
]
# code -> entry, per input (for the bitstream simulator)
LI_BY_CODE = [{e['code']: dict(name=name, **e) for name, e in m.items()} for m in LI_MENU]

# Pad muxes. OPAD0 of row n (pin output n) and OPAD1 (software output n): BLE of row n (code c+1) or row line
# ROW_IN_A..D of row n (code 9+line). Codes 13-15 read 0 (measured on silicon for both pads, clb-route-test): E-H
# are not available to the pads.
OPAD0_ROW_LINES = 'ABCD'
OPAD1_ROW_LINES = 'ABCD'

# Input port name (as written by the CLB Synthesizer, without the _sync/_async/... suffix) -> source number.
# Datasheet Table 25-1 names plus the tool's spellings.
SOURCES = {}
for _i in range(8):
    SOURCES[f'CLBIN{_i}PPS'] = _i
    SOURCES[f'CLBINL{_i}'] = 8 + _i
    SOURCES[f'CLBINH{_i}'] = 16 + _i
SOURCES.update({
    'CLBINLWR': 24, 'CLBINHWR': 25, 'FOSC': 26, 'HFINTOSC': 27, 'MFINTOSC': 28, 'LFINTOSC': 29, 'EXTOSC': 30, 'ADCRC': 31,
    'TMR0_overflow': 32, 'TMR1_overflow': 33, 'TMR2_postscaled_out': 34, 'TMR3_overflow': 35, 'TMR4': 36,
    'TMR4_postscaled_out': 36,
    'TU16A': 37, 'TU16B': 38, 'CCP1': 39, 'PWM1_out_1': 40, 'PWM2_out_1': 41, 'IOC': 42,
    'CLC1_out': 43, 'CLC2_out': 44, 'CLC3_out': 45, 'CLC4_out': 46, 'CLC5_out': 47, 'CLC6_out': 48, 'CLC7_out': 49,
    'CLC8_out': 50,
    'TX1': 51, 'RX1': 52, 'TX2': 53, 'RX2': 54, 'SDO1': 55, 'SCK1': 56, 'SDI1': 57, 'SDA1': 58, 'SCL1': 59, 'DSM': 60,
    'CMP1_out': 62, 'CMP2_out': 63, 'C1_OUT': 62, 'C2_OUT': 63,
})
del _i
SYNC_CODES = {'async': 0, 'sync': 1, 'posedge': 3, 'negedge': 7}


# Output port name -> { kind: 'pin'|'swout'|'irq', index } or, for a peripheral alias, { kind: 'pin', index: None,
# alias, banks } that pnr.py resolves to a free pin output (CLBOUTLn = index n, CLBOUTHn = index 8+n).
# Aliases, like the vendor tool's "Device signal X was mapped to clb port CLBOUTxn" (clb1_output_mappings.h):
#   TRIS<port><n> : the pin's output enable. Any CLBOUTL/H can drive any pin's tristate: TRISxnPPS = index + 1
#                   (DS 22.9.3), with TRISxn = 1.
#   TMR2RST/TMR4RST : the timer's input/reset pin T2INPPS/T4INPPS, which can only select CLBOUTH (PPS input table),
#                   so CLBOUTH only: TxINPPS = 0x48 | n (PORT 01001 = CLBOUTH, DS 22.9.1); then select that input as
#                   the timer's external reset source.
#   TMR2CLK/TMR4CLK : the timer's clock pin T2CKIPPS/T4CKIPPS (T2CS/T4CS = 0), CLBOUTH only, like TMRnRST
#                   (Microchip's hub75 example uses both)
def outputTarget(port):
    m = re.fullmatch(r'CLBOUT([LH])([0-7])', port)
    if m:
        return {'kind': 'pin', 'index': (8 if m[1] == 'H' else 0) + int(m[2])}
    m = re.fullmatch(r'CLBSWOUT([LH])([0-7])', port)
    if m:
        return {'kind': 'swout', 'index': (8 if m[1] == 'H' else 0) + int(m[2])}
    m = re.fullmatch(r'CLB_IRQ([0-3])', port)
    if m:
        return {'kind': 'irq', 'index': int(m[1])}
    m = re.fullmatch(r'TRIS([A-F])([0-7])', port)
    if m:
        p, b = m[1], m[2]
        return {'kind': 'pin', 'index': None, 'alias': port, 'banks': 'LH',
                'firmware': lambda n: f'TRIS{p}{b}PPS = 0x{n + 1:02X}; TRIS{p}bits.TRIS{p}{b} = 1;'}
    m = re.fullmatch(r'TMR([24])RST', port)
    if m:
        t = m[1]
        return {'kind': 'pin', 'index': None, 'alias': port, 'banks': 'H',
                'firmware': lambda n: f'T{t}INPPS = 0x{0x48 | (n - 8):X}; /* then select the T{t}INPPS pin as '
                                      f"Timer{t}'s external reset source */"}
    m = re.fullmatch(r'TMR([24])CLK', port)
    if m:
        t = m[1]
        return {'kind': 'pin', 'index': None, 'alias': port, 'banks': 'H',
                'firmware': lambda n: f'T{t}CKIPPS = 0x{0x48 | (n - 8):X}; T{t}CLKCON = 0; /* T{t}CS = T{t}CKIPPS */'}
    return None


def outName(index):
    return f'CLBOUTL{index}' if index < 8 else f'CLBOUTH{index - 8}'
