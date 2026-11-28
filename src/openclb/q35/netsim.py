"""Golden reference: cycle simulator for the logical netlist (loadNetlist() output), with the same input-slot and
output timing model as sim.py, so it can be compared output-for-output.
(Two-stage input synchronizer; outputs show this cycle's value; see sim.py.)

Port of clb-re/frontend/netsim.js.
"""


class _NetSim:
    __slots__ = ('step',)


def createNetSim(nl):
    val = {'0': 0, '1': 1, 'x': 0}
    ffq = {}
    for f in nl['ffs']:
        ffq[f['q']] = 0
    stage1, sync, prev, edge1, edge2 = {}, {}, {}, {}, {}
    st = {'pinPrev': [0] * 16, 'swPrev': [0] * 16}
    swSticky = [0] * 16
    luts = [(l['inputs'], l['tt'], l['out']) for l in nl['luts']]

    def step(raw, hold=False):
        for i in nl['inputs']:
            port = i['port']
            s, p = sync.get(port) or 0, prev.get(port) or 0
            now = 1 if raw(i['src']) else 0
            e2 = edge2.get(port) or 0
            mode = i['mode']
            # edge modes: suppressed when the same detector fired two cycles earlier (as sim.js)
            val[i['net']] = (now if mode == 'async' else s if mode == 'sync' else (s & ~p & ~e2 & 1) if mode == 'posedge'
                             else (~s & p & ~e2 & 1))
        for q, v in ffq.items():
            val[q] = v
        get = val.get
        it, changed = 0, True
        while changed and it < 256:
            changed = False
            for ins, tt, out in luts:
                x = 0
                for k, n in enumerate(ins):
                    x |= (get(n) or 0) << k
                v = tt[x]
                if get(out) != v:
                    val[out] = v
                    changed = True
            it += 1
        pinNow, swNow, irq = [0] * 16, [0] * 16, [0, 0, 0, 0]
        for o in nl['outputs']:
            v = val.get(o['net']) or 0
            kind = o['target']['kind']
            if kind == 'pin':
                pinNow[o['target']['index']] = v
            if kind == 'swout':
                swNow[o['target']['index']] = v
            if kind == 'irq':
                irq[o['target']['index']] = v
        # same output model as sim.js: pin async/sync = now; posedge/negedge = a 1-system-clock pulse (never seen as a
        # level, pin = 0; counted in pinPulse in the cycle the level changes); software output = now, or in
        # posedge/negedge a sticky bit (cleared by software, never here)
        pinPrev, swPrev = st['pinPrev'], st['swPrev']
        pinOut, pinPulse, swOut = pinNow[:], [0] * 16, swNow[:]
        for o in nl['outputs']:
            n = o['target']['index']
            p, p1, s, s1 = pinNow[n], pinPrev[n], swNow[n], swPrev[n]
            kind, mode = o['target']['kind'], o['mode']
            if kind == 'pin':
                if mode == 'posedge':
                    pinOut[n] = 0
                    pinPulse[n] = p & ~p1 & 1
                elif mode == 'negedge':
                    pinOut[n] = 0
                    pinPulse[n] = ~p & p1 & 1
            elif kind == 'swout' and (mode == 'posedge' or mode == 'negedge'):
                swSticky[n] |= (s & ~s1 & 1) if mode == 'posedge' else (~s & s1 & 1)
                swOut[n] = swSticky[n]
        out = {'pin': pinOut, 'pinPulse': pinPulse, 'swout': swOut, 'irq': irq}
        for f in nl['ffs']:
            ffq[f['q']] = 0 if hold else (val.get(f['d']) or 0)
        for i in nl['inputs']:
            port = i['port']
            edge = i['mode'] == 'posedge' or i['mode'] == 'negedge'
            edge2[port] = 0 if hold else (edge1.get(port) or 0)
            edge1[port] = 0 if hold or not edge else (val.get(i['net']) or 0)
            prev[port] = 0 if hold else (sync.get(port) or 0)
            sync[port] = 0 if hold else (stage1.get(port) or 0)
            stage1[port] = 0 if hold else (1 if raw(i['src']) else 0)
        st['pinPrev'], st['swPrev'] = pinNow, swNow
        return out

    sim = _NetSim()
    sim.step = step
    return sim
