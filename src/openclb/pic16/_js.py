"""JavaScript semantics the PIC16 port needs to reproduce the JS tools (clb-re/frontend16) exactly:

  v8_sort(a, cmp)   Array.prototype.sort as V8 (Node 18) runs it: TimSort with binary insertion sort for short runs.
                    Only the comparator call ORDER matters when the comparator is random (`() => R() - 0.5`): each
                    call draws a number, so the result and the generator state depend on V8's exact call sequence.
  js_keys(obj)      Object.keys order: integer-like keys ascending first, then string keys in insertion order
  to_fixed(x, f)    Number.prototype.toFixed (ties away from zero on the exact binary value)
  num_str(x)        String(number) for the values the tools print
  js_str(v)         `${v}` for the values that appear in messages (null, numbers, strings)
"""
from decimal import Decimal, ROUND_HALF_UP


def _is_index(k):
    """canonical array-index string (what V8 orders numerically first in an object's own keys)"""
    if not isinstance(k, str) or not k or not k.isdigit() or not k.isascii():
        return False
    if len(k) > 1 and k[0] == '0':
        return False
    return int(k) < 4294967295


def js_keys(obj):
    ks = list(obj.keys())
    idx = sorted((k for k in ks if _is_index(k)), key=int)
    if not idx:
        return ks
    return idx + [k for k in ks if not _is_index(k)]


def js_entries(obj):
    return [(k, obj[k]) for k in js_keys(obj)]


# ---------------------------------------------------------------- V8 TimSort (third_party/v8/builtins/array-sort.tq)
def _compute_min_run_length(n):
    r = 0
    while n >= 64:
        r |= n & 1
        n >>= 1
    return n + r


def _compare(cmp, a, b):
    v = cmp(a, b)
    if v != v:   # NaN -> 0
        return 0
    return v


def _count_and_make_run(w, cmp, low_arg, high):
    low = low_arg + 1
    if low == high:
        return 1
    run_length = 2
    element_low = w[low]
    element_low_pre = w[low - 1]
    order = _compare(cmp, element_low, element_low_pre)
    is_descending = order < 0
    previous = element_low
    idx = low + 1
    while idx < high:
        current = w[idx]
        order = _compare(cmp, current, previous)
        if is_descending:
            if order >= 0:
                break
        else:
            if order < 0:
                break
        previous = current
        run_length += 1
        idx += 1
    if is_descending:
        w[low_arg:low_arg + run_length] = w[low_arg:low_arg + run_length][::-1]
    return run_length


def _binary_insertion_sort(w, cmp, low, start_arg, high):
    start = start_arg + 1 if low == start_arg else start_arg
    while start < high:
        left, right = low, start
        pivot = w[start]
        while left < right:
            mid = left + ((right - left) >> 1)
            order = _compare(cmp, pivot, w[mid])
            if order < 0:
                right = mid
            else:
                left = mid + 1
        p = start
        while p > left:
            w[p] = w[p - 1]
            p -= 1
        w[left] = pivot
        start += 1


def v8_sort(arr, cmp):
    """Sort `arr` in place like V8's Array.prototype.sort(cmp) and return it. Implemented for arrays shorter than 64
    (one run, binary insertion sort), which is every place the PIC16 tools sort with a random comparator; longer arrays
    are rejected rather than sorted with a different call sequence."""
    n = len(arr)
    if n < 2:
        return arr
    if n >= 64:
        raise NotImplementedError('v8_sort: arrays of 64 or more elements (merging) are not implemented')
    min_run = _compute_min_run_length(n)
    low, remaining = 0, n
    while remaining:
        cur = _count_and_make_run(arr, cmp, low, low + remaining)
        if cur < min_run:
            forced = min(min_run, remaining)
            _binary_insertion_sort(arr, cmp, low, low + cur, low + forced)
            cur = forced
        low += cur
        remaining -= cur
    return arr


# ---------------------------------------------------------------- number formatting
def to_fixed(x, f=0):
    x = float(x)
    if x != x:
        return 'NaN'
    if x < 0:
        s = to_fixed(-x, f)
        return '-' + s
    q = Decimal(1).scaleb(-f)
    d = Decimal(x).quantize(q, rounding=ROUND_HALF_UP)
    return f'{d:.{f}f}'


def num_str(x):
    if isinstance(x, bool):
        return 'true' if x else 'false'
    if isinstance(x, int):
        return str(x)
    if x != x:
        return 'NaN'
    if x in (float('inf'), float('-inf')):
        return 'Infinity' if x > 0 else '-Infinity'
    if x == 0:
        return '0'
    if x < 0:
        return '-' + num_str(-x)
    # shortest round-trip digits (repr), laid out by the ECMAScript Number::toString rules
    r = repr(x)
    m, _, e = r.partition('e')
    ip, _, fp = m.partition('.')
    digits = (ip + fp).lstrip('0')
    exp10 = len(ip.lstrip('0')) if ip.strip('0') else -(len(fp) - len(fp.lstrip('0')))
    exp10 += int(e) if e else 0
    digits = digits.rstrip('0') or '0'
    k, n = len(digits), exp10            # value = 0.digits * 10^n
    if k <= n <= 21:
        return digits + '0' * (n - k)
    if 0 < n <= 21:
        return digits[:n] + '.' + digits[n:]
    if -6 < n <= 0:
        return '0.' + '0' * (-n) + digits
    ee = n - 1
    sgn = '+' if ee >= 0 else '-'
    return (digits[0] + ('.' + digits[1:] if k > 1 else '')) + f'e{sgn}{abs(ee)}'


def js_str(v):
    if v is None:
        return 'null'
    if isinstance(v, (int, float)):
        return num_str(v)
    return str(v)
