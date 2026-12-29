# openclb reference

Background and test records behind the [README](README.md). You don't need any of this to use openclb; it explains
why the output looks the way it does, and records what was tested and how.

**Contents**

1. [What `bitstream.c` contains](#what-bitstreamc-contains)
2. [Loading at start-up](#loading-at-start-up): why the zero words, board tests
3. [Why MCC's loader doesn't load](#why-mccs-loader-doesnt-load)
4. [Test records](#test-records): the MPLAB X pre-build step, the VS Code CMake recipe, `.clb` import in an MCC
   project, `clb_ble` on the boards

## What `bitstream.c` contains

The form depends on the chip (`--symbol` changes `<sym>`; the default is `clb_config`).

**PIC18-Q35: a `const` array.**
```c
const uint16_t start_clb_config[418] __section("clb_config") = { 0x0040, 0x0040, ... };
/* with --autoload ADDR: */
const uint16_t start_clb_config[426] __at(ADDR) = { ..., 0x0000, ... };   /* the last 8 words are zero */
```
- XC8 stores PIC18 const data as raw program-memory bytes, so the words in flash are the same as a `bitstream.S`
  would give. No function or inline assembly is needed.
- **`__section()` keeps the array on an even address.** The NVM scanner reads 16-bit words, and XC8 put a large
  plain const array at an odd byte address (0xFCB7), which the scanner would misread. A `__section()` object gets
  its own psect with `reloc=2`. XC8 ignores `__attribute__((aligned(2)))` there.
- **`--autoload` uses `__at(ADDR)` instead.** XC8 keeps an absolute const object even when nothing references it
  (checked at `-O0` to `-O3` and `-Os`). The 8 zero words that end the start-up image are its last elements.
- `clb_output_mappings.h` declares it:
  ```c
  extern const uint16_t start_clb_config[418];        /* [426] with --autoload */
  #define end_clb_config (start_clb_config[CLB_CONFIG_WORDS])   /* the word just past the bitstream */
  #define CLB_CONFIG_WORDS 418
  #define CLB_CONFIG_SIZE 836                          /* bytes */
  ```

**PIC16: a function that is never called.** Its body is the bitstream:
```c
#define CLB_STR_(x) #x
#define CLB_DW(w)   asm("DW " CLB_STR_(w))

/* NOT EXECUTABLE CODE. NEVER CALL start_clb_config(). ... (a boxed comment in the file) */
void start_clb_config(void)          /* with --autoload ADDR: __at(ADDR), and 8 CLB_DW(0x0000) after _end_ */
{
    CLB_DW(0x03E1); CLB_DW(0x3C1F); ...
    asm("GLOBAL _end_clb_config");
    asm("_end_clb_config:");
}
asm("FNROOT _start_clb_config");
```
- **It isn't code.** It's only a container that lets the bitstream live in a `.c` file instead of an assembler file.
  The words are CLB configuration data. Both the definition and the header's declaration carry a comment saying so.
- The labels are the same as in `bitstream.S` (`_start_<sym>` / `_end_<sym>`).
- `clb_output_mappings.h` declares them:
  ```c
  extern void start_clb_config(void);   /* NOT EXECUTABLE CODE: ... never call it */
  extern uint16_t end_clb_config;
  #define CLB_CONFIG_WORDS 102          /* or 108 on the PIC16F132xx */
  #define CLB_CONFIG_SIZE 102           /* words */
  ```

### Why the PIC16 needs the function form

Checked with XC8 v4.00 on the PIC16F13145 and PIC16F13276:
- **No `const` array:** on the PIC16, XC8 stores it as `RETLW` instructions (one byte per 14-bit word), which the
  CLB loader cannot use.
- **`FNROOT`:** XC8 drops a function that is never called, even when its address is taken. Its address then
  silently becomes 0, and only warning 520 says so. `__attribute__((used))` does not prevent that; the `asm`
  reference does.
- **No `naked`:** XC8 accepts `__attribute__((naked))` but ignores it and still appends a `RETURN`. That word sits
  after `_end_<sym>` and is not part of the bitstream.
- **Never call the function.** A call, even behind a condition that is never true, made XC8 hang on the PIC16.
- **No psect:** the linker places the function at any address. The PIC16 loader needs no alignment, because it
  writes the full word address. Only `--autoload` needs a 256-aligned address, and it uses `__at(ADDR)`. (The Q35
  loader also takes any address, but it must be even: hence `__section()` on the array.)

### Board results for the C form

- **Q35 array form** (2026-11-27): the BMC loopback, 12/12 frames, from the array at 0x4FBC; `--autoload 0xFB00`,
  the counter advances about 120 per 20 ms; the MPLAB X button example `pic18f56q35-button-load`, LED0 follows SW0.
- **PIC16 function form** (2026-11-27): the PIC16F13145 quadrature decoder, 24 runs with 0 silent errors (exact to
  130 ns); `--autoload 0x3F00` on the PIC16F13276, loaded at reset (CLBSWOUT advancing about 104 per 20 ms; the
  control run with `CLBSU = OFF` stays at 0).
- Earlier forms passed too: the 2026-11-26 file-scope `asm` form (PIC16F13145 quadrature decoder, Q35 BMC loopback
  11/11 and 9/9 frames) and the function form on the Q35 (10/10 frames at the unaligned address 0xFB5A).

## Loading at start-up

How to use `--autoload` is in the README, section 3.6. This is why it writes 8 zero words after the bitstream, and how
it was tested.

### Why the zero words

The start-up state machine loads "the CLB, along with any other (user-defined) peripherals"
(the datasheets; `CPUHALT` calls it the "CLB/Special Function Register (SFR) image"). So it doesn't stop at the end of
the bitstream: it reads the words after it as more of the image. On the PIC16F13276 that broke a real build:
- When the linker put string constants straight after the bitstream, or that space was erased flash, **the firmware
  never started**.
- Zero words there fixed it every time.
- Earlier builds had worked only because the next bitstream in flash happened to start with zero words.
- The pass/fail pattern for individual words depends on more than one word, so the image format isn't known. Zeros
  end it.

The PIC18F56Q35 started normally with erased flash or junk in those 16 bytes, so it doesn't seem to need them. The
zero words are written on both chips anyway, and they do no harm there. Details: `src\openclb\autoload.py`.

### Board tests

Tested on the boards (2026-11-27) with an 8-bit counter on the software outputs; the firmware only sets the clock and
enables the CLB:
- **PIC18F56Q35** at 0xFB00, `.S` and `.c`, with the zero words: the counter advances about 120 counts per 20 ms on
  LFINTOSC. Erased flash or junk in place of the zero words makes no difference.
- **PIC16F13276** at word 0x3F00, `.c` and `.S`, with the zero words: about 104 counts per 20 ms. This includes a
  build where string constants follow straight after the zero words. Without the zero words the same build never
  starts.
- **Control:** the same firmware with `CLBSU = OFF` reads 0, as expected, since nothing loads the CLB.

## Datasheet and device pack problems

- **`TRISxyPPS` value.** 1 + n selects `CLBPPS_OE[n]`, measured on the PIC16F13276 and, for n = 0, on the
  PIC16F13246. Figure 29-12 ("TRISxyPPS Output Selections") of DS40002682B and DS40002686B shows 2 + n, which is wrong. The register
  description in the PPS chapter gives 1 = `CLBPPS_OE[0]` in its Source column, which is right, but its text column
  is shifted by one.
  The PIC18-Q35 datasheet (DS40002671B) has the same figure error (Figure 25-11 shows 2 + n; the register table's
  1 + n is what openclb uses). The PIC16F131xx has no `TRISxyPPS`. These are the errors openclb has run into, not a
  review of the datasheets.
- **PIC16F1xxxx_DFP 1.32.471, `TRISxyPPS`.** The headers for the PIC16F13224/25/26 and 13244/45/46 declare
  `TRISCnPPS` (0x1DD0 …); the datasheet (Table 18-3) and the chip have `TRISAnPPS` (0x1DC0 …). Those for the
  13214/15 declare none. Workaround: `clb16.h` (README 3.8).
- **PIC16F1xxxx_DFP 1.32.471, `RxyPPS`.** The device description files (`edc/*.PIC`) of the 8-, 14- and 20-pin
  PIC16F132xx give `CLBPPSOUT0` = 0x24; the datasheet and the PIC16F13246 have 0x36, which `clb16.h` uses.
- **PIC18-Q35 errata DS80001196B 1.1.** `MFINTOSC` (500 kHz), `TX1/2`, `RX1/2` and `SDI1` are not available as CLB
  inputs on silicon A0. openclb warns. The PIC16F13145, 13214/15/24/25/44/45 (DS80001213B), 13226/46,
  13254/55/74/75 (DS80001194C) and 13256/76 errata sheets list nothing for the CLB. The errata of the other Q35 parts
  (DS80001199B) lists the same three inputs.
- **Headers otherwise.** The CLB, scanner and related register addresses in all 32 device headers (also PIC18F-Q_DFP
  1.31.492) equal those of the hardware-proven part of the family.
- **Datasheets checked:** DS40002519D (PIC16F131xx), DS40002686B (13214/15/24/25/44/45), DS40002682B (13226/46),
  DS40002669C (13254/55/74/75), DS40002664C (13256/76), DS40002678B (18F24/25/44/45/54/55Q35), DS40002671B
  (18F26/46/56Q35).

## Why MCC's loader doesn't load

Use the openclb loaders (`openclb drivers`), not the one MCC's CLB module generates:
- MCC's `clb1.c` (`CLB1_Configure(&start_clb_config)`) links with an openclb `bitstream.S`. The dice example was built
  that way and checked in simulation only.
- But it doesn't load on the boards. The scan needs `CRCCON0.CRCEN = 1` and `CRCGO = 1`, and MCC's code runs it with
  both off: in the dice project `CLB1_Initialize()` runs before `CRC_Initialize()`, which leaves CRCEN off anyway.
- Nothing loads then, not even Microchip's own bitstreams. On the Q35, MCC's load sequence stalled.

## Test records

### MPLAB X pre-build step

**Tested** (2026-11-28, openclb 0.1.5 exe, MPLAB X v6.35's generated makefiles, which run the step under `cmd.exe`)
on copies of `pic18f56q35-button-load` and `pic16f13276-button-autoload` (with `--autoload 0x3F00`):
- **openclb on PATH** (the 0.1.5 installer) and **the portable exe inside the project**
  (`tools/openclb/openclb.exe build …`, with openclb not on PATH; forward slashes work) behave the same;
- the first build, with no generated files, writes `bitstream.c` and the header identical to the committed ones;
- a rebuild with nothing changed reports "(unchanged)" and compiles nothing;
- editing `button.v` recompiles only `bitstream.c` and changes the hex; reverting gives the first hex again;
- the PIC16F13276 autoload words land at word 0x3F00;
- a Verilog error stops the build: make fails, the output shows Yosys's message with the line number, and the
  previous hex is left alone.

The IDE itself wasn't driven; its Build button runs these same makefiles. The step was first tested on 2026-11-25
with `.S` output (openclb 0.1.0) on Microchip's dice example.

### VS Code CMake recipe

**Tested** (2026-11-28, openclb 0.1.5 exe, the MPLAB extensions' CMake 4.5 and Ninja 1.13, XC8 v4.00) with this exact
`user.cmake` (plus `--symbol clb_button`) on a PIC18F56Q35 project laid out as the extension generates it, with
`clb/bitstream.c` in its C source list, built from the `pic18f56q35-button-load` example:
- first build: openclb runs, everything compiles and links;
- nothing changed: no work at all;
- `button.v` touched but not changed: openclb reruns and reports "(unchanged)", nothing is recompiled or relinked;
- `button.v` edited: only `bitstream.c` is recompiled, then relinked, and the hex changes; reverting gives the first
  hex again;
- `bitstream.c` and the header deleted: the build regenerates them, identical to the committed ones;
- a Verilog error: the build stops with Yosys's message and line number, and the hex is left alone.

The hex was byte-identical to the MPLAB X build of the same example. The recipe was first tested on 2026-11-25 with
`.S` output (openclb 0.1.0).

### `.clb` import in an MCC project

2026-11-28, openclb 0.1.9 (editable install), on copies of Microchip's PIC16F13145 dice example
(`pic16f13145-clb-dice-mplab-mcc-2.0.0`, an MCC project with `131xx_dice_logic.clb`, MCC's `clbBitstream.S` and
`clb1.c`), XC8 v4.00, PIC16F1xxxx_DFP 1.29.444:
- **MPLAB X** (v6.35's generated makefiles): `clb/bitstream.S` in place of `clbBitstream.S`, pre-build step
  `openclb build 131xx_dice_logic.clb -o clb --format S`. First build with no generated files: openclb writes them, the
  project builds. Nothing changed: "(unchanged)", nothing recompiled. `.clb` touched: openclb reruns, "(unchanged)",
  nothing recompiled.
- **Without `--format S`** (`clb/bitstream.c`): XC8 stops with `error: (1098) conflicting declarations for variable
  "_start_clb_config" (mcc_generated_files/clb/src/clb1.c:38)`, because MCC's `clb1.c` declares
  `extern uint16_t start_clb_config;`. Hence `--format S` for MCC projects.
- **VS Code** (the extensions' CMake 4.5 / Ninja 1.13, their generated files recreated): the project's own file set
  (`mcc_generated_files/clb/**/*` and `*.c`) edited to add `clb/**/*` and leave out `clbBitstream.S`; `user.cmake` with
  `CLB_SOURCES` set to the `.clb`, `--format S`, OUTPUT `bitstream.S`. First build, nothing changed, `.clb` touched:
  as for MPLAB X. The hex is byte-identical to the MPLAB X build.
- **Behaviour:** Microchip's own `clbBitstream.S` against openclb's netlist from the `.clb`: SAME BEHAVIOUR over
  20 000 simulated cycles (19 of the 102 words equal: a different placement). openclb's `bitstream.S` against the
  same netlist: SAME BEHAVIOUR, all 102 words equal. (The comparison tool needed a UTF-8 copy of Microchip's `.S`,
  whose © is in Latin-1.)

The same on the **PIC18-Q35**, with Microchip's PIC18F56Q35 out-of-box example
(`pic18f56q35-cnano-out-of-box-code-mplab-mcc-1.0.0`, `pic18F_Q35_OoB.clb`, PIC18F-Q_DFP 1.31.492):
- **MPLAB X with `--format S`** and **VS Code with `user.cmake`**: first build, nothing changed and `.clb` touched
  behave as above; the two hex files are byte-identical.
- **Without `--format S`** the build also succeeds here. MCC's Q35 `clb1.c` declares `extern uint32_t start_clb_config;`,
  and XC8 accepts that against openclb's `const uint16_t start_clb_config[418]` on the PIC18. MCC's code uses only the
  start address (it takes the length from its own `BITSTREAM_SIZE`), and the array is at an even address (0xFCB6,
  836 bytes), so MCC's loader would get the right address. `--format S` remains the advice for MCC projects, as tested.
- **Behaviour:** `clb-re/tools/clb_examples.py` on the unpacked example: openclb's bitstream from the `.clb` (23 BLEs)
  behaves like Microchip's (41 BLEs): PASS.

### `clb_ble` on the boards

Tested on the boards (2026-11-27) with test 5's `placed.v`, all eight `PPS_OEn` fixed to BLEs that differ from the
placer's own choice in every position:
- **PIC16F13145:** BLEs 7, 11, … 31, 3. The pin follows the enable in all 30 rounds, with 0 mismatches.
- **PIC16F13276:** 0 mismatches, every round identical to the committed log.
