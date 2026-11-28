// PIC16F13276 trigger-line test (CLB_TEST 6), built with
//   synth16.mjs trig.v -o gen --device pic16f132xx --symbol clb_trig
// Trigger lines CLB_BLE_OUT_TRIG[0..3] (header fields 12..15), each straight from one software input:
//   TMR0CLK   = CLBSWIN0   (vendor name: must get line 0, the only line Timer0 can select)
//   TMR1CLK   = CLBSWIN1   (vendor name: lowest free line = 1, because CLB_TRIG2/3 take lines 2 and 3)
//   CLB_TRIG2 = CLBSWIN2   (our name, fixed line 2)
//   CLB_TRIG3 = CLBSWIN3   (our name, fixed line 3)
// So line k = CLBSWIN k. The firmware checks that against the generated clb_output_mappings.h.
(* syscfg.clkdiv.DIV1 *)
module main(CLBSWIN0_sync, CLBSWIN1_sync, CLBSWIN2_sync, CLBSWIN3_sync, TMR0CLK, TMR1CLK, CLB_TRIG2, CLB_TRIG3);
    input CLBSWIN0_sync, CLBSWIN1_sync, CLBSWIN2_sync, CLBSWIN3_sync;
    output TMR0CLK, TMR1CLK, CLB_TRIG2, CLB_TRIG3;
    assign TMR0CLK   = CLBSWIN0_sync;
    assign TMR1CLK   = CLBSWIN1_sync;
    assign CLB_TRIG2 = CLBSWIN2_sync;
    assign CLB_TRIG3 = CLBSWIN3_sync;
endmodule
