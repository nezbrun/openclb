// PIC18F56Q35 Curiosity Nano: SW0 (RA6, via CLBIN0PPS) -> CLB -> LED0 (RC2, via CLBOUTL0)
// Both are active low, so the LED is lit while SW0 is held. The input is synchronised to the CLB clock.
module main(CLK, CLBIN0PPS_sync, CLBOUTL0_async);
    input  CLK, CLBIN0PPS_sync;
    output CLBOUTL0_async;
    assign CLBOUTL0_async = CLBIN0PPS_sync;
endmodule
