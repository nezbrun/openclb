#ifndef BMC_LOOPBACK_H
#define BMC_LOOPBACK_H

/* On-chip loopback test of the CLB BMC transmitter (clb_bmc_tx.v, bitstream gen/bitstream.S, symbol clb_bmc).
   Init loads the bitstream; Run sends one GoodCRC frame per call (MessageID cycling 0..7) through DMA1,
   samples the CLB output, and dumps the edges on UART2 (COM3, 115200 8N1, host must assert DTR).
   Check on the PC with clb-bmc-tx/loopback_check.mjs. */
void BMC_LoopbackInit(void);
void BMC_LoopbackRun(void);

#endif
