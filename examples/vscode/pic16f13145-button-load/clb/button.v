// PIC16F13145 Curiosity Nano: SW0 (RC3, via CLBIN0PPS) -> CLB -> LED0 (RC2, via CLBPPSOUT0)
// Both are active low, so the LED is lit while SW0 is held. The input is synchronised to the CLB clock.
module main(CLK, CLBIN0PPS_sync, PPS_OUT0);
    input  CLK, CLBIN0PPS_sync;
    output PPS_OUT0;
    assign PPS_OUT0 = CLBIN0PPS_sync;
endmodule
