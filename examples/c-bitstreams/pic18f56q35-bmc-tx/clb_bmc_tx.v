// USB PD BMC transmitter for the PIC18-Q35 CLB (offline flow: clb-re/frontend/synth.mjs).
//
// Self-timed: the CLB makes the bit timing from its own clock and sends a pre-encoded frame (preamble, SOP,
// 4b5b symbols, EOP; the same bit stream PdTxMsg/PdTxFrames build) handed over 8 bits at a time.
//
// CLB clock: FOSC/8 = 8 MHz (CLBCLK = 0x83). The CLB is only good for ~7-14 MHz (vendor timing reports), so
// the logic is kept shallow. A bit cell is HALF_A + HALF_B clocks: 13 + 14 = 27 -> 296.3 kbit/s (PD: 300 +-10 %).
//
// Word interface (firmware or DMA writes CLBSWINL, then CLBSWINH; see the write-order note in bmc_loopback.c):
//   CLBSWINL[7:0]  up to 8 data bits, bit 0 sent first
//   CLBSWINH[2:0]  number of valid bits - 1 (0..7)
//   CLBSWINH[5]    FIRST: this word starts a frame. When idle, words without FIRST (e.g. one that arrives late
//                  after an underrun) are taken and dropped, so a late word never starts a stray frame.
//   CLBSWINH[6]    TOGGLE: flips with every word. The CLB treats "TOGGLE != my sequence bit" as a new word.
//   CLBSWINH[7]    LAST: this word ends the frame
// Double buffered: the CLB latches the current word and asks for the next one at once, so the DMA has a whole
// word time to answer. The request (CLB_IRQ0) is a one-clock pulse (125 ns) per word taken (unless that word is
// LAST), so a DMA trigger fires exactly once whether the DMA reacts to edges or samples a level.
//
// Frame: TXEN goes high and the line is driven low for one bit time; then the BMC bits (a transition at
// the start of every cell, and one in the middle of a cell with a 1); then the line is held low for
// one bit time and TXEN drops. If the next word is not there in time (underrun), the frame ends the same way
// and UNDERRUN is set (cleared by the next frame).
//
// Outputs: CLBOUTL0 = BMC line, CLBOUTL1 = TXEN (driver enable), CLB_IRQ0 = need next word,
//          CLBSWOUTL0 = busy, CLBSWOUTL1 = underrun (software readable).
//
// Size notes (v2, 2026-11-23; v1 used 76 BLEs):
//   - The half-cell timer runs freely and gives registered one-clock strobes (mid, fin). A frame starts at the next
//     cell boundary (up to one cell, ~3.4 us, of extra start latency); the waveform from TXEN on is unchanged.
//   - The current word is held in load-only registers and read through a bit index (a shift register needs
//     load/shift/hold = 5 LUT inputs per bit, which cost 4 BLEs per bit).
//   - Decisions are computed once, as shared signals (keep), and the index clears itself at every cell end where
//     it does not advance, so loading a word does not have to touch it.
module main(
    input  CLK,
    input  CLBINL0_sync, input CLBINL1_sync, input CLBINL2_sync, input CLBINL3_sync,
    input  CLBINL4_sync, input CLBINL5_sync, input CLBINL6_sync, input CLBINL7_sync,
    input  CLBINH0_sync, input CLBINH1_sync, input CLBINH2_sync,
    input  CLBINH5_sync, input CLBINH6_sync, input CLBINH7_sync,
    output CLBOUTL0_async,     // BMC line
    output CLBOUTL1_async,     // TXEN
    output CLB_IRQ0,           // need next word
    output CLBSWOUTL0_sync,    // busy
    output CLBSWOUTL1_sync     // underrun
);
    localparam [3:0] HALF_A = 4'd13;   // first half of a cell, in CLB clocks
    localparam [3:0] HALF_B = 4'd14;   // second half

    // Gray-coded states: every transition (IDLE -> PRE -> SEND -> HOLD -> IDLE) flips one bit, and each next-state
    // bit fits one LUT4.
    localparam [1:0] S_IDLE = 2'b00, S_PRE = 2'b01, S_SEND = 2'b11, S_HOLD = 2'b10;

    wire [7:0] din    = {CLBINL7_sync, CLBINL6_sync, CLBINL5_sync, CLBINL4_sync,
                         CLBINL3_sync, CLBINL2_sync, CLBINL1_sync, CLBINL0_sync};
    wire [2:0] nbits1 = {CLBINH2_sync, CLBINH1_sync, CLBINH0_sync};
    wire       first  = CLBINH5_sync;
    wire       tog_in = CLBINH6_sync;
    wire       lastin = CLBINH7_sync;

    // ---- free-running half-cell timer with registered strobes
    reg [3:0] tcnt = HALF_A - 4'd1;    // clocks left in this half cell, minus 1
    reg       half = 1'b0;             // 0: first half (HALF_A), 1: second half (HALF_B)
    reg       mid  = 1'b0;             // one clock: end of the first half (middle of the cell)
    reg       fin  = 1'b0;             // one clock: end of the cell
    (* keep *) wire t1 = (tcnt == 4'd1);
    always @(posedge CLK) begin
        if (tcnt == 4'd0) begin
            tcnt <= half ? (HALF_A - 4'd1) : (HALF_B - 4'd1);
            half <= ~half;
        end else
            tcnt <= tcnt - 4'd1;
        mid <= t1 & ~half;
        fin <= t1 & half;
    end

    // ---- state
    reg [1:0] st    = S_IDLE;
    reg [7:0] w     = 8'd0;            // current word
    reg [2:0] nb    = 3'd0;            // its number of bits - 1
    reg [2:0] idx   = 3'd0;            // index of the current bit
    reg       cur   = 1'b0;            // w[idx], registered
    reg       more  = 1'b0;            // idx != nb, registered: the current bit is not the word's last
    reg       lastw = 1'b0;            // current word is the last of the frame
    reg       seq   = 1'b0;            // toggles with every word taken
    reg       line  = 1'b0;
    reg       txen  = 1'b0;
    reg       need  = 1'b0;
    reg       under = 1'b0;

    (* keep *) wire full  = tog_in ^ seq;                         // a word is waiting
    (* keep *) wire idle  = (st == S_IDLE);
    (* keep *) wire send  = (st == S_SEND);
    (* keep *) wire wend  = send & fin & ~more;                   // end of the word's last cell
    (* keep *) wire take  = full & ((idle & first & fin) | (wend & ~lastw));   // load the waiting word
    (* keep *) wire drop  = idle & full & ~first;                 // stray word: take it and drop it
    (* keep *) wire stop  = wend & (lastw | ~full);               // frame ends (last word, or underrun)
    // line = en & (line ^ tgl): toggle at every cell end and at mid-cell for a 1 while sending; the PRE state's
    // cell end gives the first bit's leading edge; forced low outside PRE/SEND and when the frame ends.
    (* keep *) wire tgl   = fin | (mid & cur & send);
    (* keep *) wire en    = (st == S_PRE) | (send & ~stop);

    always @(posedge CLK) begin
        cur  <= w[idx];
        more <= (idx != nb);
        need <= take & ~lastin;
        if (take | drop) seq <= ~seq;
        if (take) begin
            w     <= din;
            nb    <= nbits1;
            lastw <= lastin;
        end
        // index: advance at the end of a cell that has a next bit in the same word, else back to 0
        if (fin) idx <= (send & more) ? idx + 3'd1 : 3'd0;

        if (take & idle) under <= 1'b0;
        else if (stop & ~lastw) under <= 1'b1;

        case (st)
        S_IDLE: if (take) st <= S_PRE;
        S_PRE:  if (fin)  st <= S_SEND;
        S_SEND: if (stop) st <= S_HOLD;
        S_HOLD: if (fin)  st <= S_IDLE;
        endcase
        // TXEN = "next state is not IDLE", registered (so it changes on the same clock as the state)
        case (st)
        S_IDLE: txen <= take;
        S_HOLD: txen <= ~fin;
        default: txen <= 1'b1;
        endcase

        line <= en & (line ^ tgl);
    end

    assign CLBOUTL0_async  = line;
    assign CLBOUTL1_async  = txen;
    assign CLB_IRQ0        = need;
    assign CLBSWOUTL0_sync = txen;
    assign CLBSWOUTL1_sync = under;
endmodule
