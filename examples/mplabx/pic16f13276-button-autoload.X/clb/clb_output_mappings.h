/* CLB output mappings, generated offline by clb-re/frontend16 (design: button.v).
   PIC16F132xx: PPS_OEn and CLBSWOUTk sources are in the bitstream; the pin picks CLBPPS_OE[n] through its TRISxyPPS,
   firmware reads CLBSWOUTk as bit k of CLB16_SwoutRead().
   Trigger ports (CLB_TRIGk, CLB_BLE_OUT_TRIGk, TMRxCLK/GATE/RST, CCPxCAP, ADCTRIG, CLBSWOUT12..15) get
   CLB_<port>_TRIG = their CLB_BLE_OUT_TRIG line.
   If the design has no such ports, this file defines nothing. */
#ifndef CLB_OUTPUT_MAPPINGS_H
#define CLB_OUTPUT_MAPPINGS_H
/* Bitstream declarations (openclb build --format c). bitstream.c defines start_clb_button as a function whose
   body is the bitstream (never call it) and end_clb_button as the label after the last word: use both for their
   addresses only, e.g. CLB16_Start(CLB16_ADDR(start_clb_button), ...)
   Program-memory size: (uint16_t)&end_clb_button - (uint16_t)&start_clb_button = CLB_BUTTON_SIZE words. */
#include <stdint.h>
/* NOT EXECUTABLE CODE: start_clb_button is declared as a function only so that the bitstream can be held in a .c file
   (its body is the CLB bitstream words). Never call it; use only its address, e.g. CLB16_Start(CLB16_ADDR(start_clb_button), ...). */
extern void start_clb_button(void);
extern uint16_t end_clb_button;
#define CLB_BUTTON_WORDS 108
#define CLB_BUTTON_SIZE 108
/* Automatic CLB configuration at start-up (openclb build --autoload): the bitstream is at 0x3F00..0x3F6B (words), then 8 zero words to 0x3F73
   (bitstream.S: an absolute psect; bitstream.c: __at()). The zero words after _end_ end the start-up image: the
   chip's start-up loader reads on after the bitstream as register writes, and without them the firmware may not
   start (seen on the PIC16F13276; openclb/autoload.py).
   Set these configuration bits in the firmware (where the other #pragma config lines are, e.g. MCC's config_bits.c):
     #pragma config CLBSU = ON      (the CLB is configured from CLBSA * 256 at start-up)
     #pragma config CPUHALT = OFF   (the CPU then runs normally)
     #pragma config CLBSA = 0x3F
   The firmware no longer loads the bitstream (no CLB_Load / CLB16_Start). It still sets the CLB clock (CLBCLK), the
   PPS and the other CLB registers, and then sets the CLBCON enable bit (datasheet: "Automatic Configuration on
   Start-Up and CPU Executes Code"). Keep the range clear of the Storage Area Flash if SAF is enabled. */
#define CLB_AUTOLOAD_ADDR 0x3F00
#define CLB_AUTOLOAD_CLBSA 0x3F
#endif
