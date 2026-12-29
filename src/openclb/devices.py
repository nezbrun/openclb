"""Every device openclb supports: the parts with a CLB in Microchip's packs (PIC16F1xxxx_DFP 1.32.471, PIC18F-Q_DFP
1.31.492).

flash: program memory, in words on the PIC16 and in bytes on the PIC18 (the units of --autoload).
oe_port: the one port whose pins have TRISxyPPS, i.e. can have their direction set by the CLB (datasheets, "TRISxyPPS
PORT Availability"). None: the PIC16F131xx has no TRISxyPPS; its output enables are CLBPPSCONn, for its CLB outputs.
"""
import collections

Device = collections.namedtuple('Device', 'name family pins flash oe_port')


def _table():
    t = []
    # PIC16F131xx: datasheet DS40002519D covers all nine
    for mid, pins in (('1', 8), ('2', 14), ('4', 20)):
        for last, flash in (('3', 2048), ('4', 4096), ('5', 8192)):
            t.append(Device(f'PIC16F131{mid}{last}', 'pic16f131xx', pins, flash, None))
    # PIC16F132xx: DS40002686B (13214/15/24/25/44/45), DS40002682B (13226/46), DS40002664C (13256/76)
    for mid, pins, lasts, port in (('1', 8, '45', 'A'), ('2', 14, '456', 'A'), ('4', 20, '456', 'A'),
                                   ('5', 28, '456', 'C'), ('7', 40, '456', 'C')):
        for last in lasts:
            flash = {'4': 4096, '5': 8192, '6': 16384}[last]
            t.append(Device(f'PIC16F132{mid}{last}', 'pic16f132xx', pins, flash, port))
    # PIC18-Q35: TRISxyPPS on port C only (DS40002671B Table 22-3)
    for mid, pins in (('2', 28), ('4', 40), ('5', 48)):
        for last, flash in (('4', 0x4000), ('5', 0x8000), ('6', 0x10000)):
            t.append(Device(f'PIC18F{mid}{last}Q35', 'q35', pins, flash, 'C'))
    return {d.name: d for d in t}


DEVICES = _table()


def lookup(name):
    """The Device for a part number (any case, with or without PIC), or None (e.g. for a family name)"""
    d = (name or '').strip().upper()
    return DEVICES.get(d if d.startswith('PIC') else 'PIC' + d)
