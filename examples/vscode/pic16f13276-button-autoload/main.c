/*
 * pic16f13276-button-autoload: SW0 -> CLB -> LED0, CLB configured by the chip at start-up
 *
 * PIC16F13276 Curiosity Nano (EV18Z11A), bare metal (no MCC). SW0 (RE1) -> CLB -> LED0 (RC2): the LED is lit while the
 * button is held. The relay is done entirely by the CLB (clb/button.v); the CPU only sets it up and then idles.
 * Autoload: the chip loads the CLB by itself at reset, from 0x3F00 (CLBSU = ON, CLBSA = 0x3F); the firmware never loads it.
 * The bitstream is placed there by `openclb build --format c --autoload 0x3F00` (__at() in clb/bitstream.c).
 */
#include <xc.h>
#include <stdint.h>
#include <stdbool.h>
#include "clb/clb_output_mappings.h"   // start_clb_button, CLB_AUTOLOAD_* (from openclb build --format c)

#pragma config FEXTOSC = OFF, RSTOSC = HFINTOSC_32MHz, CSWEN = ON, FCMEN = OFF
#pragma config MCLRE = EXTMCLR, BOREN = ON, PPS1WAY = OFF, STVREN = ON
#pragma config WDTE = OFF
#pragma config LVP = ON
#pragma config CP = OFF
#pragma config ICSPDIS = OFF          // never disable ICSP
#pragma config CLBSU = ON, CPUHALT = OFF, CLBSA = 0x3F  // load the CLB from 0x3F00 at reset, then run
#if CLB_AUTOLOAD_ADDR != 0x3F00
#error clb/bitstream.c was built for another --autoload address: update CLBSA above
#endif

#define _XTAL_FREQ 32000000UL

#define PPS_IN_SW0   0x21           // CLBIN0PPS value for RE1
#define PPS_OUT_CLB0 0x36           // RxyPPS value for CLBPPSOUT0 on the PIC16F13276

void main(void)
{
    // SW0 = RE1: digital input with the weak pull-up (the button pulls it to GND)
    ANSELEbits.ANSELE1 = 0;
    TRISEbits.TRISE1 = 1;
    WPUEbits.WPUE1 = 1;
    // LED0 = RC2: digital output, lit when low
    ANSELCbits.ANSELC2 = 0;
    LATCbits.LATC2 = 1;
    TRISCbits.TRISC2 = 0;
    // pins <-> CLB
    CLBIN0PPS = PPS_IN_SW0;            // RE1 -> CLBIN0PPS
    RC2PPS = PPS_OUT_CLB0;             // CLBPPSOUT0 -> RC2

    // The chip has already loaded the bitstream into the CLB at reset (CLBSU = ON, CLBSA). Clock it and enable it.
    OSCENbits.LFOEN = 1;
    CLBCONbits.EN = 0;
    CLBCLK = 7;                        // LFINTOSC (31 kHz)
    CLBCONbits.EN = 1;

    while (true) {
        // nothing to do: the CLB relays the button to the LED
    }
}
