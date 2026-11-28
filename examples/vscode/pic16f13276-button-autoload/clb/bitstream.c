/* CLB bitstream for the PIC16F132xx (PIC16F13256/76), 108 words, generated offline by clb-re/frontend16 (design: button.v) */
/* C form of the bitstream (openclb build --format c). The words are the body of a function that is never
   called:
     - CLB_DW(w) emits one program word through XC8 inline assembly (a const array would not do: on the PIC16
       XC8 stores it as RETLW instructions, one byte per word);
     - asm("FNROOT ...") keeps XC8 from dropping the function, which it otherwise does when the function is
       never called, even if its address is taken (the address then silently becomes 0);
     - XC8 appends a RETURN after the last word, just after _end_clb_button: it is not part of the bitstream;
     - never call the function.
   The bitstream is at the fixed address 0x3F00 (--autoload). Zero words after _end_clb_button end the start-up
   image: the chip's start-up loader reads on after the bitstream (see openclb/autoload.py).
   Use this file or bitstream.S, not both (they define the same labels).
   Firmware: #include "clb_output_mappings.h" (it declares start_clb_button and end_clb_button), then
     CLB16_Start(CLB16_ADDR(start_clb_button), ...)
   Size: 108 words.
*/
#include <xc.h>

#define CLB_STR_(x) #x
#define CLB_DW(w)   asm("DW " CLB_STR_(w))

/* ===================================================================================================================
 * NOT EXECUTABLE CODE. NEVER CALL start_clb_button().
 * This "function" is only a container: its body is the CLB bitstream, one 14-bit word per CLB_DW(), so that the
 * bitstream can live in a .c file instead of an assembler file. The words are configuration data for the CLB, not
 * instructions. Calling it would execute them as PIC16 instructions. Firmware uses only its address:
 *     CLB16_Start(CLB16_ADDR(start_clb_button), ...)
 * =================================================================================================================== */
void start_clb_button(void) __at(0x3F00)
{
    CLB_DW(0x0000); CLB_DW(0x0000); CLB_DW(0x0000); CLB_DW(0x0000); CLB_DW(0x0000); CLB_DW(0x0000); CLB_DW(0x2975); CLB_DW(0x3D5F);
    CLB_DW(0x15F0); CLB_DW(0x3E1F); CLB_DW(0x03F0); CLB_DW(0x3E1F); CLB_DW(0x03E1); CLB_DW(0x3E1F); CLB_DW(0x03E1); CLB_DW(0x3C1F);
    CLB_DW(0x21F0); CLB_DW(0x3E1F); CLB_DW(0x03F0); CLB_DW(0x3E1F); CLB_DW(0x03E1); CLB_DW(0x3E1F); CLB_DW(0x03E1); CLB_DW(0x3C1F);
    CLB_DW(0x21F0); CLB_DW(0x3E1F); CLB_DW(0x03F0); CLB_DW(0x3E1F); CLB_DW(0x03E1); CLB_DW(0x3E1F); CLB_DW(0x03E1); CLB_DW(0x3C1F);
    CLB_DW(0x21F0); CLB_DW(0x3E1F); CLB_DW(0x03F0); CLB_DW(0x3E1F); CLB_DW(0x03E1); CLB_DW(0x3E1F); CLB_DW(0x03E1); CLB_DW(0x3C1F);
    CLB_DW(0x21F0); CLB_DW(0x3E1F); CLB_DW(0x03F0); CLB_DW(0x3E1F); CLB_DW(0x03E1); CLB_DW(0x3E1F); CLB_DW(0x03E1); CLB_DW(0x3C1F);
    CLB_DW(0x21F0); CLB_DW(0x3E1F); CLB_DW(0x03F0); CLB_DW(0x3E1F); CLB_DW(0x03E1); CLB_DW(0x3E1F); CLB_DW(0x03E1); CLB_DW(0x3C1F);
    CLB_DW(0x21F0); CLB_DW(0x3E1F); CLB_DW(0x03F0); CLB_DW(0x3E1F); CLB_DW(0x03E1); CLB_DW(0x3E1F); CLB_DW(0x03E1); CLB_DW(0x3C1F);
    CLB_DW(0x21F0); CLB_DW(0x3E1F); CLB_DW(0x03F0); CLB_DW(0x3E1F); CLB_DW(0x03E1); CLB_DW(0x3E1F); CLB_DW(0x03E1); CLB_DW(0x3C1F);
    CLB_DW(0x21F0); CLB_DW(0x3E1F); CLB_DW(0x03F0); CLB_DW(0x3E1F); CLB_DW(0x03E1); CLB_DW(0x3E1F); CLB_DW(0x03E1); CLB_DW(0x3C1F);
    CLB_DW(0x21F0); CLB_DW(0x3E1F); CLB_DW(0x03F0); CLB_DW(0x3E1F); CLB_DW(0x03E1); CLB_DW(0x3E1F); CLB_DW(0x03E1); CLB_DW(0x3C1F);
    CLB_DW(0x21F0); CLB_DW(0x3E1F); CLB_DW(0x03F0); CLB_DW(0x3F1F); CLB_DW(0x23F1); CLB_DW(0x3D00); CLB_DW(0x23F1); CLB_DW(0x3D1F);
    CLB_DW(0x11F8); CLB_DW(0x3F1F); CLB_DW(0x23E8); CLB_DW(0x3F1F); CLB_DW(0x23F1); CLB_DW(0x3D1F); CLB_DW(0x0000); CLB_DW(0x0000);
    CLB_DW(0x0000); CLB_DW(0x0000); CLB_DW(0x3800); CLB_DW(0x0000);
    asm("GLOBAL _end_clb_button");
    asm("_end_clb_button:");
    /* end of the start-up image (--autoload): the start-up loader reads on after the bitstream, and zero
       words stop it. Not part of the bitstream (after _end_). */
    CLB_DW(0x0000); CLB_DW(0x0000); CLB_DW(0x0000); CLB_DW(0x0000); CLB_DW(0x0000); CLB_DW(0x0000); CLB_DW(0x0000); CLB_DW(0x0000);
}
asm("FNROOT _start_clb_button");
