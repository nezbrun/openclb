"""PIC16F131xx CLB architecture constants (port of clb-re/frontend16/arch16.js; decode in clb-re/FORMAT-16f13145.md,
datasheet notes in ref-docs/clb-16f13145-datasheet-notes.md). Shared by the simulators and placement."""

NBLE, NSLOT, NOUT, NIRQ, LETTERS = 32, 16, 8, 4, 'ABCD'

# Input source codes (datasheet Table 29-1), keyed by the CLB Synthesizer's port names (without _sync/... suffix).
# CLBSWIN bits are not sources: they feed the LUT-input muxes directly (code 12..19).
SOURCES = {
    'CLBIN0PPS': 0, 'CLBIN1PPS': 1, 'CLBIN2PPS': 2, 'CLBIN3PPS': 3, 'FOSC': 4, 'HFINTOSC': 5, 'LFINTOSC': 6, 'MFINTOSC': 7,
    'MFINTOSC_32kHz': 8, 'EXTOSC': 9, 'ADCRC': 10, 'TMR0_overflow': 11, 'TMR1_overflow': 12, 'TMR2_postscaled_out': 13,
    'CCP1': 14, 'CCP2': 15, 'PWM1': 16, 'PWM2': 17, 'IOCIF': 18, 'CLC1': 19, 'CLC2': 20, 'CLC3': 21, 'CLC4': 22, 'TX1': 23,
    'MSSP1_SDO': 24, 'SDO1': 24, 'MSSP1_SCK': 25, 'SCK1': 25, 'CLBSWIN_BUSY': 26, 'C1_OUT': 27, 'C2_OUT': 28,
    # the CLB Synthesizer editor's names (PIC16F13276 editor list, probe round 4, which follows the code order; also used
    # by Microchip's PIC16F13145 examples)
    'MFINTOSC600kHz': 7, 'MFINTOSC32kHz': 8, 'TMR0_overflow_OUT': 11, 'TMR1_overflow_OUT': 12, 'TMR2_postscaled_OUT': 13,
    'CCP1_OUT': 14, 'CCP2_OUT': 15, 'PWM1_OUT1': 16, 'PWM2_OUT1': 17, 'CLC1_OUT': 19, 'CLC2_OUT': 20, 'CLC3_OUT': 21,
    'CLC4_OUT': 22, 'EUSART1_TX1': 23, 'CLBSWIN_SFR_WR_HOLD': 26, 'CMP1': 27, 'CMP2': 28,
    'ZERO': 31,   # constant 0: a reserved code (datasheet 29-31), the one Microchip's ws2812-matrix bitstream uses
}
# PIC16F132xx (PIC16F13256/76): 6-bit source codes, datasheet DS40002664C Table 29-1. Codes 0..28 as above (16/17 are
# PWM1S1P1/PWM2S1P1); the synthesizer accepted MSSP2_SCK (30), MSSP2_SDO (29), SOSC (33), CLKR (38) in probe round 3,
# and rejected EUSART2_TX and TMR3_overflow. Other names here follow the datasheet and are not confirmed.
# Code 31 (HLVD) is also the value of an unused slot, so a design cannot use HLVD through our tools.
SOURCES_132 = dict(SOURCES)
SOURCES_132.update({
    'PWM1S1P1': 16, 'PWM2S1P1': 17, 'MSSP2_SDO': 29, 'SDO2': 29, 'MSSP2_SCK': 30, 'SCK2': 30,
    'TX2': 32, 'SOSC': 33, 'TMR3_overflow': 34, 'TMR4_postscaled_out': 35, 'PWM1S1P2': 36, 'PWM2S1P2': 37, 'CLKR': 38,
    'VSS': 39,
    # editor names (round 4)
    'EUSART2_TX2': 32, 'TMR3_overflow_OUT': 34, 'TMR4_postscaled_OUT': 35, 'PWM1_OUT2': 36, 'PWM2_OUT2': 37, 'ZERO': 39,
})


def sources_for(device):
    return SOURCES_132 if device == 'pic16f132xx' else SOURCES


SOURCE_NAME = {}
for _k, _v in SOURCES_132.items():
    if _v not in SOURCE_NAME:
        SOURCE_NAME[_v] = _k

# Input-slot synchronizer modes (3-bit code, same values as the Q35)
MODES = {'async': 0, 'sync': 1, 'posedge': 3, 'negedge': 7}
MODE_NAME = {0: 'async', 1: 'sync', 3: 'posedge', 7: 'negedge'}


def swin_key(n):
    """Stimulus key used by both simulators: a source code (int) for input-slot sources, 'SWIN<n>' for CLBSWIN bit n."""
    return f'SWIN{n}'


def li_target(x, code):
    """LUT-input select code (5 bits) for input letter x (0..3 = A..D)"""
    if code < 8:
        return {'kind': 'ble', 'index': 8 * x + code}
    if code < 12:
        return {'kind': 'slot', 'index': 4 * x + code - 8}
    if code < 20:
        return {'kind': 'swin', 'index': 8 * x + code - 12}
    if code == 20 or code == 21:
        return {'kind': 'count', 'sel': f'{LETTERS[x]}{code - 19}'}
    if code == 31:
        return {'kind': 'none'}
    return {'kind': 'unknown', 'code': code}
