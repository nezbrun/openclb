/* CLB output mappings, generated offline by clb-re/frontend16 (design: button.v).
   PPS_OEn output enables are not part of the bitstream: firmware selects their BLE with CLB16_SetOutputEnable.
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
#define CLB_BUTTON_WORDS 102
#define CLB_BUTTON_SIZE 102
#endif
