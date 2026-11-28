/* CLB bitstream for the PIC16F132xx (PIC16F13256/76), 108 words, generated offline by clb-re/frontend16 (design: auto.v) */
/* C form of the bitstream (openclb build --format c). The words are the body of a function that is never
   called:
     - CLB_DW(w) emits one program word through XC8 inline assembly (a const array would not do: on the PIC16
       XC8 stores it as RETLW instructions, one byte per word);
     - asm("FNROOT ...") keeps XC8 from dropping the function, which it otherwise does when the function is
       never called, even if its address is taken (the address then silently becomes 0);
     - XC8 appends a RETURN after the last word, just after _end_clb_auto: it is not part of the bitstream;
     - never call the function.
   The bitstream is at the fixed address 0x3F00 (--autoload). Zero words after _end_clb_auto end the start-up
   image: the chip's start-up loader reads on after the bitstream (see openclb/autoload.py).
   Use this file or bitstream.S, not both (they define the same labels).
   Firmware: #include "clb_output_mappings.h" (it declares start_clb_auto and end_clb_auto), then
     CLB16_Start(CLB16_ADDR(start_clb_auto), ...)
   Size: 108 words.
*/
#include <xc.h>

#define CLB_STR_(x) #x
#define CLB_DW(w)   asm("DW " CLB_STR_(w))

/* ===================================================================================================================
 * NOT EXECUTABLE CODE. NEVER CALL start_clb_auto().
 * This "function" is only a container: its body is the CLB bitstream, one 14-bit word per CLB_DW(), so that the
 * bitstream can live in a .c file instead of an assembler file. The words are configuration data for the CLB, not
 * instructions. Calling it would execute them as PIC16 instructions. Firmware uses only its address:
 *     CLB16_Start(CLB16_ADDR(start_clb_auto), ...)
 * =================================================================================================================== */
void start_clb_auto(void) __at(0x3F00)
{
    CLB_DW(0x0BD9); CLB_DW(0x05E2); CLB_DW(0x0000); CLB_DW(0x0000); CLB_DW(0x0000); CLB_DW(0x0000); CLB_DW(0x03E1); CLB_DW(0x3C1F);
    CLB_DW(0x21F0); CLB_DW(0x3E1F); CLB_DW(0x03F0); CLB_DW(0x3E1F); CLB_DW(0x03E1); CLB_DW(0x3E1F); CLB_DW(0x03E1); CLB_DW(0x3C1F);
    CLB_DW(0x21F5); CLB_DW(0x08BF); CLB_DW(0x17F5); CLB_DW(0x3E1F); CLB_DW(0x03E1); CLB_DW(0x3E1F); CLB_DW(0x0080); CLB_DW(0x1004);
    CLB_DW(0x1040); CLB_DW(0x3E1F); CLB_DW(0x03F0); CLB_DW(0x3EC6); CLB_DW(0x180D); CLB_DW(0x3EDF); CLB_DW(0x33E6); CLB_DW(0x0582);
    CLB_DW(0x27F0); CLB_DW(0x3E1F); CLB_DW(0x03F0); CLB_DW(0x3E1F); CLB_DW(0x03E1); CLB_DW(0x3E1F); CLB_DW(0x188C); CLB_DW(0x10DF);
    CLB_DW(0x2DF0); CLB_DW(0x3E1F); CLB_DW(0x03F0); CLB_DW(0x3E1F); CLB_DW(0x03E1); CLB_DW(0x3E1F); CLB_DW(0x03E1); CLB_DW(0x3C1F);
    CLB_DW(0x21F8); CLB_DW(0x0CE0); CLB_DW(0x2017); CLB_DW(0x3E1F); CLB_DW(0x03E1); CLB_DW(0x3E1F); CLB_DW(0x00C0); CLB_DW(0x0000);
    CLB_DW(0x1050); CLB_DW(0x3E1F); CLB_DW(0x03F0); CLB_DW(0x3E04); CLB_DW(0x3C90); CLB_DW(0x12E4); CLB_DW(0x03E1); CLB_DW(0x3C1F);
    CLB_DW(0x21F0); CLB_DW(0x3E1F); CLB_DW(0x03F0); CLB_DW(0x3E1F); CLB_DW(0x03E1); CLB_DW(0x3E1F); CLB_DW(0x03E1); CLB_DW(0x3C1F);
    CLB_DW(0x21F0); CLB_DW(0x3E1F); CLB_DW(0x03F0); CLB_DW(0x3E1F); CLB_DW(0x03E1); CLB_DW(0x3E1F); CLB_DW(0x03E1); CLB_DW(0x3C1F);
    CLB_DW(0x21F8); CLB_DW(0x0904); CLB_DW(0x1FF7); CLB_DW(0x0806); CLB_DW(0x201E); CLB_DW(0x02E5); CLB_DW(0x03E1); CLB_DW(0x3C1F);
    CLB_DW(0x21F0); CLB_DW(0x3E1F); CLB_DW(0x03F0); CLB_DW(0x3F1F); CLB_DW(0x23F1); CLB_DW(0x3D1F); CLB_DW(0x23F1); CLB_DW(0x3D1F);
    CLB_DW(0x11F8); CLB_DW(0x3F1F); CLB_DW(0x23E8); CLB_DW(0x3F1F); CLB_DW(0x23F1); CLB_DW(0x3D1F); CLB_DW(0x0000); CLB_DW(0x0000);
    CLB_DW(0x0000); CLB_DW(0x0000); CLB_DW(0x3800); CLB_DW(0x0000);
    asm("GLOBAL _end_clb_auto");
    asm("_end_clb_auto:");
    /* end of the start-up image (--autoload): the start-up loader reads on after the bitstream, and zero
       words stop it. Not part of the bitstream (after _end_). */
    CLB_DW(0x0000); CLB_DW(0x0000); CLB_DW(0x0000); CLB_DW(0x0000); CLB_DW(0x0000); CLB_DW(0x0000); CLB_DW(0x0000); CLB_DW(0x0000);
}
asm("FNROOT _start_clb_auto");
