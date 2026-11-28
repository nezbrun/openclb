/* Shared CLB bitstream loader. See clb_loader.h for the rules it follows. */
#include <xc.h>
#include <stddef.h>
#include "clb_loader.h"

static bool arbiter_locked;

/* PRLOCK unlock is a timed sequence: 0x55, 0xAA, then PRLOCKED must be written immediately. Keep the bit write
   a constant (single BSF). `PRLOCKED = grant ? 1 : 0` compiles to a branch + RMW and breaks the sequence. */
void CLB_ArbiterLock(void)
{
    if (arbiter_locked) return;              /* PR1WAY: one lock per reset; never cleared */
    uint8_t gie = INTCON0bits.GIE;
    INTCON0bits.GIE = 0;
    PRLOCK = 0x55;
    PRLOCK = 0xAA;
    PRLOCKbits.PRLOCKED = 1;
    INTCON0bits.GIE = gie;
    arbiter_locked = true;
}

bool CLB_Load(uint32_t start, uint8_t clbclk, clb_load_diag_t *diag)
{
    uint32_t end = start + (CLB_BITSTREAM_WORDS - 1UL) * 2UL, guard = 0;

    /* "the CLB must be configured and initialized before the scanner is initialized" (13.9): clock first */
    CLBCONbits.CLBEN = 0;
    OSCENbits.LFOEN = 1;
    CLBCLK = clbclk;

    /* "Both EN and GO bits in the CRCCON0 register must be enabled to use the scanner." The scanner must beat the
       CPU in the arbiter (all priorities default to 7; MAIN wins ties). Ignored if already locked. */
    SCANPR = 0;
    CLB_ArbiterLock();

    CRCCON0bits.CRCEN = 1;
    SCANCON0bits.MREG = 0;                   /* program flash, not data EEPROM */
    SCANHADRU = (uint8_t)(end >> 16);   SCANHADRH = (uint8_t)(end >> 8);   SCANHADRL = (uint8_t)end;
    SCANLADRU = (uint8_t)(start >> 16); SCANLADRH = (uint8_t)(start >> 8); SCANLADRL = (uint8_t)start;
    PIR0bits.SCANIF = 0;

    CRCCON0bits.CRCGO = 1;
    SCANCON0bits.SCANEN = 1;
    SCANCON0bits.DPS = 1;                    /* scanner -> CLB */
    SCANCON0bits.SGO = 1;
    uint8_t s0 = SCANCON0, pl = PRLOCK, cc = CRCCON0;
    while (SCANCON0bits.SGO) { if (++guard > 1000000UL) break; }
    bool finished = (SCANCON0bits.SGO == 0);

    if (diag != NULL) {
        diag->scancon0_start = s0;
        diag->prlock_start = pl;
        diag->crccon0_start = cc;
        diag->scancon0_end = SCANCON0;
        diag->scanif = PIR0bits.SCANIF;
        diag->ladr_end = ((uint32_t)SCANLADRU << 16) | ((uint16_t)SCANLADRH << 8) | SCANLADRL;
        diag->loops = guard;
    }

    CRCCON0bits.CRCGO = 0;
    SCANCON0bits.DPS = 0;
    SCANCON0bits.SGO = 0;
    SCANCON0bits.SCANEN = 0;
    CRCCON0bits.CRCEN = 0;
    return finished;
}
