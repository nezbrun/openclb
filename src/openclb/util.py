"""Helpers that keep the Python flow bit-identical to the original JavaScript tools (clb-re/ in the
18f56q35-001-clb project), so ports can be checked by comparing outputs exactly:

  Rng            the JavaScript xorshift32 generator: rng(seed)() -> float in [0, 1)
  OrderedSet     a set that iterates in insertion order, like a JavaScript Set (Python's set does not)
  js_round       JavaScript Math.round (halves round up, unlike Python's round)
"""
import math


class Rng:
    """xorshift32 as in the JS tools:
         let s = seed >>> 0 || 1; () => { s ^= s << 13; s >>>= 0; s ^= s >>> 17; s ^= s << 5; s >>>= 0; return s / 4294967296; }
    """
    __slots__ = ('s',)

    def __init__(self, seed):
        s = int(seed) & 0xFFFFFFFF
        self.s = s or 1

    def __call__(self):
        s = self.s
        s = (s ^ (s << 13)) & 0xFFFFFFFF
        s ^= s >> 17
        s = (s ^ (s << 5)) & 0xFFFFFFFF
        self.s = s
        return s / 4294967296.0

    def raw(self):
        """the next 32-bit state (for generators that use the integer, e.g. `s & 1`)"""
        self()
        return self.s


class OrderedSet:
    """Insertion-ordered set (JavaScript Set semantics for add/has/delete/iteration)."""
    __slots__ = ('_d',)

    def __init__(self, items=()):
        self._d = dict.fromkeys(items)

    def add(self, x):
        self._d[x] = None
        return self

    def discard(self, x):
        self._d.pop(x, None)

    def __contains__(self, x):
        return x in self._d

    def __iter__(self):
        return iter(self._d)

    def __len__(self):
        return len(self._d)

    def __repr__(self):
        return f'OrderedSet({list(self._d)!r})'


def js_round(x):
    return math.floor(x + 0.5)


class ClbError(ValueError):
    """An error the JavaScript tools report with `throw new Error(message)` (bad design, unroutable, ...)."""


def _is_array_index(k):
    # ECMAScript array index: canonical decimal string of an integer 0 .. 2^32 - 2
    return isinstance(k, str) and k.isascii() and k.isdigit() and (k == '0' or k[0] != '0') and int(k) < 4294967295


def js_keys(obj):
    """Object.keys order of a parsed-JSON object: integer-like keys ascending first, then the others in insertion
    order (Python's json keeps file order, JavaScript does not for keys like "12")."""
    keys = list(obj)
    idx = [k for k in keys if _is_array_index(k)]
    if not idx:
        return keys
    return sorted(idx, key=int) + [k for k in keys if not _is_array_index(k)]


def js_entries(obj):
    """Object.entries(obj) for a parsed-JSON object (see js_keys)."""
    return [(k, obj[k]) for k in js_keys(obj)]
