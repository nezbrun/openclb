"""--autoload: the zero words that end the start-up image after the bitstream.

With CLBSU = ON the chip's start-up state machine loads "the CLB, along with any other (user-defined) peripherals"
(PIC16F13276 and PIC18F56Q35 datasheets; CPUHALT: "after loading the CLB/Special Function Register (SFR) image").
So it does not stop at the end of the bitstream: it goes on reading the words after it as register writes.

Found on the PIC16F13276 (2026-11-27, CLB_TEST 10, bitstream at word 0x3F00, 108 words + XC8's RETURN at 0x3F6C):
  - words after the bitstream erased (0x3FFF), or string constants the linker put there: the firmware never starts;
  - zero words there: it runs and the CLB is configured. The pass/fail pattern of single words
    (0x3F6D..0x3F70) depends on more than one word, so the image format is not known; zeros end it.
It only worked before because the next bitstream in flash started with six zero words.

So --autoload writes END_WORDS zero words straight after _end_<sym> (inside the same absolute psect / __at function,
so the linker cannot put anything else there). They are not part of the bitstream: _end_<sym> and the sizes in
clb_output_mappings.h still count only the bitstream words.
"""

END_WORDS = 8


def s_lines():
    """the terminator in bitstream.S, after the _end_<sym> label"""
    return ('/* end of the start-up image (--autoload): the start-up loader reads on after the bitstream, and zero '
            'words stop it */\n' + ''.join('    DW  0x0000\n' for _ in range(END_WORDS)))


def c_lines():
    """the terminator in bitstream.c, after asm("_end_<sym>:")"""
    return ('    /* end of the start-up image (--autoload): the start-up loader reads on after the bitstream, and zero\n'
            '       words stop it. Not part of the bitstream (after _end_). */\n'
            '    ' + ' '.join('CLB_DW(0x0000);' for _ in range(END_WORDS)) + '\n')
