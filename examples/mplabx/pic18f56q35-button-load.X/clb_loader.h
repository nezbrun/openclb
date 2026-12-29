#ifndef CLB_LOADER_H
#define CLB_LOADER_H

/*
 * PIC18-Q35 (PIC18F24/25/26/44/45/46/54/55/56Q35) CLB bitstream loader (CRC/NVM scanner -> CLB), part of openclb (MIT license).
 * Use it with a bitstream.S from `openclb build`: extern uint32_t start_clb_config; CLB_Load((uint32_t)&start_clb_config, ...).
 *
 * Rules found on hardware:
 *   - CRCEN = 1 and SCANPR = 0 (scanner above the CPU), MREG = 0 (program flash), CLBCLK set before scanning.
 *   - The PRLOCK unlock sequence must end in a constant PRLOCKED write.
 *   - PR1WAY = ON: PRLOCKED can be set (and cleared) once per reset. So the arbiter is locked ONCE and left locked.
 *     Any other priorities (e.g. DMA1PR for a DMA that feeds CLBSWIN) must be written BEFORE the first
 *     CLB_ArbiterLock()/CLB_Load(); writes to the priority registers are ignored while locked.
 *   - CLBCON.LOAD stays 0 after a manual load; success is judged by the scanner finishing (SGO cleared).
 */
#include <xc.h>
#include <stdint.h>
#include <stdbool.h>

/* (To try a device that is not listed, define CLB_LOADER_ANY_DEVICE in the compiler options.) */
#if !defined(CLB_LOADER_ANY_DEVICE) && \
    !(defined(_18F24Q35) || defined(_18F25Q35) || defined(_18F26Q35) || defined(_18F44Q35) || defined(_18F45Q35) || \
      defined(_18F46Q35) || defined(_18F54Q35) || defined(_18F55Q35) || defined(_18F56Q35))
#error "clb_loader: not a PIC18-Q35 device this driver knows (see CLB_LOADER_ANY_DEVICE in clb_loader.h)"
#endif

#define CLB_BITSTREAM_WORDS 418UL

/* Optional register snapshot of a load, for diagnostics. */
typedef struct {
    uint8_t  scancon0_start;     /* SCANCON0 just after SGO = 1 */
    uint8_t  prlock_start;       /* PRLOCK just after SGO = 1 (expect 01) */
    uint8_t  crccon0_start;      /* CRCCON0 just after SGO = 1 */
    uint8_t  scancon0_end;       /* SCANCON0 after the wait */
    uint8_t  scanif;             /* PIR0.SCANIF after the wait */
    uint32_t ladr_end;           /* SCANLADR after the wait (expect start + 418 words) */
    uint32_t loops;              /* wait-loop iterations */
} clb_load_diag_t;

/* Set PRLOCKED = 1 (only the first call does anything). */
void CLB_ArbiterLock(void);

/* Disable the CLB, select its clock (CLBCLK value; LFINTOSC is enabled in case it is the source), give the scanner
   top priority, lock the arbiter (once), and scan the 418-word bitstream at program-flash address `start` into
   the CLB. The CLB is left DISABLED: set up PPS/interrupts, then CLBCONbits.CLBEN = 1.
   `diag` may be NULL. Returns true when the scanner finished. */
bool CLB_Load(uint32_t start, uint8_t clbclk, clb_load_diag_t *diag);

#endif
