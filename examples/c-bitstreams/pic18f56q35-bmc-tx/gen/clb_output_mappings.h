/* CLB output mappings for peripheral signals, generated offline by clb-re/frontend (design: clb_bmc_tx.v).
   If no peripheral signals are used, this file is empty. */
#ifndef CLB_OUTPUT_MAPPINGS_H
#define CLB_OUTPUT_MAPPINGS_H
/* Bitstream declarations (openclb build --format c). bitstream.c defines start_clb_bmc, a const array of
   CLB_BMC_WORDS 16-bit words.
   Load it with CLB_Load((uint32_t)&start_clb_bmc, ...). end_clb_bmc is the word just past the bitstream, and
   (uint32_t)&end_clb_bmc - (uint32_t)&start_clb_bmc = CLB_BMC_SIZE bytes. */
#include <stdint.h>
extern const uint16_t start_clb_bmc[418];
#define end_clb_bmc (start_clb_bmc[CLB_BMC_WORDS])
#define CLB_BMC_WORDS 418
#define CLB_BMC_SIZE 836
#endif
