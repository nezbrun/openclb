/*
 * pic16f13145-button-load: SW0 -> CLB -> LED0, CLB loaded by the firmware
 *
 * PIC16F13145 Curiosity Nano (EV06M52A), bare metal (no MCC). SW0 (RC3) -> CLB -> LED0 (RC2): the LED is lit while the
 * button is held. The relay is done entirely by the CLB (clb/button.v); the CPU only sets it up and then idles.
 * Explicit load: the firmware loads the bitstream (clb/bitstream.c, anywhere in flash) into the CLB with the NVM scanner.
 */
#include <xc.h>
#include <stdint.h>
#include <stdbool.h>
#include "clb/clb_output_mappings.h"   // start_clb_button, CLB_AUTOLOAD_* (from openclb build --format c)
#include "clb16.h"                 // openclb drivers -d PIC16F13145

#pragma config FEXTOSC = OFF, RSTOSC = HFINTOSC_32MHz, CSWEN = ON, FCMEN = OFF
#pragma config MCLRE = EXTMCLR, BOREN = ON, PPS1WAY = OFF, STVREN = ON
#pragma config WDTE = OFF
#pragma config LVP = ON
#pragma config CP = OFF

#define _XTAL_FREQ 32000000UL

#define PPS_IN_SW0   0x13           // CLBIN0PPS value for RC3
#define PPS_OUT_CLB0 0x24           // RxyPPS value for CLBPPSOUT0 on the PIC16F13145

void main(void)
{
    // SW0 = RC3: digital input with the weak pull-up (the button pulls it to GND)
    ANSELCbits.ANSELC3 = 0;
    TRISCbits.TRISC3 = 1;
    WPUCbits.WPUC3 = 1;
    // LED0 = RC2: digital output, lit when low
    ANSELCbits.ANSELC2 = 0;
    LATCbits.LATC2 = 1;
    TRISCbits.TRISC2 = 0;
    // pins <-> CLB
    CLBIN0PPS = PPS_IN_SW0;            // RC3 -> CLBIN0PPS
    RC2PPS = PPS_OUT_CLB0;             // CLBPPSOUT0 -> RC2

    // Load the bitstream with the NVM scanner, select the clock and enable the CLB (clb16.c does all of it)
    if (CLB16_Start(CLB16_ADDR(start_clb_button), CLB16_CLK_LFINTOSC) != CLB16_OK) {
        // the load failed: blink the LED instead
        RC2PPS = 0x00;
        while (true) { LATCbits.LATC2 ^= 1; __delay_ms(100); }
    }

    while (true) {
        // nothing to do: the CLB relays the button to the LED
    }
}
