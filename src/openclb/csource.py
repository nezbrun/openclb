"""bitstream.c: the bitstream as a C file instead of an assembler file (openclb build --format c).

PIC18-Q35 (2026-11-27, later): a const array, see _q35_array():
    const uint16_t start_<sym>[N] __section("<sym>") = { 0x....,  ... };      (explicit load)
    const uint16_t start_<sym>[N + 8] __at(ADDR) = { ..., 0, 0, ... };       (--autoload)
XC8 stores PIC18 const data as raw program-memory bytes, so no function is needed there. __section() is what keeps the
array on an even address (the NVM scanner reads words); a plain large const array went to an odd address.

PIC16 (2026-11-27): the words are the body of a function that is never called,
    void start_<sym>(void) [__at(ADDR)] { CLB_DW(0x....); ... asm("_end_<sym>:"); }
    asm("FNROOT _start_<sym>");
with CLB_DW(w) = asm("DW w"), and a comment above it (FUNC_NOTE) saying it is not executable code. Checked with XC8 v4.00
on the PIC16F13145 and PIC16F13276 (and, before the array form, the PIC18F56Q35): the words in the hex equal
bitstream.json, _end_<sym> follows the last word, and __at() is honoured.

Why the function form on the PIC16:
  - A const array does not work on the PIC16: XC8 stores it as RETLW instructions (one byte per 14-bit word).
  - XC8 drops a function that is never called, even when its address is taken (it becomes "equ 0", so the loader
    would silently get address 0; only warning 520 says so). __attribute__((used)) does not prevent that. An asm
    reference does: FNROOT makes the function a call-graph root.
  - __attribute__((naked)) is accepted but ignored: XC8 still appends a RETURN after the last word, so it is not
    used. The RETURN sits after _end_<sym> and is not part of the bitstream.
  - Calling the function from C (even behind a condition that is never true) made XC8 hang on the PIC16: never do.
  - No psect: --autoload uses __at(ADDR); otherwise the linker places the function anywhere. Neither loader needs
    alignment (the Q35 one writes the full address into SCANLADR, the PIC16 one into NVMADR); only the automatic
    load at start-up needs CLBSA * 256, which __at gives.
  - --autoload also puts zero words after _end_<sym>, inside the function, so that the start-up loader stops there
    (autoload.py); XC8's RETURN then follows them.

Because start_<sym> is a function here, firmware must declare it as one (XC8 rejects "extern uint16_t start_<sym>;"
across files: error 1098, conflicting declarations). decl_block() writes the declarations into
clb_output_mappings.h, so firmware that includes that header needs no declarations of its own.
"""
import re

from .autoload import c_lines as autoload_c_end

LOAD = {
    'q35': 'CLB_Load((uint32_t)&start_{sym}, ...)',
    'pic16': 'CLB16_Start(CLB16_ADDR(start_{sym}), ...)',
}


def _parse(s_text):
    """bitstream.S text -> (title, words, fixed address or None)"""
    lines = s_text.rstrip('\n').split('\n')
    title = lines[0] if lines and lines[0].startswith('/*') else ''
    end = re.search(r'^_end_\w+:', s_text, re.M)   # words after it (the --autoload terminator) are not the bitstream
    words = re.findall(r'^\s*DW\s+(0x[0-9A-Fa-f]+)\s*$', s_text[:end.start()] if end else s_text, re.M)
    m = re.search(r'^\s*ORG\s+(0x[0-9A-Fa-f]+)\s*$', s_text, re.M)
    return title, words, (int(m.group(1), 16) if m else None)


def from_asm(s_text, family, sym, per_line=8):
    """bitstream.S text -> bitstream.c text (family: 'q35' or 'pic16')"""
    if family == 'q35':
        return _q35_array(s_text, sym, per_line)
    title, words, addr = _parse(s_text)
    sym = sym or 'clb_config'
    n = len(words)
    size = f'{n} words'
    at = f' __at(0x{addr:X})' if addr is not None else ''
    rows = ['    ' + ' '.join(f'CLB_DW({w});' for w in words[i:i + per_line]) for i in range(0, n, per_line)]
    head = (title + '\n' if title else '') + (
        '/* C form of the bitstream (openclb build --format c). The words are the body of a function that is never\n'
        '   called:\n'
        '     - CLB_DW(w) emits one program word through XC8 inline assembly (a const array would not do: on the PIC16\n'
        '       XC8 stores it as RETLW instructions, one byte per word);\n'
        '     - asm("FNROOT ...") keeps XC8 from dropping the function, which it otherwise does when the function is\n'
        '       never called, even if its address is taken (the address then silently becomes 0);\n'
        f'     - XC8 appends a RETURN after the last word, just after _end_{sym}: it is not part of the bitstream;\n'
        '     - never call the function.\n'
        + (f'   The bitstream is at the fixed address 0x{addr:X} (--autoload). Zero words after _end_{sym} end the start-up\n'
           '   image: the chip\'s start-up loader reads on after the bitstream (see openclb/autoload.py).\n'
           if addr is not None else '')
        + '   Use this file or bitstream.S, not both (they define the same labels).\n'
        f'   Firmware: #include "clb_output_mappings.h" (it declares start_{sym} and end_{sym}), then\n'
        f'     {LOAD[family].format(sym=sym)}\n'
        f'   Size: {size}.\n'
        '*/\n')
    return (head + '#include <xc.h>\n\n'
            '#define CLB_STR_(x) #x\n'
            '#define CLB_DW(w)   asm("DW " CLB_STR_(w))\n\n'
            + FUNC_NOTE.format(sym=sym) +
            f'void start_{sym}(void){at}\n'
            '{\n'
            + '\n'.join(rows) + '\n'
            f'    asm("GLOBAL _end_{sym}");\n'
            f'    asm("_end_{sym}:");\n'
            + (autoload_c_end() if addr is not None else '') +
            '}\n'
            f'asm("FNROOT _start_{sym}");\n')


FUNC_NOTE = """/* ===================================================================================================================
 * NOT EXECUTABLE CODE. NEVER CALL start_{sym}().
 * This "function" is only a container: its body is the CLB bitstream, one 14-bit word per CLB_DW(), so that the
 * bitstream can live in a .c file instead of an assembler file. The words are configuration data for the CLB, not
 * instructions. Calling it would execute them as PIC16 instructions. Firmware uses only its address:
 *     CLB16_Start(CLB16_ADDR(start_{sym}), ...)
 * =================================================================================================================== */
"""

DECL_NOTE_PIC16 = """/* NOT EXECUTABLE CODE: start_{sym} is declared as a function only so that the bitstream can be held in a .c file
   (its body is the CLB bitstream words). Never call it; use only its address, e.g. CLB16_Start(CLB16_ADDR(start_{sym}), ...). */
"""


def _q35_array(s_text, sym, per_line=8):
    """PIC18-Q35: the bitstream as a const array of 16-bit words (XC8 stores PIC18 const data as raw program-memory
    bytes, little-endian, so the words in flash equal the .S file's DW words). The scanner reads whole words, so the
    array must start at an even address: XC8 puts a large const array in the byte-aligned mediumconst psect (an odd
    start was seen), but an object with __section() gets its own psect with reloc=2, so __section() is used. With
    --autoload the array is absolute instead (__at(ADDR), ADDR a multiple of 0x100); XC8 keeps an absolute const object
    even when nothing references it (checked at -O0..-O3 and -Os), and the zero words that end the start-up image are
    the last elements of the array."""
    from .autoload import END_WORDS
    title, words, addr = _parse(s_text)
    sym = sym or 'clb_config'
    n = len(words)
    nall = n + (END_WORDS if addr is not None else 0)
    where = f' __at(0x{addr:X})' if addr is not None else f' __section("{sym}")'
    rows = ['    ' + ', '.join(words[i:i + per_line]) + ',' for i in range(0, n, per_line)]
    if addr is not None:   # the terminator on its own rows, after the bitstream words
        rows += [f'    /* end of the start-up image (--autoload): the start-up loader reads on after the bitstream, and zero\n'
                 f'       words stop it. Not part of the bitstream: index {n} on, from end_{sym}. */',
                 '    ' + ', '.join(['0x0000'] * END_WORDS) + ',']
    head = (title + '\n' if title else '') + (
        '/* C form of the bitstream (openclb build --format c): a const array of 16-bit words, which XC8 stores in\n'
        '   program memory as the same bytes the bitstream.S file would give.\n'
        + (f'     - __at(0x{addr:X}) (--autoload): the chip loads the CLB from there at reset. The last {END_WORDS} words are\n'
           '       zero and end the start-up image: the start-up loader reads on after the bitstream (openclb/autoload.py).\n'
           if addr is not None else
           f'     - __section("{sym}") keeps the array on an even address, which the NVM scanner needs (XC8 puts other large\n'
           '       const arrays at any byte address). Anywhere else in flash is fine: the loader writes the full address.\n')
        + '   Use this file or bitstream.S, not both (they define the same names).\n'
        f'   Firmware: #include "clb_output_mappings.h" (it declares start_{sym}), then\n'
        f'     {LOAD["q35"].format(sym=sym)}\n'
        f'   Size: {2 * n} bytes ({n} words).\n'
        '*/\n')
    return (head + '#include <stdint.h>\n\n'
            f'const uint16_t start_{sym}[{nall}]{where} = {{\n' + '\n'.join(rows) + '\n};\n')


def macro_stem(sym):
    """clb_quad -> CLB_QUAD, mydesign -> CLB_MYDESIGN (the prefix of the size macros)"""
    s = sym.upper()
    return s if s.startswith('CLB') else 'CLB_' + s


def decl_block(family, sym, nwords, autoload=False):
    """The declarations clb_output_mappings.h gets with --format c (inserted before its #endif)."""
    sym = sym or 'clb_config'
    stem = macro_stem(sym)
    if family == 'q35':
        from .autoload import END_WORDS
        nall = nwords + (END_WORDS if autoload else 0)
        return (f'/* Bitstream declarations (openclb build --format c). bitstream.c defines start_{sym}, a const array of\n'
                f'   {stem}_WORDS 16-bit words'
                + (f' followed by {END_WORDS} zero words that end the start-up image (--autoload)' if autoload else '')
                + f'.\n   Load it with {LOAD["q35"].format(sym=sym)}. end_{sym} is the word just past the bitstream, and\n'
                f'   (uint32_t)&end_{sym} - (uint32_t)&start_{sym} = {stem}_SIZE bytes. */\n'
                '#include <stdint.h>\n'
                f'extern const uint16_t start_{sym}[{nall}];\n'
                f'#define end_{sym} (start_{sym}[{stem}_WORDS])\n'
                f'#define {stem}_WORDS {nwords}\n'
                f'#define {stem}_SIZE {2 * nwords}\n')
    unit = 'words'
    size = nwords
    return (f'/* Bitstream declarations (openclb build --format c). bitstream.c defines start_{sym} as a function whose\n'
            f'   body is the bitstream (never call it) and end_{sym} as the label after the last word: use both for their\n'
            f'   addresses only, e.g. {LOAD[family].format(sym=sym)}\n'
            f'   Program-memory size: (uint16_t)&end_{sym} - (uint16_t)&start_{sym} = {stem}_SIZE {unit}. */\n'
            '#include <stdint.h>\n'
            + DECL_NOTE_PIC16.format(sym=sym) +
            f'extern void start_{sym}(void);\n'
            f'extern uint16_t end_{sym};\n'
            f'#define {stem}_WORDS {nwords}\n'
            f'#define {stem}_SIZE {size}\n')


def add_decl(h_text, family, sym, nwords, autoload=False):
    """clb_output_mappings.h text -> the same with decl_block() before its last #endif"""
    i = h_text.rindex('#endif')
    return h_text[:i] + decl_block(family, sym, nwords, autoload) + h_text[i:]
