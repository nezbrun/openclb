// CLB hardware test for the offline flow (clb-re/frontend/synth.mjs). Not built by the vendor tool.
//
// CLB clock = LFINTOSC (~31 kHz), no prescaler (CLBCLK = 0xA0, set in clb_hwtest.c).
//   LED (RC2 <- CLBOUTL0)      : counter bit 14 -> ~1 Hz blink   (2^15 / 31 kHz ~ 1.06 s period)
//   while SW0 (RA6 -> CLBIN0)  : counter bit 11 -> ~8 Hz blink   (SW0 is active low)
//   CLBSWOUTL (debugger watch) : counter bits 15..8
// Exercises: 16 BLEs incl. carry routing, an input slot with sync mode, a pin output, 8 software outputs.
module main(CLK, CLBIN0PPS_sync, CLBOUTL0_async,
            CLBSWOUTL0_sync, CLBSWOUTL1_sync, CLBSWOUTL2_sync, CLBSWOUTL3_sync,
            CLBSWOUTL4_sync, CLBSWOUTL5_sync, CLBSWOUTL6_sync, CLBSWOUTL7_sync);
    input  CLK, CLBIN0PPS_sync;
    output CLBOUTL0_async;
    output CLBSWOUTL0_sync, CLBSWOUTL1_sync, CLBSWOUTL2_sync, CLBSWOUTL3_sync,
           CLBSWOUTL4_sync, CLBSWOUTL5_sync, CLBSWOUTL6_sync, CLBSWOUTL7_sync;

    reg [15:0] c = 16'd0;
    always @(posedge CLK) c <= c + 16'd1;

    assign CLBOUTL0_async = CLBIN0PPS_sync ? c[14] : c[11];   // released (high) = slow, pressed (low) = fast
    assign {CLBSWOUTL7_sync, CLBSWOUTL6_sync, CLBSWOUTL5_sync, CLBSWOUTL4_sync,
            CLBSWOUTL3_sync, CLBSWOUTL2_sync, CLBSWOUTL1_sync, CLBSWOUTL0_sync} = c[15:8];
endmodule
