"""JavaScript (V8) Math.exp and Math.pow, bit for bit, in pure Python.

V8 implements both with fdlibm (src/base/ieee754.cc, from FreeBSD msun e_exp.c / e_pow.c; V8's pow differs from
FreeBSD in one statement, r = (z*t1) / ((t1-two) - (w+z*w)), reproduced here); Python's math.exp and
math.pow use the C runtime's libm, which differs in the last bit for roughly 1 argument in 10 (measured on Windows).
The annealing placer draws `R() < Math.exp((cur - c) / T)` with `T = 2 * Math.pow(0.002, it / iters)`, so a
one-ulp difference could flip an acceptance (rarely: only if R() equals the smaller of the two values exactly) and
change the whole placement. These ports make that impossible. They use only IEEE double + - * / and bit
manipulation, which Python performs exactly like C.

tests/equiv_q35.py checks them against Node bit for bit.
"""
import math
import struct

_pack_d, _unpack_d = struct.Struct('<d').pack, struct.Struct('<d').unpack
_pack_q, _unpack_q = struct.Struct('<Q').pack, struct.Struct('<Q').unpack


def _bits(x):
    return _unpack_q(_pack_d(x))[0]


def _hi(x):   # signed high word
    h = _bits(x) >> 32
    return h - (1 << 32) if h & 0x80000000 else h


def _lo(x):   # unsigned low word
    return _bits(x) & 0xFFFFFFFF


def _words(h, l):
    return _unpack_d(_pack_q(((h & 0xFFFFFFFF) << 32) | (l & 0xFFFFFFFF)))[0]


def _set_lo0(x):
    return _unpack_d(_pack_q(_bits(x) & 0xFFFFFFFF00000000))[0]


def _set_hi(x, h):
    return _words(h, _lo(x))


def _d(h, l):
    return _words(h, l)


# ---------------------------------------------------------------- exp (fdlibm e_exp.c)
_halF = (0.5, -0.5)
_huge = 1.0e+300
_o_threshold = _d(0x40862E42, 0xFEFA39EF)
_u_threshold = _d(0xc0874910, 0xD52D3051)
_ln2HI = (_d(0x3fe62e42, 0xfee00000), _d(0xbfe62e42, 0xfee00000))
_ln2LO = (_d(0x3dea39ef, 0x35793c76), _d(0xbdea39ef, 0x35793c76))
_invln2 = _d(0x3ff71547, 0x652b82fe)
_P1 = _d(0x3FC55555, 0x5555553E)
_P2 = _d(0xBF66C16C, 0x16BEBD93)
_P3 = _d(0x3F11566A, 0xAF25DE2C)
_P4 = _d(0xBEBBBD41, 0xC5D26BF1)
_P5 = _d(0x3E663769, 0x72BEA4D0)
_twom1000 = _d(0x01700000, 0)
_two1023 = _d(0x7fe00000, 0)


def exp(x):
    x = float(x)
    hx = _hi(x) & 0xFFFFFFFF
    xsb = (hx >> 31) & 1
    hx &= 0x7fffffff
    hi = lo = 0.0
    k = 0
    # filter out non-finite argument
    if hx >= 0x40862E42:   # if |x| >= 709.78...
        if hx >= 0x7ff00000:
            if ((hx & 0xfffff) | _lo(x)) != 0:
                return x + x   # NaN
            return x if xsb == 0 else 0.0   # exp(+-inf) = {inf, 0}
        if x > _o_threshold:
            return math.inf   # overflow
        if x < _u_threshold:
            return 0.0        # underflow (twom1000 * twom1000)
    # argument reduction
    if hx > 0x3fd62e42:       # if |x| > 0.5 ln2
        if hx < 0x3FF0A2B2:   # and |x| < 1.5 ln2
            hi = x - _ln2HI[xsb]
            lo = _ln2LO[xsb]
            k = 1 - xsb - xsb
        else:
            k = int(_invln2 * x + _halF[xsb])
            t = float(k)
            hi = x - t * _ln2HI[0]   # t*ln2HI is exact here
            lo = t * _ln2LO[0]
        x = hi - lo
    elif hx < 0x3e300000:     # when |x| < 2**-28
        if _huge + x > 1.0:
            return 1.0 + x    # trigger inexact
    else:
        k = 0
    # x is now in primary range
    t = x * x
    if k >= -1021:
        twopk = _words(0x3ff00000 + (k << 20), 0)
    else:
        twopk = _words(0x3ff00000 + ((k + 1000) << 20), 0)
    c = x - t * (_P1 + t * (_P2 + t * (_P3 + t * (_P4 + t * _P5))))
    if k == 0:
        return 1.0 - ((x * c) / (c - 2.0) - x)
    y = 1.0 - ((lo - (x * c) / (2.0 - c)) - hi)
    if k >= -1021:
        if k == 1024:
            return y * 2.0 * _two1023
        return y * twopk
    return y * twopk * _twom1000


# ---------------------------------------------------------------- pow (fdlibm e_pow.c)
_bp = (1.0, 1.5)
_dp_h = (0.0, _d(0x3FE2B803, 0x40000000))
_dp_l = (0.0, _d(0x3E4CFDEB, 0x43CFD006))
_two53 = _d(0x43400000, 0)
_tiny = 1.0e-300
_L1 = _d(0x3FE33333, 0x33333303)
_L2 = _d(0x3FDB6DB6, 0xDB6FABFF)
_L3 = _d(0x3FD55555, 0x518F264D)
_L4 = _d(0x3FD17460, 0xA91D4101)
_L5 = _d(0x3FCD864A, 0x93C9DB65)
_L6 = _d(0x3FCA7E28, 0x4A454EEF)
_lg2 = _d(0x3FE62E42, 0xFEFA39EF)
_lg2_h = _d(0x3FE62E43, 0x00000000)
_lg2_l = _d(0xBE205C61, 0x0CA86C39)
_ovt = 8.0085662595372944372e-17
_cp = _d(0x3FEEC709, 0xDC3A03FD)
_cp_h = _d(0x3FEEC709, 0xE0000000)
_cp_l = _d(0xBE3E2FE0, 0x145B01F5)
_ivln2 = _d(0x3FF71547, 0x652B82FE)
_ivln2_h = _d(0x3FF71547, 0x60000000)
_ivln2_l = _d(0x3E54AE0B, 0xF85DDF44)
_thrd = _d(0x3fd55555, 0x55555555)


def _i32(v):
    v &= 0xFFFFFFFF
    return v - (1 << 32) if v & 0x80000000 else v


def pow(x, y):
    """Math.pow(x, y) as V8 computes it"""
    x, y = float(x), float(y)
    # V8 wrapper (ieee754::pow): NaN exponent -> NaN; (+-1) ** (+-Infinity) -> NaN (ECMAScript, not IEEE 754-2008)
    if math.isnan(y):
        return math.nan
    if math.isinf(y) and (x == 1 or x == -1):
        return math.nan
    hx, lx = _hi(x), _lo(x)
    hy, ly = _hi(y), _lo(y)
    ix, iy = hx & 0x7fffffff, hy & 0x7fffffff
    # y == zero: x**0 = 1
    if (iy | ly) == 0:
        return 1.0
    # x == 1: 1**y = 1, even if y is NaN
    if hx == 0x3ff00000 and lx == 0:
        return 1.0
    # y != zero: result is NaN if either arg is NaN
    if ix > 0x7ff00000 or (ix == 0x7ff00000 and lx != 0) or iy > 0x7ff00000 or (iy == 0x7ff00000 and ly != 0):
        return x + y
    # determine if y is an odd int when x < 0: yisint = 0 not an integer, 1 odd, 2 even
    yisint = 0
    if hx < 0:
        if iy >= 0x43400000:
            yisint = 2
        elif iy >= 0x3ff00000:
            k = (iy >> 20) - 0x3ff
            if k > 20:
                j = ly >> (52 - k)
                if ((j << (52 - k)) & 0xFFFFFFFF) == ly:
                    yisint = 2 - (j & 1)
            elif ly == 0:
                j = iy >> (20 - k)
                if (j << (20 - k)) == iy:
                    yisint = 2 - (j & 1)
    # special value of y
    if ly == 0:
        if iy == 0x7ff00000:   # y is +-inf
            if ((ix - 0x3ff00000) | lx) == 0:
                return 1.0
            elif ix >= 0x3ff00000:
                return y if hy >= 0 else 0.0
            else:
                return -y if hy < 0 else 0.0
        if iy == 0x3ff00000:   # y is +-1
            return 1.0 / x if hy < 0 else x
        if hy == 0x40000000:   # y is 2
            return x * x
        if hy == 0x3fe00000:   # y is 0.5
            if hx >= 0:
                return math.sqrt(x)
    ax = abs(x)
    # special value of x
    if lx == 0:
        if ix == 0x7ff00000 or ix == 0 or ix == 0x3ff00000:
            z = ax
            if hy < 0:
                z = 1.0 / z if z != 0 else math.inf
            if hx < 0:
                if ((ix - 0x3ff00000) | yisint) == 0:
                    z = math.nan
                elif yisint == 1:
                    z = -z
            return z
    n = ((hx & 0xFFFFFFFF) >> 31) - 1
    # (x<0)**(non-int) is NaN
    if (n | yisint) == 0:
        return math.nan
    s = 1.0
    if (n | (yisint - 1)) == 0:
        s = -1.0
    # |y| is huge
    if iy > 0x41e00000:   # if |y| > 2**31
        if iy > 0x43f00000:   # if |y| > 2**64, must o/uflow
            if ix <= 0x3fefffff:
                return math.inf if hy < 0 else 0.0
            if ix >= 0x3ff00000:
                return math.inf if hy > 0 else 0.0
        # over/underflow if x is not close to one
        if ix < 0x3fefffff:
            return s * math.inf if hy < 0 else s * 0.0
        if ix > 0x3ff00000:
            return s * math.inf if hy > 0 else s * 0.0
        # now |1-x| is tiny <= 2**-20, suffice to compute log(x) by x-x^2/2+x^3/3-x^4/4
        t = ax - 1.0
        w = (t * t) * (0.5 - t * (_thrd - t * 0.25))
        u = _ivln2_h * t
        v = t * _ivln2_l - w * _ivln2
        t1 = _set_lo0(u + v)
        t2 = v - (t1 - u)
    else:
        # log2(|x|) as t1 + t2 depends on x only: cached (the placer calls pow(0.002, y) for every move)
        tt = _LOG2_CACHE.get(ax)
        if tt is None:
            tt = _log2_parts(ax, ix)
            if len(_LOG2_CACHE) < 4096:
                _LOG2_CACHE[ax] = tt
        t1, t2 = tt
    # split up y into y1+y2 and compute (y1+y2)*(t1+t2)
    y1 = _set_lo0(y)
    p_l = (y - y1) * t1 + y * t2
    p_h = y1 * t1
    z = p_l + p_h
    j, i = _hi(z), _lo(z)
    if j >= 0x40900000:   # z >= 1024
        if ((j - 0x40900000) | i) != 0:
            return s * math.inf
        if p_l + _ovt > z - p_h:
            return s * math.inf
    elif (j & 0x7fffffff) >= 0x4090cc00:   # z <= -1075
        if (_i32(j - 0xc090cc00) | i) != 0:
            return s * 0.0
        if p_l <= z - p_h:
            return s * 0.0
    # compute 2**(p_h+p_l)
    i = j & 0x7fffffff
    k = (i >> 20) - 0x3ff
    n = 0
    if i > 0x3fe00000:   # if |z| > 0.5, set n = [z+0.5]
        n = _i32(j + (0x00100000 >> (k + 1)))
        k = ((n & 0x7fffffff) >> 20) - 0x3ff   # new k for n
        t = _words(n & ~(0x000fffff >> k), 0)
        n = ((n & 0x000fffff) | 0x00100000) >> (20 - k)
        if j < 0:
            n = -n
        p_h -= t
    t = _set_lo0(p_l + p_h)
    u = t * _lg2_h
    v = (p_l - (t - p_h)) * _lg2 + t * _lg2_l
    z = u + v
    w = v - (z - u)
    t = z * z
    t1 = z - t * (_P1 + t * (_P2 + t * (_P3 + t * (_P4 + t * _P5))))
    r = (z * t1) / ((t1 - 2.0) - (w + z * w))   # sic: V8's ieee754::pow (FreeBSD: (z*t1)/(t1-two) - (w+z*w))
    z = 1.0 - (r - z)
    j = _hi(z)
    j += n << 20
    if (j >> 20) <= 0:
        z = math.ldexp(z, n)   # subnormal output
    else:
        z = _set_hi(z, j)
    return s * z


_LOG2_CACHE = {}


def _log2_parts(ax, ix):
    """the |y| <= 2**31 branch of e_pow.c: log2(ax) = t1 + t2 (t1 with its low word cleared)"""
    n = 0
    # take care subnormal number
    if ix < 0x00100000:
        ax *= _two53
        n -= 53
        ix = _hi(ax)
    n += (ix >> 20) - 0x3ff
    j = ix & 0x000fffff
    # determine interval
    ix = j | 0x3ff00000
    if j <= 0x3988E:
        k = 0
    elif j < 0xBB67A:
        k = 1
    else:
        k = 0
        n += 1
        ix -= 0x00100000
    ax = _set_hi(ax, ix)
    # compute ss = s_h+s_l = (x-1)/(x+1) or (x-1.5)/(x+1.5)
    u = ax - _bp[k]
    v = 1.0 / (ax + _bp[k])
    ss = u * v
    s_h = _set_lo0(ss)
    # t_h = ax+bp[k] High
    t_h = _words(((ix >> 1) | 0x20000000) + 0x00080000 + (k << 18), 0)
    t_l = ax - (t_h - _bp[k])
    s_l = v * ((u - s_h * t_h) - s_h * t_l)
    # compute log(ax)
    s2 = ss * ss
    r = s2 * s2 * (_L1 + s2 * (_L2 + s2 * (_L3 + s2 * (_L4 + s2 * (_L5 + s2 * _L6)))))
    r += s_l * (s_h + ss)
    s2 = s_h * s_h
    t_h = _set_lo0(3.0 + s2 + r)
    t_l = r - ((t_h - 3.0) - s2)
    # u+v = ss*(1+...)
    u = s_h * t_h
    v = s_l * t_h + t_l * ss
    # 2/(3log2)*(ss+...)
    p_h = _set_lo0(u + v)
    p_l = v - (p_h - u)
    z_h = _cp_h * p_h
    z_l = _cp_l * p_h + p_l * _cp + _dp_l[k]
    # log2(ax) = (ss+..)*2/(3*log2) = n + dp_h + z_h + z_l
    t = float(n)
    t1 = _set_lo0(((z_h + z_l) + _dp_h[k]) + t)
    t2 = z_l - (((t1 - t) - _dp_h[k]) - z_h)
    return t1, t2
