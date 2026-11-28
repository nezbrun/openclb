"""Timing estimate for a placed PIC18F56Q35 CLB design (port of clb-re/frontend/timing.js: the path analysis of
openclb.pic16.timing on the Q35 pack).

Two models, per register-to-register path of N LUT levels (every BLE on the path counts, as in the vendor reports):
  vendor  : start + 17 ns * N, start = 4 ns from a flip-flop, 15 ns from a sync/edge input slot. Fitted to the CLB
            Synthesizer's Q35 timing reports (24 paths in 9 samples, clb-re/samples, residual 0.0 ns; the reports
            have one corner, "1V8"). Max clock capped at 72 MHz like the reports. Conservative.
  measured: 6.5 ns * N, typical silicon at room temperature (2026-11-26, Digital Discovery, clb-re/tools/speedq35.js).
            The worst LUT-level delay that reproduces the speed test: 5 levels -> 30.8 MHz (passes 16, ~20 % wrong at
            32 MHz), 8 levels -> 19.2 MHz (passes 16, fails 32). Flat from 2.0 to 3.3 V: the core runs from an
            internal LDO. Capped at 64 MHz (FOSC). Not a guaranteed (temperature, process) figure.
Async slots and pins are not timed. Row-line routing is not modelled separately (a hop to a pad measured ~5 ns).
"""
from ..pic16 import timing as T
from ..pic16._js import to_fixed

VENDOR = {'LUT': 17, 'start': {'DFF': 4, 'IN_SYNC': 15, 'IN_EDGE': 15, 'CLBSWIN': 15, 'CNT': 4},
          'end': {'DFF': 0, 'CNT': 0}, 'capMHz': 72}
MEASURED = {'LUT': 6.5, 'start': {'DFF': 0, 'IN_SYNC': 0, 'IN_EDGE': 0, 'CLBSWIN': 0, 'CNT': 0},
            'end': {'DFF': 0, 'CNT': 0}, 'capMHz': 64}


def _g(o, k):
    return o.get(k) if isinstance(o, dict) else getattr(o, k)


class _Q35Pack:
    """{...r.pk, swinNets: new Map(), countNets: new Map(), cnt: null}: the Q35 pack seen without the PIC16-only parts"""
    __slots__ = ('bles', 'bleByNet', 'slotNets', 'swinNets', 'countNets', 'cnt')

    def __init__(self, pk):
        self.bles, self.bleByNet, self.slotNets = _g(pk, 'bles'), _g(pk, 'bleByNet'), _g(pk, 'slotNets')
        self.swinNets, self.countNets, self.cnt = {}, {}, None


def analyze(r):
    """r: Q35 placeAndRoute / build result (r.pk, r.nl; a dict or an object). Returns
    {'vendor': {ns, mhz, path, levels}, 'measured': {...}}"""
    pk, nl = _Q35Pack(_g(r, 'pk')), _g(r, 'nl')

    def one(M):
        return T.analyze(pk, nl, {'1V8': M, '3V3': M, '5V0': M})['3V3']

    return {'vendor': one(VENDOR), 'measured': one(MEASURED)}


def _fmt(m):
    return to_fixed(m, 0) if m >= 10 else to_fixed(m, 1)


def report(t):
    if not len(t['vendor']['path']):
        return 'timing estimate: no register-to-register paths (combinational design)'
    return (f"timing estimate: max CLB clock {_fmt(t['vendor']['mhz'])} MHz (vendor-calibrated, conservative), "
            f"{_fmt(t['measured']['mhz'])} MHz (measured typical silicon, room temp.; not a guaranteed figure)\n"
            f"  worst path ({t['vendor']['levels']} LUT levels, {to_fixed(t['vendor']['ns'], 0)} ns vendor / "
            f"{to_fixed(t['measured']['ns'], 0)} ns measured): {' -> '.join(t['vendor']['path'])}")


# speed test, 3.3 to 2.0 V (same at every voltage): [fastest passing, first failing, edge?] in MHz
OBS = {5: [16, 32, 'edge'], 8: [16, 32]}


def measured_check(log=print):
    """timing.js --measured-check: the measured model against the speed-test results. Returns (ok_count, total)."""
    bad = 0
    for n in (5, 8):
        pred = min(MEASURED['capMHz'], 1000 / (n * MEASURED['LUT']))
        o = OBS[n]
        p, f, edge = o[0], o[1], (o[2] if len(o) > 2 else None)
        ok = pred >= p and (pred < f or bool(edge and abs(pred - f) / f < 0.1))
        if not ok:
            bad += 1
        log(f"{n} levels: predicted {to_fixed(pred, 1)} MHz, measured pass {p} / fail {f} MHz{' (edge)' if edge else ''}: "
            f"{'ok' if ok else 'MISMATCH'}")
    log(f'{bad} mismatches' if bad else 'the measured model reproduces the Q35 speed test')
    return 2 - bad, 2
