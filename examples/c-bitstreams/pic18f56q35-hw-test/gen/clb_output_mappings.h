/* CLB output mappings for peripheral signals, generated offline by clb-re/frontend (design: main.v).
   If no peripheral signals are used, this file is empty. */
#ifndef CLB_OUTPUT_MAPPINGS_H
#define CLB_OUTPUT_MAPPINGS_H
/* Bitstream declarations (openclb build --format c). bitstream.c defines start_clb_hw, a const array of
   CLB_HW_WORDS 16-bit words.
   Load it with CLB_Load((uint32_t)&start_clb_hw, ...). end_clb_hw is the word just past the bitstream, and
   (uint32_t)&end_clb_hw - (uint32_t)&start_clb_hw = CLB_HW_SIZE bytes. */
#include <stdint.h>
extern const uint16_t start_clb_hw[418];
#define end_clb_hw (start_clb_hw[CLB_HW_WORDS])
#define CLB_HW_WORDS 418
#define CLB_HW_SIZE 836
#endif
