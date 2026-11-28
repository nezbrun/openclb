/* CLB output mappings for peripheral signals, generated offline by clb-re/frontend (design: button.v).
   If no peripheral signals are used, this file is empty. */
#ifndef CLB_OUTPUT_MAPPINGS_H
#define CLB_OUTPUT_MAPPINGS_H
/* Bitstream declarations (openclb build --format c). bitstream.c defines start_clb_button, a const array of
   CLB_BUTTON_WORDS 16-bit words followed by 8 zero words that end the start-up image (--autoload).
   Load it with CLB_Load((uint32_t)&start_clb_button, ...). end_clb_button is the word just past the bitstream, and
   (uint32_t)&end_clb_button - (uint32_t)&start_clb_button = CLB_BUTTON_SIZE bytes. */
#include <stdint.h>
extern const uint16_t start_clb_button[426];
#define end_clb_button (start_clb_button[CLB_BUTTON_WORDS])
#define CLB_BUTTON_WORDS 418
#define CLB_BUTTON_SIZE 836
/* Automatic CLB configuration at start-up (openclb build --autoload): the bitstream is at 0xFB00..0xFE43 (bytes), then 8 zero words to 0xFE53
   (bitstream.S: an absolute psect; bitstream.c: __at()). The zero words after _end_ end the start-up image: the
   chip's start-up loader reads on after the bitstream as register writes, and without them the firmware may not
   start (seen on the PIC16F13276; openclb/autoload.py).
   Set these configuration bits in the firmware (where the other #pragma config lines are, e.g. MCC's config_bits.c):
     #pragma config CLBSU = ON      (the CLB is configured from CLBSA * 256 at start-up)
     #pragma config CPUHALT = OFF   (the CPU then runs normally)
     #pragma config CLBSA = 0xFB
   The firmware no longer loads the bitstream (no CLB_Load / CLB16_Start). It still sets the CLB clock (CLBCLK), the
   PPS and the other CLB registers, and then sets the CLBCON enable bit (datasheet: "Automatic Configuration on
   Start-Up and CPU Executes Code"). Keep the range clear of the Storage Area Flash if SAF is enabled. */
#define CLB_AUTOLOAD_ADDR 0xFB00
#define CLB_AUTOLOAD_CLBSA 0xFB
#endif
