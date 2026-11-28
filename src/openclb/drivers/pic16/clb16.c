// clb16: PIC16F131xx CLB driver. See clb16.h for the rules it follows and how to use it.
#include <xc.h>
#include "clb16.h"

static uint32_t swin;                    // last value written to CLBSWIN

uint8_t CLB16_Load(uint16_t wordAddr)
{
    uint16_t end = wordAddr + CLB16_BITSTREAM_WORDS - 1u;
    uint16_t guard = 0;

    CLBCONbits.EN = 0;                   // CLB off while loading; CLBCLK must already be set
    CRCCON0bits.CRCEN = 1;               // datasheet 19.9: the scanner needs CRC EN and GO,
    CRCCON0bits.CRCGO = 1;               // otherwise it aborts at once and nothing is loaded
    SCANLADRH = (uint8_t)(wordAddr >> 8);
    SCANLADRL = (uint8_t)wordAddr;
    SCANHADRH = (uint8_t)(end >> 8);
    SCANHADRL = (uint8_t)end;
    PIR1bits.SCANIF = 0;

    SCANCON0bits.EN = 1;
    SCANDPSbits.DPS = 1;                 // scanner data -> CLB configuration
    SCANCON0bits.MD = 0;                 // concurrent mode
    SCANCON0bits.SGO = 1;
    while (SCANCON0bits.SGO) {
        if (++guard == 0) break;         // ~65k polls: far longer than 102 words need
    }
    uint8_t result = CLB16_OK;
    if (SCANCON0bits.SGO) result |= CLB16_LOAD_STALL;
    if (SCANCON0bits.DABORT) result |= CLB16_LOAD_ABORT;

    SCANDPSbits.DPS = 0;
    SCANCON0bits.SGO = 0;
    SCANCON0bits.EN = 0;
    CRCCON0bits.CRCGO = 0;
    CRCCON0bits.CRCEN = 0;
    return result;
}

static void oscillator_on(uint8_t clk)
{
    switch (clk) {
        case CLB16_CLK_HFINTOSC:      OSCENbits.HFOEN = 1; break;
        case CLB16_CLK_LFINTOSC:      OSCENbits.LFOEN = 1; break;
        case CLB16_CLK_MFINTOSC_500K:
        case CLB16_CLK_MFINTOSC_32K:  OSCENbits.MFOEN = 1; break;
        case CLB16_CLK_EXTOSC:        OSCENbits.EXTOEN = 1; break;
        case CLB16_CLK_ADCRC:         OSCENbits.ADOEN = 1; break;
        default: break;                  // pins, FOSC and timers need nothing here
    }
}

uint8_t CLB16_Start(uint16_t wordAddr, uint8_t clk)
{
    CLBCON = 0;
    oscillator_on(clk);
    CLBCLK = clk;                        // before loading
    uint8_t result = CLB16_Load(wordAddr);
#if !CLB16_PIC16F132XX
    CLBPPSCON1 = 0; CLBPPSCON2 = 0; CLBPPSCON3 = 0; CLBPPSCON4 = 0;   // output enables from TRIS
#endif
    PIR7 &= 0xF0u;                       // CLB1IF0..3
    swin = ((uint32_t)CLBSWINU << 24) | ((uint32_t)CLBSWINH << 16) | ((uint16_t)CLBSWINM << 8) | CLBSWINL;
    if (result == CLB16_OK) CLBCONbits.EN = 1;
    return result;
}

void CLB16_SetClock(uint8_t clk)
{
    uint8_t en = CLBCONbits.EN;
    oscillator_on(clk);
    CLBCONbits.EN = 0;
    CLBCLK = clk;
    CLBCONbits.EN = en;
}

void CLB16_Enable(void)  { CLBCONbits.EN = 1; }
void CLB16_Disable(void) { CLBCONbits.EN = 0; }

#if CLB16_PIC16F132XX
uint16_t CLB16_SwoutRead(void)
{
    CLBCONbits.RDHOLD = 1;               // capture the BLE outputs so H and L belong together
    uint16_t v = ((uint16_t)CLBSWOUTH << 8) | CLBSWOUTL;
    CLBCONbits.RDHOLD = 0;
    return v;
}

uint8_t CLB16_DebugRead(uint8_t ble)
{
    CLBDEBUG0 = (uint8_t)(ble & 31u);
    NOP(); NOP();
    return CLBCONbits.DB0STAT ? 1u : 0u;
}
#else
void CLB16_SetOutputEnable(uint8_t out, uint8_t oesel)
{
    // CLBPPSCON1 = OESEL1:OESEL0 ... CLBPPSCON4 = OESEL7:OESEL6 (CLBPPSCON1 is at the highest address)
    volatile uint8_t *reg;
    switch (out >> 1) {
        case 0:  reg = &CLBPPSCON1; break;
        case 1:  reg = &CLBPPSCON2; break;
        case 2:  reg = &CLBPPSCON3; break;
        default: reg = &CLBPPSCON4; break;
    }
    if (out & 1u) *reg = (uint8_t)((*reg & 0x0Fu) | (uint8_t)(oesel << 4));
    else          *reg = (uint8_t)((*reg & 0xF0u) | (oesel & 0x0Fu));
}
#endif

bool CLB16_SwinBusy(void) { return CLBCONbits.BUSY != 0; }

uint8_t CLB16_SwinWait(void)
{
    for (uint32_t n = 0; CLBCONbits.BUSY; n++) {
        if (n >= CLB16_SWIN_POLLS) return CLB16_SWIN_TIMEOUT;
    }
    return CLB16_OK;
}

void CLB16_SwinWriteNoWait(uint32_t value)
{
    swin = value;
    CLBSWINU = (uint8_t)(value >> 24);
    CLBSWINH = (uint8_t)(value >> 16);
    CLBSWINM = (uint8_t)(value >> 8);
    CLBSWINL = (uint8_t)value;           // latches all four
}

uint8_t CLB16_SwinWrite32(uint32_t value)
{
    uint8_t r = CLB16_SwinWait();
    CLB16_SwinWriteNoWait(value);
    return r;
}

uint8_t CLB16_SwinWriteL(uint8_t value)
{
    uint8_t r = CLB16_SwinWait();
    swin = (swin & 0xFFFFFF00ul) | value;
    CLBSWINL = value;                    // U, H, M registers still hold their last values
    return r;
}

uint8_t CLB16_SwinSet(uint8_t bit, bool on)
{
    uint32_t m = 1ul << (bit & 31u);
    return CLB16_SwinWrite32(on ? (swin | m) : (swin & ~m));
}

uint32_t CLB16_SwinValue(void) { return swin; }
