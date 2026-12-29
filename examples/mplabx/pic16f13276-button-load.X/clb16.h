/*
 * clb16: driver for the PIC16F131xx CLB (PIC16F13113 ... PIC16F13145) and PIC16F132xx (PIC16F13214 ... PIC16F13276), part of
 * openclb (MIT license), for bitstreams from `openclb build` or from Microchip's CLB Synthesizer.
 *
 * Self-contained: needs only <xc.h>. Copy clb16.c and clb16.h into a project (`openclb drivers`).
 * Everything here was measured on a PIC16F13145 (Curiosity Nano EV06M52A) and a PIC16F13276 (EV18Z11A); loading with
 * the scanner, RxyPPS, TRISxyPPS and CLBSWOUTL were also confirmed on a PIC16F13246:
 *   - The NVM scanner loads the CLB only with CRCCON0.CRCEN = 1 and CRCGO = 1 (Microchip's generated clb1.c omits them).
 *   - CLBCLK must be set before loading.
 *   - CLBSWIN: write U, H, M, then L (L latches all four). The value reaches the logic on the 2nd CLB clock; CLBCON.BUSY
 *     clears after the 3rd. A write while BUSY is set is lost, so the CLB clock must run and writes must wait.
 *   - Pin inputs in sync/edge mode pass two flip-flops; async is immediate.
 *   - Interrupt flag CLB1IFk (PIR7) is set on a rising edge of the selected BLE.
 *
 * Typical use:
 *     extern uint16_t start_clb_mydesign;                 // from bitstream.S (synth16.mjs --symbol clb_mydesign)
 *     RB4PPS = CLB16_PPS_OUT(0);                          // CLBPPSOUT0 -> RB4 (and TRISB4 = 0)
 *     CLBIN0PPS = CLB16_PPS_IN('C', 3);                   // RC3 -> CLBIN0PPS
 *     if (CLB16_Start(CLB16_ADDR(start_clb_mydesign), CLB16_CLK_HFINTOSC) != CLB16_OK) { ... }
 *     CLB16_SwinSet(5, true);                             // CLBSWIN5 = 1 (waits for the previous write)
 */
#ifndef CLB16_H
#define CLB16_H

#include <stdint.h>
#include <stdbool.h>

// Device family. PIC16F131xx (PIC16F13145 ...): output enables through CLBPPSCONn.
// PIC16F132xx: no CLBPPSCONn (output enables through TRISxyPPS = CLB16_PPS_OE(n)); adds software
// outputs CLBSWOUTH/L and the debug register CLBDEBUG0; CLBCLK code 0 = the CLBCLKPPS pin.
// (To use a device that is not listed, define CLB16_PIC16F132XX as 1 or 0 in the compiler options.)
#ifndef CLB16_PIC16F132XX
#if defined(_16F13214) || defined(_16F13215) || defined(_16F13224) || defined(_16F13225) || defined(_16F13226) || \
    defined(_16F13244) || defined(_16F13245) || defined(_16F13246) || defined(_16F13254) || defined(_16F13255) || \
    defined(_16F13256) || defined(_16F13274) || defined(_16F13275) || defined(_16F13276)
#define CLB16_PIC16F132XX       1
#elif defined(_16F13113) || defined(_16F13114) || defined(_16F13115) || defined(_16F13123) || defined(_16F13124) || \
    defined(_16F13125) || defined(_16F13143) || defined(_16F13144) || defined(_16F13145)
#define CLB16_PIC16F132XX       0
#else
#error "clb16: not a PIC16F131xx or PIC16F132xx device this driver knows (see CLB16_PIC16F132XX in clb16.h)"
#endif
#endif

// Bitstream length. PIC16F131xx: 102 words. PIC16F132xx: 108 words (84-bit header + the PIC16F131xx layout).
#ifndef CLB16_BITSTREAM_WORDS
#if CLB16_PIC16F132XX
#define CLB16_BITSTREAM_WORDS 108u
#else
#define CLB16_BITSTREAM_WORDS 102u
#endif
#endif

// CLBCLK clock sources (PIC16F13145 datasheet Table 29-4, PIC16F13276 Table 29-3: codes 1..14 are the same)
#if CLB16_PIC16F132XX
#define CLB16_CLK_CLBCLKPPS     0u   // PIC16F132xx: the dedicated clock pin (CLBCLKPPS)
#define CLB16_CLK_SOSC          17u
#define CLB16_CLK_CLKR          18u
#else
#define CLB16_CLK_NONE          0u
#endif
#define CLB16_CLK_CLBIN0PPS     1u   // a pin through CLBIN0PPS (also CLBIN1PPS..CLBIN3PPS = 2..4)
#define CLB16_CLK_CLBIN1PPS     2u
#define CLB16_CLK_CLBIN2PPS     3u
#define CLB16_CLK_CLBIN3PPS     4u
#define CLB16_CLK_FOSC          5u
#define CLB16_CLK_HFINTOSC      6u
#define CLB16_CLK_LFINTOSC      7u
#define CLB16_CLK_MFINTOSC_500K 8u
#define CLB16_CLK_MFINTOSC_32K  9u
#define CLB16_CLK_EXTOSC        10u
#define CLB16_CLK_ADCRC         11u
#define CLB16_CLK_TMR0          12u   // TMR0 overflow
#define CLB16_CLK_TMR1          13u   // TMR1 overflow
#define CLB16_CLK_TMR2          14u   // TMR2 postscaled output

// Result codes (bit flags)
#define CLB16_OK                0u
#define CLB16_LOAD_STALL        1u   // the scanner did not finish
#define CLB16_LOAD_ABORT        2u   // the scanner aborted (DABORT)
#define CLB16_SWIN_TIMEOUT      4u   // a CLBSWIN write did not arrive: is the CLB enabled and its clock running?

// How long the CLBSWIN functions wait for BUSY to clear (polls; ~0.5 us each at 32 MHz). 3 CLB clocks are needed,
// so raise this for very slow CLB clocks (e.g. timer overflows).
#ifndef CLB16_SWIN_POLLS
#define CLB16_SWIN_POLLS        200000ul
#endif

// Word address of a bitstream linked from a bitstream.S with the label _start_<sym>: CLB16_ADDR(start_<sym>)
#define CLB16_ADDR(sym)         ((uint16_t)&(sym))
// RxyPPS value that puts CLBPPSOUTn on pin Rxy (PIC16F131xx 0x24 + n, PIC16F132xx 0x36 + n)
#if CLB16_PIC16F132XX
#define CLB16_PPS_OUT(n)        ((uint8_t)(0x36u + (n)))
#else
#define CLB16_PPS_OUT(n)        ((uint8_t)(0x24u + (n)))
#endif
#if CLB16_PIC16F132XX
// PIC16F132xx: TRISxyPPS value that lets CLBPPS_OEn drive pin Rxy (1 = drive). Measured: 1 + n
// (the PPS chapter's table; the CLB chapter's 2 + n is wrong). Only bits 3:0 count: 0 = TRIS control, 9..15 = always
// drive, and codes 16..63 repeat 0..15 (measured, experiment 5).
// Keep TRISxy = 1: the pin drives when CLBPPS_OEn = 1 OR TRISxy = 0 (measured on the board).
// Only pins with a TRISxyPPS register have this, and only one port has them, chosen by the package:
//   8, 14 and 20 pins (PIC16F1321x, 1322x, 1324x): PORTA (RA0, RA1, RA2, RA4, RA5)   Table 18-3 of DS40002686B and
//                                                                                    DS40002682B
//   28 and 40 pins (PIC16F1325x, 1327x): PORTC                                       DS40002664C Table 18-3
// For a pin without one, see "open drain" in the openclb README.
#define CLB16_PPS_OE(n)         ((uint8_t)(1u + (n)))

// Device pack PIC16F1xxxx_DFP 1.32.471: on the 14- and 20-pin parts the header declares TRISCnPPS (no effect on the
// chip) instead of TRISAnPPS, and on the 8-pin parts no TRISxyPPS at all. These are the real registers, e.g.  CLB16_TRISA2PPS = CLB16_PPS_OE(0);
#if defined(_16F13214) || defined(_16F13215) || defined(_16F13224) || defined(_16F13225) || defined(_16F13226) || defined(_16F13244) || defined(_16F13245) || \
    defined(_16F13246)
extern volatile unsigned char CLB16_TRISA0PPS __at(0x1DC0);
extern volatile unsigned char CLB16_TRISA1PPS __at(0x1DC1);
extern volatile unsigned char CLB16_TRISA2PPS __at(0x1DC2);
extern volatile unsigned char CLB16_TRISA4PPS __at(0x1DC4);
extern volatile unsigned char CLB16_TRISA5PPS __at(0x1DC5);
#endif
#endif
// xxxPPS input value for pin R<port><pin>, e.g. CLB16_PPS_IN('C', 3) = RC3
#define CLB16_PPS_IN(port, pin) ((uint8_t)((((port) - 'A') << 3) | (pin)))

// Output enable select for CLBPPSOUTn (CLB16_SetOutputEnable). Measured on the board:
//   CLB16_OE_TRIS : the pin drives when its TRIS bit is 0 (normal GPIO behaviour)
//   CLB16_OE_BLE  : the pin drives exactly when that BLE outputs 1, whatever the TRIS bit says
#define CLB16_OE_TRIS           0u   // the pin's TRIS bit (default)
#define CLB16_OE_BLE(n)         ((uint8_t)(8u + ((n) >> 2)))   // BLE n, n = 3, 7, 11, ... 31 (any output may use any of them)
// A design's PPS_OEn port is placed on one of those BLEs; synth16.mjs writes it to clb_output_mappings.h:
//     CLB16_SetOutputEnable(n, CLB16_OE_BLE(CLB_PPS_OEn_BLE));

// Load a bitstream (word address in program memory) with the NVM scanner. Set CLBCLK first (CLB16_Start does).
// Leaves the CLB disabled. Returns CLB16_OK or CLB16_LOAD_* flags.
uint8_t CLB16_Load(uint16_t wordAddr);

// Disable, set the clock (enabling its oscillator), load, output enables = TRIS, clear the IRQ flags, enable.
// Pin PPS settings are left to the caller. Returns CLB16_OK or CLB16_LOAD_* flags.
uint8_t CLB16_Start(uint16_t wordAddr, uint8_t clk);

// Change the clock source; enables the oscillator if needed. Keeps the CLB's enabled/disabled state.
void CLB16_SetClock(uint8_t clk);

void CLB16_Enable(void);
void CLB16_Disable(void);

#if !CLB16_PIC16F132XX
// Output enable of CLBPPSOUTn (0..7): CLB16_OE_TRIS or CLB16_OE_BLE(3, 7, ... 31). PIC16F131xx only.
void CLB16_SetOutputEnable(uint8_t out, uint8_t oesel);
#else
// PIC16F132xx: the 16 software outputs CLBSWOUTH:L (bit k = the design's CLBSWOUTk port), captured with RDHOLD.
// Which BLE each one shows is set in the bitstream header; an output the design does not use reads 0.
uint16_t CLB16_SwoutRead(void);
// PIC16F132xx: the output of any BLE (0..31), through CLBDEBUG0 and CLBCON.DB0STAT.
uint8_t  CLB16_DebugRead(uint8_t ble);
#endif

// Software inputs. The waiting functions first wait until the previous write has arrived (CLB16_SWIN_TIMEOUT if not).
bool     CLB16_SwinBusy(void);
uint8_t  CLB16_SwinWait(void);                    // wait until the last write has reached the logic
uint8_t  CLB16_SwinWrite32(uint32_t value);       // all 32 bits
uint8_t  CLB16_SwinWriteL(uint8_t value);         // CLBSWIN7..0 only (U, H, M keep their last values)
uint8_t  CLB16_SwinSet(uint8_t bit, bool on);     // one bit, the others unchanged
uint32_t CLB16_SwinValue(void);                   // the value last written
void     CLB16_SwinWriteNoWait(uint32_t value);   // raw write, no BUSY wait (for a CLB clock you step yourself)

// Interrupts CLB1IF0..3 (PIR7 bits 0..3; set on a rising edge of the selected BLE)
#define CLB16_IrqFlag(k)        ((PIR7 >> (k)) & 1u)
#define CLB16_IrqClear(k)       (PIR7 &= (uint8_t)~(1u << (k)))
#define CLB16_IrqEnable(k)      (PIE7 |= (uint8_t)(1u << (k)))
#define CLB16_IrqDisable(k)     (PIE7 &= (uint8_t)~(1u << (k)))

#endif
