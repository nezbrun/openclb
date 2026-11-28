// Quadrature (A/B encoder) decoder for the PIC16F13145 CLB, x4 decoding (every edge of A or B is a step).
//   A = CLBIN0PPS (RC0), B = CLBIN1PPS (RC1), each through the input slot's 2-stage synchronizer.
//   Each CLB clock compares (A, B) with the previous sample (a1, b1):
//     exactly one of them changed -> a step; direction from A ^ b1 (1 = forward: A leads B)
//     both changed at once        -> ERR (an illegal transition: a missed step, noise, or edges too fast)
//     a step right after a step   -> ERR as well: the two output pulses would touch and the timer would count one.
//       (Steps must be >= 2 CLB clocks apart, 125 ns at 16 MHz. An illegal transition whose A and B edges fall either
//       side of a clock edge also ends up here, as two steps in consecutive clocks.)
//   So ERR means "the count may be wrong"; every illegal or too-fast event gives exactly one ERR pulse.
//   Outputs are registered, so each step is a clean pulse one CLB clock wide:
//     PPS_OUT0 = UP   -> RB4 -> Timer1 (T1CKIPPS)     PPS_OUT1 = DOWN -> RB5 -> Timer0 (T0CKIPPS)
//     PPS_OUT2 = ERR  -> RB6 -> interrupt-on-change
//   Position = UP count - DOWN count (firmware, clb-quad/quadtest.c).
// Forward sequence (A, B): 00 -> 10 -> 11 -> 01 -> 00.
module main(CLK, CLBIN0PPS_sync, CLBIN1PPS_sync, PPS_OUT0, PPS_OUT1, PPS_OUT2);
    input CLK, CLBIN0PPS_sync, CLBIN1PPS_sync;
    output PPS_OUT0, PPS_OUT1, PPS_OUT2;

    wire a = CLBIN0PPS_sync;
    wire b = CLBIN1PPS_sync;
    reg a1 = 0, b1 = 0, up = 0, dn = 0, er = 0;

    wire da = a ^ a1;
    wire db = b ^ b1;
    wire step = da ^ db;              // exactly one input changed
    wire fwd = a ^ b1;

    always @(posedge CLK) begin
        a1 <= a;
        b1 <= b;
        up <= step & fwd;
        dn <= step & ~fwd;
        er <= (da & db) | (step & (up | dn));   // illegal, or a step in the clock after a step (pulses would merge)
    end

    assign PPS_OUT0 = up;
    assign PPS_OUT1 = dn;
    assign PPS_OUT2 = er;
endmodule
