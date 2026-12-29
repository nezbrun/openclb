// A divide-by-2 of the CLB clock: toggles an output enable, a pin and a software output while the CPU sleeps.
module main(input CLK, output PPS_OE0, output PPS_OUT0, output CLBSWOUT0);
    reg q = 1'b0;
    always @(posedge CLK) q <= ~q;
    assign PPS_OE0 = q;
    assign PPS_OUT0 = q;
    assign CLBSWOUT0 = q;
endmodule
