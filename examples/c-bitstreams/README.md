# Example `bitstream.c` files (`openclb build --format c`)

Each folder holds a design's Verilog source and, in `gen/`, what `openclb build --format c` wrote for it:

- `bitstream.c`: the bitstream. Add it to the firmware project instead of `bitstream.S`.
  - PIC18F56Q35: a `const uint16_t start_<sym>[]` array (`__section()` for word alignment, `__at()` with
    `--autoload`).
  - PIC16: the words as the body of a function `start_<sym>` (XC8 inline assembly, one `CLB_DW(w)` per word). It is
    not executable code and is never called; a comment in the file and at the header's declaration says so.
- `clb_output_mappings.h`: the pin and output mappings, the declarations of `start_<sym>` / `end_<sym>` with the
  bitstream size, and, for `--autoload`, the configuration bits.
- `bitstream.json`, `out.fasm`: the bitstream words and the FASM they came from. They and `timing.txt` are record
  files, written only with `--keep` (since openclb 0.1.3), so the rebuild commands below pass it. The firmware
  doesn't need them.
- `timing.txt`: the timing estimate. The BMC transmitter has none, because its build predates the file.

Built on 2026-11-26 and 2026-11-27 (`pic16f13246-sleep` on 2026-12-29). Commands are run from this folder, with `%PY%` =
`%USERPROFILE%\.clb-re-tools\python\python.exe`.

| Folder | Chip | Design | Tested on the board |
|---|---|---|---|
| `pic18f56q35-bmc-tx` | PIC18F56Q35 | USB PD BMC transmitter (51 BLEs) | yes: loopback 11/11 frames; bitstream at 0x4F00, 256-byte aligned |
| `pic18f56q35-hw-test` | PIC18F56Q35 | counter, LED and SW0 test | no (the `.S` form of this design is proven) |
| `pic16f13145-quad` | PIC16F13145 | x4 quadrature decoder | yes: 9 runs with the Digital Discovery, all exact or correctly flagged |
| `pic16f13276-trig` | PIC16F13276 | trigger lines into the timers | no (the `.S` form passes test 6) |
| `pic16f13276-autoload` | PIC16F13276 | 8-bit counter on CLBSWOUT, `--autoload 0x3F00` | yes: the chip loads it at reset; the firmware never loads it |
| `pic16f13246-sleep` | PIC16F13246 | divide-by-2 of Timer2 that runs while the CPU sleeps (README 3.9) | the design yes; `sleeptest.c` compiles but has not been run |

**Current form (2026-11-27, later):** the two Q35 examples are arrays. `pic18f56q35-bmc-tx` was converted from its own
committed words, and the rest were rebuilt. The words and FASM are unchanged in all five. With the array,
`pic18f56q35-bmc-tx` passed the loopback, 12/12 frames from 0x4FBC, in a copy of the Q35 project with CLB_TEST 2.

The board tests used the first form of `bitstream.c` (2026-11-26: file-scope `asm` lines with the `.S` psect). On
2026-11-27 the files were converted to the function form from their own words, so the words are unchanged. All five
compile with XC8 v4.00 together with a firmware file that only includes `clb_output_mappings.h`. In each hex the words
equal `bitstream.json`, `end - start` equals the header's `_SIZE`, and the autoload example sits at 0x3F00. On the boards (2026-11-27), three examples in the function form passed:
- `pic18f56q35-bmc-tx`: the loopback, 10/10 frames, with the bitstream at 0xFB5A, which is not 256-byte aligned. The
  firmware included only `gen\clb_output_mappings.h`.
- `pic16f13145-quad`: `quad_test.py`, 24 runs with 0 silent errors, exact to 130 ns, with the bitstream at word 0x167.
  The firmware included only `gen\clb_output_mappings.h`.
- `pic16f13276-autoload`: `__at(0x3F00)` put the words at 0x3F00–0x3F6B, and the chip loaded them at reset
  (`CLBSU = ON`): CLBSWOUT advances about 103 per 20 ms. In the control run (`CLBSU = OFF`) it stays at 0.

`pic16f13276-autoload\gen` was rebuilt on 2026-11-27 with the `--autoload` fix: 8 zero words after `_end_clb_auto`,
which end the chip's start-up image (see the openclb README, "Why the zero words"). The bitstream words are
unchanged. The rebuilt file passed on the board in the PIC16F13276 project's test 10, with string constants straight
after the zero words; without them that build never starts.

## Rebuilding

```
%PY% -m openclb build pic18f56q35-bmc-tx\clb_bmc_tx.v -d PIC18F56Q35 -o pic18f56q35-bmc-tx\gen --symbol clb_bmc --format c --keep
%PY% -m openclb build pic18f56q35-hw-test\main.v -d PIC18F56Q35 -o pic18f56q35-hw-test\gen --symbol clb_hw --format c --keep
%PY% -m openclb build pic16f13145-quad\quad.v -d PIC16F13145 -o pic16f13145-quad\gen --symbol clb_quad --clkdiv 2 --fclb 32 --format c --keep
%PY% -m openclb build pic16f13276-trig\trig.v -d PIC16F13276 -o pic16f13276-trig\gen --symbol clb_trig --format c --keep
%PY% -m openclb build pic16f13276-autoload\auto.v -d PIC16F13276 -o pic16f13276-autoload\gen --symbol clb_auto --autoload 0x3F00 --format c --keep
%PY% -m openclb build pic16f13246-sleep\sleep.v -d PIC16F13246 -o pic16f13246-sleep\gen --symbol clb_sleep --format c --keep
```

Checked on 2026-11-27 with openclb and pip yowasp-yosys 0.71: four of the five rebuild byte for byte (every file in
`gen\`); `pic16f13276-autoload` since its rebuild with the `--autoload` fix (above). The exception is `pic18f56q35-bmc-tx`. Its words are the bitstream committed in
`18f56q35-001-clb\clb-bmc-tx\gen` on 2026-11-23, which was built with the old JS flow and npm Yosys. That is the one
that passed the loopback test, in `.S` and in `.c` form. A rebuild today places the design differently (261 of 418
words differ; 384 FASM lines instead of 369) and also writes a `timing.txt`. The rebuilt bitstream passes
`18f56q35-001-clb\clb-bmc-tx\tb_bmc_tx.py` (46 frames on the netlist and on the bitstream simulator, negative test
caught; the testbench builds the same 418 words) and the loopback on the board (2026-11-27, `bitstream.c` in a copy of
the project, CLB_TEST 2, bitstream at 0x4F00: 9/9 frames, 294–296 kbit/s). Both placements work; the folder keeps the
older one.

## Firmware

The `.c` and `.h` files next to some designs are the test firmware that ran them. They come from the board projects
and include those projects' headers (`clb_loader.h`, `clb16.h`, `dbg16.h`, `clb_test_config.h`), so they are here for
reference and won't build on their own. Their bitstream declaration was replaced on 2026-11-27 by
`#include "gen/clb_output_mappings.h"`.

How the firmware gets the start label: `#include "clb_output_mappings.h"`. With `--format c` that header declares
`extern void start_<sym>(void);` and `extern uint16_t end_<sym>;`. Don't add your own `extern uint32_t start_...;`
or `extern uint16_t start_...;` declaration: XC8 rejects it with this file (error 1098, conflicting declarations).
Use the labels for their addresses only, and never call the function:

- PIC18F56Q35: `CLB_Load((uint32_t)&start_clb_bmc, ...)`
- PIC16: `CLB16_Start(CLB16_ADDR(start_clb_quad), ...)`
- `--autoload`: no load call. Add the `#pragma config CLBSU = ON / CPUHALT = OFF / CLBSA = 0x3F` lines from
  `gen\clb_output_mappings.h`, then set the CLB clock and enable the CLB, as in `pic16f13276-autoload\autotest.c`.

Use `bitstream.c` or `bitstream.S` in a project, never both: they define the same labels.
