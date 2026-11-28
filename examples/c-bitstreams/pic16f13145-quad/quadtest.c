/*
 * CLB_TEST 8 (PIC16F13145): quadrature decoder, the first real application of the CLB (clb-quad/quad.v).
 *
 *   A = RC0 -> CLBIN0PPS, B = RC1 -> CLBIN1PPS (encoder inputs; the Digital Discovery plays the encoder)
 *   UP   = CLBPPSOUT0 -> RB4 -> Timer1 clock (T1CKIPPS = RB4), 16 bits + overflow count = 32 bits
 *   DOWN = CLBPPSOUT1 -> RB5 -> Timer0 clock (T0CKIPPS = RB5), 16 bits + overflow count = 32 bits
 *   ERR  = CLBPPSOUT2 -> RB6 -> Timer2 clock (T2INPPS = RB6, T2CLKCON CS = pin), 8 bits + overflow count
 *   (an interrupt-on-change count lost errors at speed: its flag merges errors that come before the ISR runs)
 *   position = UP - DOWN
 * The pins read back their own PPS output, so no wiring is needed between the CLB outputs and the timers.
 * CLB clock: FOSC 32 MHz with the bitstream's divider /2 = 16 MHz, so each step pulse is 62.5 ns wide.
 *
 * UART (115200, RX RC5 = the debugger's CDC TX): 'R' resets the counts (answer "RESET"), 'P' prints
 * "UP=<n> DN=<n> ERR=<n> POS=<n> AB=<a><b>". Host side: clb-re/tools/host/quad_test.py.
 * Never drive RC5 from outside: it is the UART receive line, driven by the debugger.
 */
#include <xc.h>
#include <stdint.h>
#include "../clb_test_config.h"
#include "../clb16/clb16.h"
#include "../clb16/dbg16.h"

#if CLB_TEST == 8
#include "gen/clb_output_mappings.h"             // declares start_clb_quad (gen/bitstream.c, openclb --format c)

static volatile uint16_t up_ovf, dn_ovf, er_ovf;

void __interrupt() isr(void)
{
    if (PIR1bits.TMR1IF) { PIR1bits.TMR1IF = 0; up_ovf++; }
    if (PIR0bits.TMR0IF) { PIR0bits.TMR0IF = 0; dn_ovf++; }
    if (PIR2bits.TMR2IF) { PIR2bits.TMR2IF = 0; er_ovf++; }
}

static void pins_init(void)
{
    ANSELA = 0; ANSELB = 0; ANSELC = 0;
    LATCbits.LATC2 = 1; TRISCbits.TRISC2 = 0;            // LED0 off
    TRISCbits.TRISC0 = 1; TRISCbits.TRISC1 = 1;          // A, B inputs
    CLBIN0PPS = CLB16_PPS_IN('C', 0);
    CLBIN1PPS = CLB16_PPS_IN('C', 1);
    LATB &= 0x8Fu; TRISB &= 0x8Fu;                       // RB4..6 outputs
    RB4PPS = CLB16_PPS_OUT(0); RB5PPS = CLB16_PPS_OUT(1); RB6PPS = CLB16_PPS_OUT(2);
    SLRCONB &= 0x8Fu;                                    // full-speed edges for the 62.5 ns pulses
    ODCONB &= 0x8Fu;                                     // push-pull (registers survive the MCLR after programming)
    TRISCbits.TRISC5 = 1;                                // UART1 receive on RC5 (the debugger's CDC TX)
    RX1PPS = CLB16_PPS_IN('C', 5);
    RC1STAbits.CREN = 1;
}

static void timers_init(void)
{
    // Timer1: clock = T1CKIPPS pin (RB4 = UP), not synchronized, 16-bit reads, 1:1; gate off
    T1CON = 0; T1GCON = 0; T1GATE = 0;
    T1CKIPPS = CLB16_PPS_IN('B', 4);
    T1CLK = 0x00;
    TMR1H = 0; TMR1L = 0;
    T1CON = 0x07;                                        // nSYNC, RD16, ON
    // Timer0: clock = T0CKIPPS pin (RB5 = DOWN), asynchronous, 1:1, 16-bit
    T0CON0 = 0;
    T0CKIPPS = CLB16_PPS_IN('B', 5);
    T0CON1 = 0x10;                                       // CS = T0CKIPPS, ASYNC, prescaler 1:1
    TMR0H = 0; TMR0L = 0;
    T0CON0 = 0x90;                                       // EN, MD16
    // Timer2: clock = T2INPPS pin (RB6 = ERR), free running (MODE 0, software gate), period 256, 1:1, not synchronized
    T2CON = 0; T2HLT = 0x00; T2RST = 0;
    T2INPPS = CLB16_PPS_IN('B', 6);
    T2CLKCON = 0x00;
    T2PR = 0xFF; TMR2 = 0;
    T2CON = 0x80;                                        // ON, prescaler 1:1, postscaler 1:1
    PIR1bits.TMR1IF = 0; PIR0bits.TMR0IF = 0; PIR2bits.TMR2IF = 0;
    PIE1bits.TMR1IE = 1; PIE0bits.TMR0IE = 1; PIE2bits.TMR2IE = 1;
    INTCONbits.PEIE = 1; INTCONbits.GIE = 1;
}

static void reset_counts(void)
{
    INTCONbits.GIE = 0;
    T1CONbits.ON = 0; TMR1H = 0; TMR1L = 0; T1CONbits.ON = 1;
    T0CON0bits.EN = 0; TMR0H = 0; TMR0L = 0; T0CON0bits.EN = 1;
    T2CONbits.ON = 0; TMR2 = 0; T2CONbits.ON = 1;
    PIR1bits.TMR1IF = 0; PIR0bits.TMR0IF = 0; PIR2bits.TMR2IF = 0;
    up_ovf = 0; dn_ovf = 0; er_ovf = 0;
    INTCONbits.GIE = 1;
}

static uint32_t read_up(void)                            // Timer1 + overflows, consistent
{
    uint16_t o, t;
    do {
        o = up_ovf;
        uint8_t l = TMR1L;                               // RD16: reading TMR1L latches TMR1H
        t = ((uint16_t)TMR1H << 8) | l;
    } while (o != up_ovf || PIR1bits.TMR1IF);
    return ((uint32_t)o << 16) | t;
}

static uint32_t read_dn(void)                            // Timer0 + overflows, consistent
{
    uint16_t o, t;
    do {
        o = dn_ovf;
        uint8_t l = TMR0L;                               // 16-bit mode: reading TMR0L latches TMR0H
        t = ((uint16_t)TMR0H << 8) | l;
    } while (o != dn_ovf || PIR0bits.TMR0IF);
    return ((uint32_t)o << 16) | t;
}

static uint32_t read_er(void)   // Timer2 + matches: TMR2IF is set when TMR2 reaches T2PR = 255 (it wraps on the next count),
                                // so after N errors the match count is (N + 1) / 256 and N = 256 * (matches - (TMR2 == 255)) + TMR2
{
    uint16_t o;
    uint8_t t;
    do {
        o = er_ovf;
        t = TMR2;
    } while (o != er_ovf || PIR2bits.TMR2IF);
    if (t == 0xFFu) o--;
    return ((uint32_t)o << 8) + t;
}

static uint8_t rx(void)
{
    for (;;) {
        if (RC1STAbits.OERR) { RC1STAbits.CREN = 0; RC1STAbits.CREN = 1; }
        if (PIR4bits.RC1IF) return RC1REG;
    }
}

void quadtest_main(void)
{
    pins_init();
    uint8_t st = CLB16_Start(CLB16_ADDR(start_clb_quad), CLB16_CLK_FOSC);   // FOSC 32 MHz, divider /2 in the bitstream
    __delay_us(10);
    timers_init();
    reset_counts();
    dbg_puts("\r\nQUAD READY LOAD="); dbg_hex4(st); dbg_puts("\r\n");
    for (;;) {
        uint8_t c = rx();
        if (c == 'R') {
            reset_counts();
            dbg_puts("RESET\r\n");
        } else if (c == 'P') {
            uint32_t u = read_up(), d = read_dn();
            uint32_t e = read_er();
            int32_t pos = (int32_t)(u - d);
            dbg_puts("UP="); dbg_dec(u);
            dbg_puts(" DN="); dbg_dec(d);
            dbg_puts(" ERR="); dbg_dec(e);
            dbg_puts(" POS=");
            if (pos < 0) { dbg_putc('-'); dbg_dec((uint32_t)(-pos)); } else dbg_dec((uint32_t)pos);
            dbg_puts(" AB="); dbg_putc(PORTCbits.RC0 ? '1' : '0'); dbg_putc(PORTCbits.RC1 ? '1' : '0');
            dbg_puts("\r\n");
        } else if (c >= ' ') {
            dbg_puts("QUAD READY\r\n");
        }
    }
}
#else
typedef int quadtest_unused_t;           // keep the translation unit non-empty
#endif
