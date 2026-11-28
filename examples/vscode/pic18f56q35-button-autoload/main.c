/*
 * pic18f56q35-button-autoload: SW0 -> CLB -> LED0, CLB configured by the chip at start-up
 *
 * PIC18F56Q35 Curiosity Nano (EV55P36A), bare metal (no MCC). SW0 (RA6) -> CLB -> LED0 (RC2): the LED is lit while
 * the button is held. The relay is done entirely by the CLB (clb/button.v); the CPU only sets it up and then idles.
 * Autoload: the chip loads the CLB by itself at reset, from 0xFB00 (CLBSU = ON, CLBSA = 0xFB); the firmware never loads it.
 * The bitstream is placed there by `openclb build --format c --autoload 0xFB00` (__at() in clb/bitstream.c).
 */
#include <xc.h>
#include <stdint.h>
#include <stdbool.h>
#include "clb/clb_output_mappings.h"   // start_clb_button, CLB_AUTOLOAD_* (from openclb build --format c)

#pragma config FEXTOSC = OFF, RSTOSC = HFINTOSC_64MHZ
#pragma config CLKOUTEN = OFF, PR1WAY = ON, BBEN = OFF, CSWEN = ON, FCMEN = OFF, FCMENP = OFF, FCMENS = OFF
#pragma config MCLRE = EXTMCLR, PWRTS = PWRT_OFF, MVECEN = OFF, IVT1WAY = ON, LPBOREN = OFF, BOREN = ON
#pragma config BORV = VBOR_1P9, PPS1WAY = ON, STVREN = ON, LVP = ON, XINST = OFF
#pragma config WDTCPS = WDTCPS_31, WDTE = OFF, WDTCWS = WDTCWS_7, WDTCCS = SC
#pragma config BBSIZE = BBSIZE_32768
#pragma config WRTB = OFF, WRTC = OFF, WRTD = OFF, WRTSAF = OFF, WRTAPP = OFF, CP = OFF, CPD = OFF
#pragma config ICSPDIS = OFF, SAFLOCK = OFF, SAFSZ = SAFSZ_DIS
#pragma config CPUHALT = OFF, CLBSU = ON, CLBSA = 0xFB  // load the CLB from 0xFB00 at reset, then run
#if CLB_AUTOLOAD_ADDR != 0xFB00
#error clb/bitstream.c was built for another --autoload address: update CLBSA above
#endif

#define CLBCLK_LFINTOSC 0xA0           // CLB clock = LFINTOSC (31 kHz), divider /1

void main(void)
{
    // SW0 = RA6: digital input with the weak pull-up (the button pulls it to GND)
    ANSELAbits.ANSELA6 = 0;
    TRISAbits.TRISA6 = 1;
    WPUAbits.WPUA6 = 1;
    // LED0 = RC2: digital output, lit when low
    ANSELCbits.ANSELC2 = 0;
    LATCbits.LATC2 = 1;
    TRISCbits.TRISC2 = 0;
    // pins <-> CLB (before any PPS lock; PPS1WAY = ON allows one lock per reset, and this firmware never locks)
    CLBIN0PPS = 0x06;                  // RA6 -> CLBIN0PPS
    RC2PPS = 0x2E;                     // CLBOUTL0 -> RC2

    // The chip has already loaded the bitstream into the CLB at reset (CLBSU = ON, CLBSA). Clock it and enable it.
    OSCENbits.LFOEN = 1;
    CLBCONbits.CLBEN = 0;
    CLBCLK = CLBCLK_LFINTOSC;
    CLBCONbits.CLBEN = 1;

    while (true) {
        // nothing to do: the CLB relays the button to the LED
    }
}
