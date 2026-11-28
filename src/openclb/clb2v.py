"""CLB Synthesizer design file (.clb, version 2.0, and 1.0) -> Verilog in the synthesizer's port convention, so that a
vendor design (schematic and/or Verilog modules) can go through the offline flows. Shared by both chip families.

Port of clb-re/frontend/clb2v.js; the generated text is identical.

  from openclb.clb2v import clbToVerilog
  r = clbToVerilog(open('design.clb', encoding='utf-8').read())
  r['files']: {'main.v': text, '<module>.v': text, ...}; also r['top'], r['device'], r['clkdiv'], r['clkdivSet'],
  r['ports'] ([{'dir': 'in'|'out', 'name'}]), r['name']

Schematic models (documentModels type 0, GoJS GraphLinksModel in `data`): nodes by `category`, links
{ from, fromPort, to, toPort }. Semantics (checked against the vendor's generated Verilog and bitstreams):
  and/or/xor/nand/nor/xnor(+3/4): IN1..IN4 -> OUT;  not: IN1;  high/low: constants
  lut4: OUT = value bit {IND, INC, INB, INA};  mux2: SEL0 ? IN1 : IN0;  mux4: IN[{SEL1, SEL0}]
  dff: D;  dffe: D, EN;  dffer: D, EN, R (synchronous reset, wins over EN);  jkff: J, K;  all init 0, posedge CLK
  sheet: instance of module `name` (ports = inputs/outputs portId; globalinputs CLK -> .CLK(CLK))
  netlabel: nodes with the same portname are one net;  comment: ignored
  top level: inputport -> `<portname>_<inputmodifier>`; outputport -> `<portname>` or, for the PIC18-Q35 pin and
  software outputs (CLBOUTxn, CLBSWOUTxn) with an outputmodifier, `<portname>_<outputmodifier>`;
  moduleinputport / moduleoutputport -> ports of a sub-module.
Verilog models (type 1) are copied verbatim (`text`).

JavaScript value semantics are reproduced where they reach the output: String(x) of numbers/null/undefined, +x
(unary plus) and `>>> 0` for lut4 values, truthiness ([] and {} are true), strict equality.
"""
import copy
import json
import math
import re


class _Undef:
    __slots__ = ()

    def __repr__(self):
        return 'undefined'


UNDEF = _Undef()   # a missing property (JavaScript undefined), as distinct from JSON null (None)


class ClbFormatError(ValueError):
    pass


def _g(o, k):
    """o[k] as JavaScript reads it from parsed JSON (UNDEF if missing or if o is not an object)."""
    if isinstance(o, dict):
        return o.get(k, UNDEF)
    if isinstance(o, list) and isinstance(k, str) and k.isdigit():
        i = int(k)
        return o[i] if i < len(o) else UNDEF
    if isinstance(o, list) and k == 'length':
        return len(o)
    if isinstance(o, str) and k == 'length':
        return len(o)
    if o is None or o is UNDEF:
        raise TypeError(f"Cannot read properties of {'null' if o is None else 'undefined'} (reading '{k}')")
    return UNDEF


def _truthy(v):
    if v is UNDEF or v is None or v is False:
        return False
    if isinstance(v, bool):
        return True
    if isinstance(v, (int, float)):
        return v != 0 and not (isinstance(v, float) and math.isnan(v))
    if isinstance(v, str):
        return v != ''
    return True   # arrays and objects, even empty


def _or(a, b):
    return a if _truthy(a) else b


def _num_str(x):
    if isinstance(x, bool):
        return 'true' if x else 'false'
    if isinstance(x, int):
        return str(x)
    if math.isnan(x):
        return 'NaN'
    if math.isinf(x):
        return 'Infinity' if x > 0 else '-Infinity'
    if x == 0:
        return '0'
    if x.is_integer() and abs(x) < 1e21:
        return str(int(x))
    r = repr(x)
    if 'e' in r:
        m, e = r.split('e')
        e = int(e)
        if -7 < e < 21:
            return format(x, 'f').rstrip('0').rstrip('.') if e < 0 else str(int(x))
        if m.endswith('.0'):
            m = m[:-2]
        return f"{m}e{'+' if e > 0 else '-'}{abs(e)}"
    return r


def _str(v):
    """String(v)"""
    if v is UNDEF:
        return 'undefined'
    if v is None:
        return 'null'
    if isinstance(v, str):
        return v
    if isinstance(v, (bool, int, float)):
        return _num_str(v)
    if isinstance(v, list):
        return ','.join('' if x is None or x is UNDEF else _str(x) for x in v)
    return '[object Object]'


_JS_WS = ' \t\n\v\f\r             ' \
         '    　﻿'
_DEC = re.compile(r'[+-]?(?:(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?|Infinity)', re.ASCII)


def _to_number(v):
    """+v"""
    if v is UNDEF:
        return math.nan
    if v is None or v is False:
        return 0
    if v is True:
        return 1
    if isinstance(v, (int, float)):
        return v
    if isinstance(v, (list, dict)):
        if isinstance(v, dict):
            return math.nan
        v = _str(v)
    s = v.strip(_JS_WS)
    if s == '':
        return 0
    m = re.fullmatch(r'0([xXoObB])([0-9a-fA-F]+)', s)
    if m:
        base = {'x': 16, 'o': 8, 'b': 2}[m[1].lower()]
        try:
            return int(m[2], base)
        except ValueError:
            return math.nan
    if _DEC.fullmatch(s):
        f = float(s.replace('Infinity', 'inf'))
        return int(f) if f.is_integer() and abs(f) < 2 ** 53 else f
    return math.nan


def _to_uint32(x):
    if isinstance(x, float) and (math.isnan(x) or math.isinf(x)):
        return 0
    return int(x) & 0xFFFFFFFF   # int() truncates toward zero, as ToUint32


def _to_int32(x):
    u = _to_uint32(x)
    return u - (1 << 32) if u & 0x80000000 else u


def _strict_eq(a, b):
    if a is UNDEF or b is UNDEF:
        return a is b
    if isinstance(a, bool) or isinstance(b, bool):
        return type(a) is type(b) and a == b
    na, nb = isinstance(a, (int, float)), isinstance(b, (int, float))
    if na or nb:
        return na and nb and a == b
    if a is None or b is None:
        return a is b
    if type(a) is not type(b):
        return False
    if isinstance(a, str):
        return a == b
    return a is b   # objects: identity


def _key(v):
    """a dict key with JavaScript Map (SameValueZero) identity for JSON values"""
    if isinstance(v, bool):
        return ('b', v)
    if isinstance(v, (int, float)):
        return ('n', v)   # 1 and 1.0 are the same number
    if isinstance(v, (list, dict)):
        return ('o', id(v))
    return v


def _concat(v):
    """[].concat(v)"""
    return list(v) if isinstance(v, list) else [v]


GATES = {
    'and': ('&', 2), 'and3': ('&', 3), 'and4': ('&', 4), 'or': ('|', 2), 'or3': ('|', 3), 'or4': ('|', 4),
    'xor': ('^', 2), 'nand': ('&', 2, True), 'nor': ('|', 2, True), 'xnor': ('^', 2, True),
}


def id_(s):
    # String(s).replace(/[^A-Za-z0-9_]/g, '_').replace(/^([0-9])/, '_$1')  (per UTF-16 code unit)
    out = []
    for ch in _str(s):
        if ('A' <= ch <= 'Z') or ('a' <= ch <= 'z') or ('0' <= ch <= '9') or ch == '_':
            out.append(ch)
        else:
            out.append('__' if ord(ch) > 0xFFFF else '_')
    t = ''.join(out)
    if t and '0' <= t[0] <= '9':
        t = '_' + t
    return t


def _ends_with(s, suffix):
    return isinstance(s, str) and s.endswith(suffix)


def _keyname(k):
    # String(n.key).replace('-', 'm')
    return _str(k).replace('-', 'm', 1)


def schematicModule(m, isTop, device, modules):
    data = _g(m, 'data')
    g = json.loads(data) if isinstance(data, str) else data
    nodes = {}
    for n in _concat_arr(_or(_g(g, 'nodeDataArray'), [])):
        nodes[_key(_g(n, 'key'))] = n
    # union-find over pins "<key>.<port>"; netlabels join by label
    parent = {}

    def find(x):
        if x not in parent:
            parent[x] = x
        r = x
        while parent[r] != r:
            r = parent[r]
        parent[x] = r
        return r

    def unite(a, b):
        ra = find(a)
        rb = find(b)
        parent[ra] = rb

    def pin(k, p):
        n = nodes.get(_key(k))
        return f"label:{_str(_g(n, 'portname'))}" if n is not None and _truthy(n) and _strict_eq(_g(n, 'category'), 'netlabel') \
            else f'{_str(k)}.{_str(p)}'
    for l in _concat_arr(_or(_g(g, 'linkDataArray'), [])):
        if _key(_g(l, 'from')) not in nodes or _key(_g(l, 'to')) not in nodes:
            continue
        unite(pin(_g(l, 'from'), _g(l, 'fromPort')), pin(_g(l, 'to'), _g(l, 'toPort')))
    # drivers: output pins
    outPins = []
    for n in nodes.values():
        c = _g(n, 'category')
        if c in ('comment', 'netlabel', 'outputport', 'moduleoutputport') and isinstance(c, str):
            continue
        if _strict_eq(c, 'sheet'):
            for o in _concat_arr(_or(_g(n, 'outputs'), [])):
                outPins.append((n, _g(o, 'portId')))
        else:
            outPins.append((n, 'OUT'))
    ports, decls, body, portInfo = [], [], [], []
    netName = {}  # root -> signal name
    mname = _str(_g(m, 'name'))
    for n, p in outPins:
        root = find(f"{_str(_g(n, 'key'))}.{_str(p)}")
        if root in netName:
            raise ClbFormatError(f"{mname}: net driven twice ({_str(_g(n, 'category'))} {_str(_g(n, 'key'))}.{_str(p)})")
        cat = _g(n, 'category')
        if _strict_eq(cat, 'inputport'):
            if not isTop:
                raise ClbFormatError(f"{mname}: device input port {_str(_g(n, 'portname'))} inside a sub-module")
            settings = _g(n, 'settings')
            mod = _g(settings, 'inputmodifier') if _truthy(settings) else settings
            pn = f"{_str(_g(n, 'portname'))}_{_str(_or(mod, 'sync'))}"
            if any(pp[1] == pn for pp in ports):   # the same device input placed twice: one port, a copy for this node
                name = f"n{_keyname(_g(n, 'key'))}_OUT"
                decls.append(f'  wire {name};')
                body.append(f'  assign {name} = {pn};')
            else:
                name = pn
                ports.append(('input', name))
                portInfo.append({'dir': 'in', 'name': name})
        elif _strict_eq(cat, 'moduleinputport'):
            name = id_(_g(n, 'portname'))
            ports.append(('input', name))
        else:
            name = f"n{_keyname(_g(n, 'key'))}_{id_(p)}"
        netName[root] = name
    used = set()

    def sig(k, p):
        r = find(pin(k, p))
        if r not in netName:
            return "1'b0"
        used.add(netName[r])
        return netName[r]
    inst = 0
    for n in nodes.values():
        c, k = _g(n, 'category'), _g(n, 'key')

        def o(k=k):
            v = netName.get(find(f'{_str(k)}.OUT'), UNDEF)
            return _str(v)

        def reg(expr):
            decls.append(f"  reg {o()} = 1'b0;")
            body.append(f'  always @(posedge CLK) {expr}')
        cs = c if isinstance(c, str) else None
        if cs in ('comment', 'netlabel', 'inputport', 'moduleinputport'):
            continue
        if cs == 'outputport':
            settings = _g(n, 'settings')
            mod = _g(settings, 'outputmodifier') if _truthy(settings) else settings
            portname = _g(n, 'portname')
            name = (f'{_str(portname)}_{_str(mod)}'
                    if _strict_eq(device, 'PIC18F56Q35') and _truthy(mod) and re.fullmatch(r'CLB(SW)?OUT[LH][0-7]', _str(portname))
                    else portname)
            if not isTop:
                raise ClbFormatError(f'{mname}: device output port {_str(portname)} inside a sub-module')
            ports.append(('output', _str(name)))
            portInfo.append({'dir': 'out', 'name': name})
            body.append(f"  assign {_str(name)} = {sig(k, 'IN')};")
        elif cs == 'moduleoutputport':
            name = id_(_g(n, 'portname'))
            ports.append(('output', name))
            body.append(f"  assign {name} = {sig(k, 'IN')};")
        elif cs in GATES:
            gd = GATES[cs]
            op, nIn, inv = gd[0], gd[1], (gd[2] if len(gd) > 2 else False)
            e = f' {op} '.join(sig(k, f'IN{i + 1}') for i in range(nIn))
            decls.append(f'  wire {o()};')
            body.append(f"  assign {o()} = {f'~({e})' if inv else e};")
        elif cs == 'not':
            decls.append(f'  wire {o()};')
            body.append(f"  assign {o()} = ~{sig(k, 'IN1')};")
        elif cs in ('high', 'low'):
            decls.append(f'  wire {o()};')
            body.append(f"  assign {o()} = 1'b{1 if cs == 'high' else 0};")
        elif cs == 'lut4':
            v = _to_uint32(_to_number(_g(n, 'value'))) & 0xFFFF
            decls.append(f'  wire {o()};')
            decls.append(f"  wire [15:0] {o()}_tt = 16'h{v:04x};")
            body.append(f"  assign {o()} = {o()}_tt[{{{', '.join(sig(k, p) for p in ('IND', 'INC', 'INB', 'INA'))}}}];")
        elif cs == 'mux2':
            decls.append(f'  wire {o()};')
            body.append(f"  assign {o()} = {sig(k, 'SEL0')} ? {sig(k, 'IN1')} : {sig(k, 'IN0')};")
        elif cs == 'mux4':
            decls.append(f'  wire {o()};')
            body.append(f"  assign {o()} = {{{sig(k, 'SEL1')}, {sig(k, 'SEL0')}}} == 2'd3 ? {sig(k, 'IN3')} : "
                        f"{{{sig(k, 'SEL1')}, {sig(k, 'SEL0')}}} == 2'd2 ? {sig(k, 'IN2')} : "
                        f"{{{sig(k, 'SEL1')}, {sig(k, 'SEL0')}}} == 2'd1 ? {sig(k, 'IN1')} : {sig(k, 'IN0')};")
        elif cs == 'dff':
            reg(f"{o()} <= {sig(k, 'D')};")
        elif cs == 'dffe':
            reg(f"if ({sig(k, 'EN')}) {o()} <= {sig(k, 'D')};")
        elif cs == 'dffer':
            reg(f"if ({sig(k, 'R')}) {o()} <= 1'b0; else if ({sig(k, 'EN')}) {o()} <= {sig(k, 'D')};")
        elif cs == 'jkff':
            reg(f"case ({{{sig(k, 'J')}, {sig(k, 'K')}}}) 2'b01: {o()} <= 1'b0; 2'b10: {o()} <= 1'b1; "
                f"2'b11: {o()} <= ~{o()}; default: ; endcase")
        elif cs == 'sheet':
            nname = _g(n, 'name')
            sub = modules.get(_key(nname))
            if sub is None:
                raise ClbFormatError(f'{mname}: sheet of unknown module {_str(nname)}')
            conns = []
            for i in _concat_arr(_or(_g(n, 'inputs'), [])):
                pid = _g(i, 'portId')
                conns.append(f'.{_str(pid)}({sig(k, pid)})')
            for op in _concat_arr(_or(_g(n, 'outputs'), [])):
                pid = _g(op, 'portId')
                s = _str(netName.get(find(f'{_str(k)}.{_str(pid)}'), UNDEF))
                decls.append(f'  wire {s};')
                conns.append(f'.{_str(pid)}({s})')
            wantsClk = _strict_eq(_g(sub, 'type'), 0) or any(_strict_eq(_g(x, 'portId'), 'CLK')
                                                              for x in _concat_arr(_or(_g(n, 'globalinputs'), [])))
            if wantsClk:
                conns.append('.CLK(CLK)')
            body.append(f"  {_str(nname)} u{inst}_{id_(nname)} ({', '.join(conns)});")
            inst += 1
        else:
            raise ClbFormatError(f'{mname}: unsupported schematic block "{_str(c)}"')
    hasClk = any(p[1] == 'CLK' for p in ports)
    all_ = [p[1] for p in ports] + ([] if hasClk else ['CLK'])
    text = (f"module {mname} ({', '.join(all_)});\n"
            + '\n'.join(f'  {d} {nm};' for d, nm in ports) + ('\n' if hasClk else '\n  input CLK;\n')
            + '\n'.join(decls) + '\n' + '\n'.join(body) + '\nendmodule\n')
    return {'text': text, 'portInfo': portInfo}


def _concat_arr(v):
    """iterate a JS array value for for..of (an iterable string iterates its characters; an object throws)"""
    if isinstance(v, list):
        return v
    if isinstance(v, str):
        return list(v)
    raise TypeError(f'{_str(v)} is not iterable')


# Version 1.0 files: `schematics` [{id, data}] and `hdls` [{id, text}], named through `mnmap` [{name, id, type}];
# port modes as node fields (inputmodifier "synchronized" / "synchronizedposedgedetector" / ...); `clockDivider` = log2.
V1_MODE = {'synchronized': 'sync', 'synchronizedposedgedetector': 'posedge', 'synchronizednegedgedetector': 'negedge',
           'asynchronous': 'async', 'async': 'async', 'direct': 'async'}


def fromV1(j):
    def nameOf(id_v):
        e = next((x for x in _concat_arr(_or(_g(j, 'mnmap'), [])) if _strict_eq(_g(x, 'id'), id_v)), UNDEF)
        if e is UNDEF:
            raise ClbFormatError(f'v1.0 .clb: no name for model {_str(id_v)}')
        return _g(e, 'name')

    def fix(data):
        g = copy.deepcopy(json.loads(data) if isinstance(data, str) else data)
        for n in _concat_arr(_or(_g(g, 'nodeDataArray'), [])):
            cat = _g(n, 'category')
            if _truthy(cat) and _ends_with(cat, '_flip'):
                n['category'] = cat[:-5]   # drawn mirrored
            if not _truthy(_g(n, 'settings')):
                n['settings'] = {}
            for k in ('inputmodifier', 'outputmodifier'):
                if _g(n, k) is not UNDEF and _g(n['settings'], k) is UNDEF:
                    v = V1_MODE.get(_str(n[k])) or n[k]
                    if not any(_strict_eq(v, x) for x in ('sync', 'async', 'posedge', 'negedge')):
                        raise ClbFormatError(f'v1.0 .clb: unknown {k} "{_str(n[k])}"')
                    n['settings'][k] = v
        return g
    r = dict(j)
    r['documentModels'] = ([{'type': 0, 'name': nameOf(_g(s, 'id')), 'data': fix(_g(s, 'data'))}
                            for s in _concat(_or(_g(j, 'schematics'), []))]
                           + [{'type': 1, 'name': nameOf(_g(h, 'id')), 'text': _g(h, 'text')}
                              for h in _concat(_or(_g(j, 'hdls'), []))])
    cd = _g(j, 'clockDivider')
    if cd is not UNDEF:
        r['settings'] = [{'name': 'clkdiv', 'value': f'DIV{_to_int32(1 << (_to_uint32(_to_number(cd)) & 31))}'}]
    else:
        r['settings'] = _g(j, 'settings')
    return r


def clbToVerilog(clbText):
    j = json.loads(clbText) if isinstance(clbText, str) else clbText
    if not isinstance(_g(j, 'documentModels'), list) and _truthy(_g(j, 'schematics')):
        j = fromV1(j)
    if not isinstance(_g(j, 'documentModels'), list):
        raise ClbFormatError(f".clb version {_str(_or(_g(j, 'version'), '?'))}: no documentModels and no schematics")
    device, top = _g(j, 'device'), _or(_g(j, 'entryFile'), 'main')
    modules = {}
    for m in j['documentModels']:
        modules[_key(_g(m, 'name'))] = m
    files = {}
    ports = []
    for m in j['documentModels']:
        t = _g(m, 'type')
        isTop = _strict_eq(_g(m, 'name'), top)
        if _strict_eq(t, 1):
            files[f"{_str(_g(m, 'name'))}.v"] = _g(m, 'text')
        elif _strict_eq(t, 0):
            r = schematicModule(m, isTop, device, modules)
            files[f"{_str(_g(m, 'name'))}.v"] = r['text']
            if isTop:
                ports = r['portInfo']
        else:
            raise ClbFormatError(f"model {_str(_g(m, 'name'))}: unknown type {_str(t)}")
    s = next((x for x in _concat(_or(_g(j, 'settings'), [])) if _truthy(x) and _strict_eq(_g(x, 'name'), 'clkdiv')), UNDEF)
    clkdiv = _to_number(re.sub(r'^DIV', '', _str(_g(s, 'value')), count=1)) if s is not UNDEF else 1
    dev = _or(device, '')
    topf = f'{_str(top)}.v'
    if _str(dev).startswith('PIC16') and _truthy(files.get(topf, UNDEF)):
        files[topf] = f'(* syscfg.clkdiv.DIV{_num_str(clkdiv) if not isinstance(clkdiv, str) else clkdiv} *)\n' + files[topf]

    def out(v):
        return None if v is UNDEF else v
    return {'files': {k: out(v) for k, v in files.items()}, 'top': top, 'device': out(device), 'clkdiv': clkdiv,
            'clkdivSet': s is not UNDEF, 'ports': ports, 'name': out(_g(j, 'name'))}
