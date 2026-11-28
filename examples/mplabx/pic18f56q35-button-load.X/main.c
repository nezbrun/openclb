/*
 * pic18f56q35-button-load: SW0 -> CLB -> LED0, CLB loaded by the firmware
 *
 * PIC18F56Q35 Curiosity Nano (EV55P36A), bare metal (no MCC). SW0 (RA6) -> CLB -> LED0 (RC2): the LED is lit while
 * the button is held. The relay is done entirely by the CLB (clb/button.v); the CPU only sets it up and then idles.
 * Explicit load: the firmware loads the bitstream (clb/bitstream.c, anywhere in flash) into the CLB with the NVM scanner.
 */
#include <xc.h>
#include <stdint.h>
#include <stdbool.h>
#include "clb/clb_output_mappings.h"   // start_clb_button, CLB_AUTOLOAD_* (from openclb build --format c)
#include "clb_loader.h"                 // openclb drivers -d PIC18F56Q35

#pragma config FEXTOSC = OFF, RSTOSC = HFINTOSC_64MHZ
#pragma config CLKOUTEN = OFF, PR1WAY = ON, BBEN = OFF, CSWEN = ON, FCMEN = OFF, FCMENP = OFF, FCMENS = OFF
#pragma config MCLRE = EXTMCLR, PWRTS = PWRT_OFF, MVECEN = OFF, IVT1WAY = ON, LPBOREN = OFF, BOREN = ON
#pragma config BORV = VBOR_1P9, PPS1WAY = ON, STVREN = ON, LVP = ON, XINST = OFF
#pragma config WDTCPS = WDTCPS_31, WDTE = OFF, WDTCWS = WDTCWS_7, WDTCCS = SC
#pragma config BBSIZE = BBSIZE_32768
#pragma config WRTB = OFF, WRTC = OFF, WRTD = OFF, WRTSAF = OFF, WRTAPP = OFF, CP = OFF, CPD = OFF
#pragma config ICSPDIS = OFF, SAFLOCK = OFF, SAFSZ = SAFSZ_DIS
#pragma config CPUHALT = OFF, CLBSU = OFF, CLBSA = 0xFF  // no CLB configuration at start-up: main() loads it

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

    // Load the bitstream into the CLB with the NVM scanner (clb_loader.c sets the clock first), then enable it.
    if (!CLB_Load((uint32_t)&start_clb_button, CLBCLK_LFINTOSC, NULL)) {
        // the scanner never finished: blink the LED instead
        RC2PPS = 0x00;
        while (true) { LATCbits.LATC2 ^= 1; for (volatile uint32_t i = 0; i < 200000UL; i++) { } }
    }
    CLBCONbits.CLBEN = 1;

    while (true) {
        // nothing to do: the CLB relays the button to the LED
    }
}
