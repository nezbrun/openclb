/* CLB output mappings for peripheral signals, generated offline by clb-re/frontend (design: button.v).
   If no peripheral signals are used, this file is empty. */
#ifndef CLB_OUTPUT_MAPPINGS_H
#define CLB_OUTPUT_MAPPINGS_H
/* Bitstream declarations (openclb build --format c). bitstream.c defines start_clb_button, a const array of
   CLB_BUTTON_WORDS 16-bit words.
   Load it with CLB_Load((uint32_t)&start_clb_button, ...). end_clb_button is the word just past the bitstream, and
   (uint32_t)&end_clb_button - (uint32_t)&start_clb_button = CLB_BUTTON_SIZE bytes. */
#include <stdint.h>
extern const uint16_t start_clb_button[418];
#define end_clb_button (start_clb_button[CLB_BUTTON_WORDS])
#define CLB_BUTTON_WORDS 418
#define CLB_BUTTON_SIZE 836
#endif
