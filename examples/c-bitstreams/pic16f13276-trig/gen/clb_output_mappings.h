/* CLB output mappings, generated offline by clb-re/frontend16 (design: trig.v).
   PIC16F132xx: PPS_OEn and CLBSWOUTk sources are in the bitstream; the pin picks CLBPPS_OE[n] through its TRISxyPPS,
   firmware reads CLBSWOUTk as bit k of CLB16_SwoutRead().
   Trigger ports (CLB_TRIGk, CLB_BLE_OUT_TRIGk, TMRxCLK/GATE/RST, CCPxCAP, ADCTRIG, CLBSWOUT12..15) get
   CLB_<port>_TRIG = their CLB_BLE_OUT_TRIG line.
   If the design has no such ports, this file defines nothing. */
#ifndef CLB_OUTPUT_MAPPINGS_H
#define CLB_OUTPUT_MAPPINGS_H
// CLB_TRIG2: CLB_BLE_OUT_TRIG[2] (header field 14, also CLBSWOUT14) from BLE 6
//   selects: T1/3CLK 20, T1/3 gate GSS 29, T2/4 CLKCON 18, T2/4 RSEL 23,
//            CCP CTS 10, ADC ACT 36
#define CLB_TRIG2_TRIG 2
// CLB_TRIG3: CLB_BLE_OUT_TRIG[3] (header field 15, also CLBSWOUT15) from BLE 10
//   selects: T1/3CLK 21, T1/3 gate GSS 30, T2/4 CLKCON 19, T2/4 RSEL 24,
//            CCP CTS 11, ADC ACT 37
#define CLB_TRIG3_TRIG 3
// TMR0CLK: CLB_BLE_OUT_TRIG[0] (header field 12, also CLBSWOUT12) from BLE 26
//   firmware: T0CON1.CS = 6 (Timer0 takes only line 0)
//   selects: T0CS 6, T1/3CLK 18, T1/3 gate GSS 27, T2/4 CLKCON 16, T2/4 RSEL 21,
//            CCP CTS 8, ADC ACT 34
#define CLB_TMR0CLK_TRIG 0
// TMR1CLK: CLB_BLE_OUT_TRIG[1] (header field 13, also CLBSWOUT13) from BLE 14
//   firmware: T1CLK = 19
//   selects: T1/3CLK 19, T1/3 gate GSS 28, T2/4 CLKCON 17, T2/4 RSEL 22,
//            CCP CTS 9, ADC ACT 35
#define CLB_TMR1CLK_TRIG 1
/* Bitstream declarations (openclb build --format c). bitstream.c defines start_clb_trig as a function whose
   body is the bitstream (never call it) and end_clb_trig as the label after the last word: use both for their
   addresses only, e.g. CLB16_Start(CLB16_ADDR(start_clb_trig), ...)
   Program-memory size: (uint16_t)&end_clb_trig - (uint16_t)&start_clb_trig = CLB_TRIG_SIZE words. */
#include <stdint.h>
/* NOT EXECUTABLE CODE: start_clb_trig is declared as a function only so that the bitstream can be held in a .c file
   (its body is the CLB bitstream words). Never call it; use only its address, e.g. CLB16_Start(CLB16_ADDR(start_clb_trig), ...). */
extern void start_clb_trig(void);
extern uint16_t end_clb_trig;
#define CLB_TRIG_WORDS 108
#define CLB_TRIG_SIZE 108
#endif
