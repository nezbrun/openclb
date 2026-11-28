/*
 * On-chip loopback test of the CLB BMC transmitter (see bmc_loopback.h, clb_bmc_tx.v).
 *
 * Per frame:
 *   1. The GoodCRC frame (goodcrc_frames.h, copied from 18f26q71-001-pd PdTxFrames.h: 150 bits, MSb first; the
 *      last cell there is SPI padding, so 149 bits are sent) is packed into CLB words (H, L byte pairs):
 *      L = 8 data bits (bit 0 first), H[2:0] = bits-1, H[5] = FIRST, H[6] = TOGGLE, H[7] = LAST.
 *   2. DMA1 is armed: RAM words 1..n-1 -> CLBSWINL then CLBSWINH (2 bytes per trigger, destination decremented
 *      from 0xC2 to 0xC1), triggered by CLB0 (CLB_IRQ0 = a pulse per word taken). The CPU writes word 0 itself
 *      (L, then H), which starts the frame.
 *
 * Write order matters (found on hardware, loopback run 1): a CLBSWINH write reaches the CLB at once. It is NOT
 * held until the CLBSWINL write, despite the vendor driver comment. TOGGLE (the "new word" handshake) is in H,
 * so H must be written last, or the CLB can latch the new H with the old L.
 *   3. bmc_sample.S records CLBOUTL (line, TXEN) every ~0.375 us; Timer1 measures the period.
 *   4. A report with the edges goes to UART2.
 * Pins: BMC line on RD0, TXEN on RD1 (for clb-re/tools/host/bmc_scope.py with an Analog Discovery 2); LED off.
 *
 * Arbiter: PR1WAY = ON allows one PRLOCKED set/clear cycle per reset. The scanner (bitstream load) and DMA1 both
 * need PRLOCKED = 1, so both priorities are set first, then the lock is set once and left set.
 */
#include <xc.h>
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include "bmc_loopback.h"
#include "goodcrc_frames.h"
#include "../clb-common/clb_loader.h"
#include "../clb-common/dbg_uart.h"
#include "../clb-common/clb_test_config.h"

#if CLB_TEST == 2                            /* compiled only when this test is selected */

#include "gen/clb_output_mappings.h"              /* declares start_clb_bmc (gen/bitstream.c, openclb --format c) */
#define BMC_NSAMPLES 1536U
#define BMC_FRAME_BITS (PTE_GOODCRC_BITS - 1U)     /* drop the SPI padding cell */
#define BMC_MAX_WORDS ((BMC_FRAME_BITS + 7U) / 8U)

extern void BMC_Sample(void);
uint8_t bmc_samples[BMC_NSAMPLES];                /* written by bmc_sample.S */

static uint8_t txbuf[2U * BMC_MAX_WORDS];         /* L, H per word (H, with TOGGLE, is written last) */
static uint8_t tog;                               /* firmware side of the TOGGLE handshake */
static uint8_t msg_id;
static uint16_t frame_no;
static bool loaded;

void BMC_LoopbackInit(void)
{
    DBG_Init();
    DBG_Puts("\r\n==== CLB BMC TX loopback ====\r\n");

    DMA1PR = 1;                                   /* DMA1 above the CPU; must precede the (one-time) arbiter lock */
    loaded = CLB_Load((uint32_t)&start_clb_bmc, 0x83, NULL);   /* CLBCLK = FOSC / 8 = 8 MHz */

    PIR1bits.CLB0IF = 0; PIE1bits.CLB0IE = 0;     /* CLB_IRQ0 triggers DMA1 only */
    /* BMC line (CLBOUTL0) on RD0 and TXEN (CLBOUTL1) on RD1, for a scope (Analog Discovery 2: CH1 = RD0, CH2 = RD1,
       trigger on TXEN rising). SLRCOND stays as MCC sets it (slew-rate limited): USB PD wants slow edges. The LED
       (RC2, active low) no longer carries the line, and is switched off. */
    RD0PPS = 0x2E; RD1PPS = 0x2F;
    TRISDbits.TRISD0 = 0; TRISDbits.TRISD1 = 0;
    RC2PPS = 0x00; LATCbits.LATC2 = 1;

    /* Timer1: FOSC/4 = 16 MHz, 16-bit reads, to time the sampler */
    /* Set every Timer1 register: T1CLK/T1GCON/T1GATE keep their values over an MCLR reset (programming), and the
       edge test leaves the gate enabled in single-pulse mode, which stopped this timer (ticks = 0). */
    T1CON = 0x00;
    T1GCON = 0x00;
    T1GATE = 0x00;
    T1CLK = 0x01;
    TMR1H = 0; TMR1L = 0;
    T1CON = 0x03;                                 /* ON, RD16 */

    CLBCONbits.CLBEN = 1;
    DBG_Puts(loaded ? "bitstream loaded at " : "BITSTREAM LOAD TIMEOUT at ");
    DBG_Hex((uint32_t)&start_clb_bmc, 6);
    DBG_Puts("\r\n");
}

static uint8_t build_words(uint8_t id)
{
    const uint8_t *src = _aau8PdTxGoodCrc[id];
    uint8_t n = 0;
    for (uint16_t i = 0; i < BMC_FRAME_BITS; i += 8U) {
        uint8_t lo = 0, cnt = 0;
        for (uint8_t k = 0; k < 8U && (i + k) < BMC_FRAME_BITS; k++) {
            uint16_t b = i + k;
            if ((src[b >> 3] >> (7U - (b & 7U))) & 1U) lo |= (uint8_t)(1U << k);
            cnt++;
        }
        tog ^= 1U;
        uint8_t h = (uint8_t)((cnt - 1U) | (tog << 6));
        if (i == 0U) h |= 0x20U;                          /* FIRST */
        if (i + 8U >= BMC_FRAME_BITS) h |= 0x80U;         /* LAST */
        txbuf[2U * n] = lo;
        txbuf[2U * n + 1U] = h;
        n++;
    }
    return n;
}

void BMC_LoopbackRun(void)
{
    if (!loaded) return;
    uint8_t nwords = build_words(msg_id);

    /* DMA1: words 1..n-1 -> CLBSWINL, then CLBSWINH; 2 bytes per CLB0 trigger; stops at the end of the source */
    DMASELECT = 0;
    DMAnCON0 = 0;
    DMAnCON1 = 0x83;                              /* DMODE decrement, SMR GPR, SMODE increment, SSTP */
    uint16_t sa = (uint16_t)&txbuf[2];
    DMAnSSAU = 0; DMAnSSAH = (uint8_t)(sa >> 8); DMAnSSAL = (uint8_t)sa;
    uint16_t ssz = 2U * (uint16_t)(nwords - 1U);
    DMAnSSZH = (uint8_t)(ssz >> 8); DMAnSSZL = (uint8_t)ssz;
    DMAnDSAH = 0x00; DMAnDSAL = 0xC2;             /* CLBSWINL, then (decrement) CLBSWINH at 0xC1 */
    DMAnDSZH = 0; DMAnDSZL = 2;
    DMAnSIRQ = 0x0C;                              /* CLB0 interrupt (vector 0x0C) */
    DMAnAIRQ = 0;
    PIR3bits.DMA1SCNTIF = 0; PIR3bits.DMA1ORIF = 0; PIR3bits.DMA1DCNTIF = 0;
    DMAnCON0 = 0xC0;                              /* EN, SIRQEN */

    /* word 0 starts the frame (L first, H with TOGGLE last), then sample */
    CLBSWINL = txbuf[0];
    CLBSWINH = txbuf[1];
    uint16_t t0 = TMR1;
    BMC_Sample();
    uint16_t t1 = TMR1;

    uint8_t or = PIR3bits.DMA1ORIF, sc = PIR3bits.DMA1SCNTIF, sw = CLBSWOUTL;
    DMASELECT = 0; DMAnCON0 = 0;

    /* report */
    DBG_Puts("BMC frame="); DBG_Hex(frame_no, 4);
    DBG_Puts(" id="); DBG_Hex(msg_id, 1);
    DBG_Puts(" bits="); DBG_Hex(BMC_FRAME_BITS, 4);
    DBG_Puts(" words="); DBG_Hex(nwords, 2);
    DBG_Puts(" samples="); DBG_Hex(BMC_NSAMPLES, 4);
    DBG_Puts(" ticks="); DBG_Hex((uint16_t)(t1 - t0), 4);
    DBG_Puts(" dma_done="); DBG_Hex(sc, 1);
    DBG_Puts(" dma_overrun="); DBG_Hex(or, 1);
    DBG_Puts(" swout="); DBG_Hex(sw, 2);
    DBG_Puts("\r\nE:");
    uint8_t prev = 0xFF;
    for (uint16_t i = 0; i < BMC_NSAMPLES; i++) {
        uint8_t v = bmc_samples[i] & 3U;
        if (v != prev) { DBG_PutC(' '); DBG_Hex(i, 3); DBG_PutC(':'); DBG_Hex(v, 1); prev = v; }
    }
    DBG_Puts("\r\nEND\r\n");

    frame_no++;
    msg_id = (uint8_t)((msg_id + 1U) & 7U);
}

#else
typedef int bmc_loopback_not_selected_t;
#endif
