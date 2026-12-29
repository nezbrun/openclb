// PIC16F13246: the CLB runs while the CPU sleeps. Timer2, on LFINTOSC, is the CLB clock and also triggers one ADC
// conversion per period; the CPU wakes only when the result is above a threshold.
//
//   RA2  toggles between driven low and released (CLB PPS_OE0, through TRISA2PPS)
//   RC0  the same as open drain (CLB PPS_OUT0): the way to do it on a pin without a TRISxyPPS register
//   RC1  analog input; above half of VDD wakes the CPU
//   RA4  pulses high for 1 ms at each wake
//
// Files: gen/bitstream.c, clb16.c and clb16.h (openclb drivers -d PIC16F13246).
#include <xc.h>
#include <stdint.h>
#include "gen/clb_output_mappings.h"
#include "clb16.h"

#pragma config FEXTOSC = OFF, RSTOSC = HFINTOSC_32MHz
#pragma config WDTE = OFF

#define _XTAL_FREQ     32000000UL
#define TMR2_PERIOD    86u        // LFINTOSC 31 kHz / 16 / 87 = about 45 ms
#define ADC_RC1        0x11u      // ADPCH
#define WAKE_ABOVE     512u       // of 1023

void main(void)
{
    ANSELA = 0; ANSELC = 0;
    LATA = 0;   LATC = 0;
    TRISA = 0x04;                 // RA2 stays an input: the CLB sets its direction
    TRISC = 0x02;                 // RC1 input, RC0 output (open drain)
    ANSELCbits.ANSC1 = 1;

    // CLB: clock = Timer2 (set before loading), then load
    OSCENbits.LFOEN = 1;
    if (CLB16_Start(CLB16_ADDR(start_clb_sleep), CLB16_CLK_TMR2) != CLB16_OK) {
        while (1) { }
    }
    CLB16_TRISA2PPS = CLB_PPS_OE0_TRISPPS;    // (the pack header has no TRISA2PPS, see clb16.h)
    ODCONCbits.ODCC0 = 1;
    RC0PPS = CLB_PPS_OUT0_RXYPPS;

    T2CLKCON = 0x04;              // LFINTOSC
    T2HLT = 0;                    // free running, not synchronised to FOSC: it counts in Sleep
    T2PR = TMR2_PERIOD;
    T2CONbits.CKPS = 4;           // 1:16

    ADCON0bits.CS = 1;            // ADCRC: runs in Sleep
    ADCON0bits.FM = 1;            // right justified
    ADPCH = ADC_RC1;
    ADACQ = 8;
    ADSTPT = 0;
    ADCON2 = 0;                   // basic mode
    ADCON3bits.CALC = 1;          // ADERR = ADRES - ADSTPT
    ADCON3bits.TMD = 6;           // ADTIF when ADERR > ADUTH
    ADUTH = WAKE_ABOVE;
    ADACT = 0x04;                 // trigger: Timer2
    ADCON0bits.ON = 1;

    T2CONbits.ON = 1;

    PIR6bits.ADTIF = 0;
    PIE6bits.ADTIE = 1;
    INTCONbits.PEIE = 1;          // GIE stays 0: wake only, no interrupt handler
    while (1) {
        if (!PIR6bits.ADTIF) {
            SLEEP();
            NOP();
        }
        if (PIR6bits.ADTIF) {
            PIR6bits.ADTIF = 0;
            LATAbits.LATA4 = 1;
            __delay_ms(1);
            LATAbits.LATA4 = 0;
        }
    }
}
