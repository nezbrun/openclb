# openclb

Offline Verilog → CLB bitstream for Microchip's Configurable Logic Block on:

| Family | Devices | Bitstream | CLB loaded at start-up (`--autoload`) |
|---|---|---|---|
| PIC18-Q35 | PIC18F56Q35 family | 418 words | yes |
| PIC16F131xx | PIC16F13113 … PIC16F13145 | 102 words | **no**: the firmware loads it (see 2.9) |
| PIC16F132xx | PIC16F13256, PIC16F13276 | 108 words | yes |

**Tested on Windows only** (Windows 11, x64). The Linux and macOS parts of the offline zip and the wheel are built for
those systems but have never been run there, and neither has MPLAB X on them.

openclb synthesizes with Yosys, which runs as WebAssembly (pip package `yowasp-yosys`). It then places, routes and
assembles the bitstream, and writes it as a C file for XC8. Nothing else needs installing: no native Yosys, Node.js or
Microchip tools.

openclb is built on a reverse-engineered description of the bitstream. It is not a Microchip product and Microchip does
not support it. Every build checks its bitstream against the synthesized netlist in a simulator, but the simulator
models are reverse-engineered too, so test designs on the hardware. MIT license (see LICENSE). What changed in each
version: [CHANGELOG.md](CHANGELOG.md).

**Contents**

1. [Install openclb](#1-install-openclb)
2. [Use openclb in your MPLAB X or VS Code project](#2-use-openclb-in-your-mplab-x-or-vs-code-project)
3. [Command reference](#3-command-reference)
4. [Build openclb from source](#4-build-openclb-from-source)
5. [Regression commands (developers)](#5-regression-commands-developers)

**Where the internet is needed**

| Task | Internet? |
|---|---|
| Install from the Windows installer, the portable zip or the offline zip | No (only to download the file) |
| Install from the wheel | Yes: pip fetches Yosys and the other dependencies from PyPI |
| Use openclb (`build`, `drivers`, `devices`, `selftest`), in a terminal, MPLAB X or VS Code | **Never.** Yosys runs locally as WebAssembly; nothing is fetched or sent |
| Build openclb from source | Yes, to fetch the build tools and the dependency wheels, except where noted in section 4 |

## 1. Install openclb

Download one of the install files from the
[v0.1.5 release](https://github.com/nezbrun/openclb/releases/tag/v0.1.5) (all versions:
[Releases](https://github.com/nezbrun/openclb/releases)):

| File | Size | Needs | Internet when installing |
|---|---|---|---|
| [openclb-0.1.5-win64-setup.exe](https://github.com/nezbrun/openclb/releases/download/v0.1.5/openclb-0.1.5-win64-setup.exe) | 25 MB | Windows x64; no Python | No |
| [openclb-0.1.5-win64.zip](https://github.com/nezbrun/openclb/releases/download/v0.1.5/openclb-0.1.5-win64.zip) | 35 MB | Windows x64; no Python | No |
| [openclb-0.1.5-offline.zip](https://github.com/nezbrun/openclb/releases/download/v0.1.5/openclb-0.1.5-offline.zip) | 63 MB | Python 3.9 or later (Windows, Linux, macOS) | No |
| [openclb-0.1.5-py3-none-any.whl](https://github.com/nezbrun/openclb/releases/download/v0.1.5/openclb-0.1.5-py3-none-any.whl) | 120 KB | Python 3.9 or later | Yes (PyPI) |

> **Upgrading from 0.1.4 or earlier:** 0.1.5 writes `bitstream.c` by default, where earlier versions wrote
> `bitstream.S` unless you gave `--format c`. Add `--format S` to keep a project on the assembler file (see 2.3).

**Windows installer** (recommended on Windows). Run it.
- It installs for you only (no administrator rights, in `%LOCALAPPDATA%\Programs\openclb`) or, if you choose, for all
  users (Program Files).
- "Add openclb to the PATH" is ticked by default. Restart MPLAB X, VS Code and open terminals afterwards so they see
  the new PATH.
- Uninstall from Windows' Installed apps; that takes the PATH entry out again. A newer installer replaces an older
  install in place.
- Silent install: `openclb-0.1.5-win64-setup.exe /VERYSILENT /CURRENTUSER /TASKS="addtopath"`.

**Windows portable zip.** Unzip it to a folder without spaces (e.g. `C:\Tools\openclb`), then put the
`openclb-0.1.5-win64` folder on PATH or call `openclb.exe` by its full path. It holds the same files as the installer
and writes nothing outside its folder. For a team, you can copy the folder into the project (e.g. `tools\openclb\`),
so everyone builds with the same version.

**Offline zip** (any OS with Python). Unzip it, then run `install.bat` (Windows) or `install.sh` (Linux, macOS). It
holds the openclb wheel and every dependency wheel, including wasmtime for Windows x64, Linux x64/arm64 and macOS
x64/arm64, and pip runs with `--no-index`, so nothing is downloaded. Tested on Windows only: `install.sh` and the
Linux and macOS wheels have not been tried.

**Wheel.** `pip install openclb-0.1.5-py3-none-any.whl` fetches `yowasp-yosys` and its dependencies from PyPI. It is
pure Python, so it should install anywhere Python and those dependencies do, but it has been tested on Windows only.

The installer and the exe are not signed, so SmartScreen ("Windows protected your PC": choose More info, then Run
anyway) or antivirus may warn the first time.

**Check the install:** `openclb selftest` builds one design per family and checks each in simulation (3/3 PASS).
`openclb --version` prints the version.

## 2. Use openclb in your MPLAB X or VS Code project

Nothing in this section needs the internet: openclb builds offline, and the MPLAB tools build the firmware as usual.

### 2.1 Start here

New to openclb? Don't read this whole section first: start from a project that works, then come back to the rest as
reference.

- **Make a new MPLAB X project, step by step,** from the New Project wizard to a programmed board:
  - [HOWTO-MPLABX-CREATE-NEW-PROJECT-AUTOLOAD.md](examples/mplabx/HOWTO-MPLABX-CREATE-NEW-PROJECT-AUTOLOAD.md): the
    chip loads the CLB at reset (PIC18F56Q35, PIC16F13276);
  - [HOWTO-MPLABX-CREATE-NEW-PROJECT-MANUAL-LOAD.md](examples/mplabx/HOWTO-MPLABX-CREATE-NEW-PROJECT-MANUAL-LOAD.md):
    the firmware loads it (all three chips, and the only way on the PIC16F13145).
- **Or open a ready-made one:** `examples\mplabx\` has five bare-metal MPLAB X projects (no MCC) in which the onboard
  button drives the onboard LED through the CLB, with a C bitstream. PIC18F56Q35 and PIC16F13276: one autoload and one
  explicit-load project each; PIC16F13145: explicit load only, since it has no start-up loading. They build with
  MPLAB X's tools as they are, in the production and debug images, and all five pass on the boards (2026-11-27). A
  debug session in the IDE wasn't tried. `make_projects.py` regenerates them.
- **More designs:** `examples\c-bitstreams\` has five (Q35, PIC16F13145, PIC16F13276, including an `--autoload` build),
  each with its Verilog source, its generated `bitstream.c` and, for the board-tested ones, the test firmware.

The rest of this section is reference:
- 2.2 shows how the pieces fit together;
- 2.4 and 2.5 add openclb to an existing MPLAB X or VS Code project;
- 2.6 and 2.7 cover the firmware and the Verilog;
- 2.3, 2.8 and 2.9 are background: why the output is C, what the file holds, and loading at start-up.

### 2.2 The idea

Put your CLB design (Verilog) in a folder of the project, e.g. `clb\design.v`. openclb turns it into two files that
you add to the project like any other source:

```
openclb build clb\design.v --device PIC18F56Q35 -o clb
  -> clb\bitstream.c            the bitstream, as C (add it to Source Files)
  -> clb\clb_output_mappings.h  declarations and placement notes (include it in your firmware)
openclb drivers --device PIC18F56Q35 -o .
  -> clb_loader.c / .h          the loader that copies the bitstream into the CLB (once per project)
```

Your firmware includes the header and calls the loader (see 2.6). You can run `openclb build` by hand whenever the
Verilog changes and commit the result, or let the project run it before every build (2.4, 2.5).

**Commit the generated files** either way. A different openclb version or `--seed` can place the design differently.
Both placements are checked in simulation, but a design close to its timing limit can pass on the chip with one
placement and fail with another (seen at 32 MHz on a PIC16F13276). Regenerate deliberately and retest on the board.

### 2.3 Why `bitstream.c` and not `bitstream.S`

Since 0.1.5 `openclb build` writes **`bitstream.c` by default**. `--format S` writes `bitstream.S` instead, the
assembler file that MCC's CLB module generates (the default up to 0.1.4). Both hold the same bitstream words.

Why C is the default:
- **No assembler source in the project.** XC8 C projects then need no assembler options or file rules. In MPLAB X
  and in the VS Code extension's CMake build, `bitstream.c` is simply another C file.
- **The declarations come from the header.** `clb_output_mappings.h` declares the bitstream with the right type
  (`start_<sym>`, `end_<sym>`, `<SYM>_WORDS`, `<SYM>_SIZE`). With `.S` the firmware has to write its own
  `extern uint32_t start_clb_config;`, and nothing checks that it matches.
- **`--autoload` is plain C** (`__at(ADDR)`) instead of an absolute assembler psect.
- **It is what the examples use**, and it has passed on all three chips (BMC loopback, quadrature decoder, autoload
  and the button examples).

The flash contents are the same words either way. Only where the linker places them differs, so a `.c` build's hex
file is not byte-identical to a `.S` build's.

When to use `--format S`:
- a project made with MCC's CLB module, where `bitstream.S` replaces MCC's `clbBitstream.S`;
- existing firmware that declares `extern uint32_t start_...;` / `extern uint16_t start_...;` itself (that declaration
  is error 1098 against `bitstream.c`);
- when the hex file must match an earlier `.S` build exactly.

Use one or the other, never both: they define the same labels. When an output folder switches format, `openclb build`
deletes the other format's file, but only if openclb wrote it.

How the C form works on each chip is in 2.8.

### 2.4 MPLAB X

**For a complete walk-through from an empty MPLAB X project**, with the wizard, the Verilog, the commands, `main.c` and
troubleshooting, see [HOWTO-MPLABX-CREATE-NEW-PROJECT-AUTOLOAD.md](examples/mplabx/HOWTO-MPLABX-CREATE-NEW-PROJECT-AUTOLOAD.md)
(the chip loads the CLB at reset) or
[HOWTO-MPLABX-CREATE-NEW-PROJECT-MANUAL-LOAD.md](examples/mplabx/HOWTO-MPLABX-CREATE-NEW-PROJECT-MANUAL-LOAD.md) (the
firmware loads it). The steps below are the short version, for adding openclb to an existing project.

Tested with MPLAB X v6.35's build tools (`prjMakefilesGenerator` + `make`) and XC8 v4.00: the five button → CLB → LED
projects in `examples\mplabx\`, and a pre-build step on Microchip's PIC16F13145 dice example.

1. **Generate the files once**, before opening the project, from the project's root folder:
   ```
   openclb build clb\design.v --device PIC16F13145 -o clb
   openclb drivers --device PIC16F13145 -o .
   ```
   MPLAB X will not open a project that refers to a missing file.
2. **Add them to the project:** `clb\bitstream.c` and the driver (`clb16.c` or `clb_loader.c`) to Source Files; the
   headers to Header Files if you like. In your `main.c`: `#include "clb/clb_output_mappings.h"` and the driver header.
3. **If the project was made with MCC's CLB module**, remove MCC's `clbBitstream.S` from the project. MCC's `clb1.c`
   may stay for the build, but load the CLB with the openclb driver, not `CLB1_Initialize()`: see 2.6.
4. **Optional: rebuild the bitstream on every build.** Project Properties → Building → tick *Execute this line before
   build*. The command runs in the `.X` folder:
   ```
   openclb build ../clb/design.v --device PIC16F13145 -o ../clb
   ```
   It takes a second or two. When nothing changed, `bitstream.c` keeps its time stamp, so nothing is recompiled.
   If `openclb` is not on MPLAB X's PATH, give its full path, e.g.
   `C:\Users\<you>\AppData\Local\Programs\openclb\openclb.exe` (installer, per user), or a path relative to the `.X`
   folder for a copy in the project (`tools/openclb/openclb.exe`, or `../tools/openclb/openclb.exe` when the
   `.X` folder sits inside the project). Restart MPLAB X after changing PATH.
   If the design has an error, the step fails and stops the build, with openclb's message in the build output.

**About the pre-build step**

- **What it does.** MPLAB X runs the line before every build, in the `.X` folder (on Windows under `cmd.exe`), and
  stops the build if it fails. MPLAB X doesn't know that `bitstream.c` comes from the Verilog, so the step runs every
  time, not only when a `.v` file changed. That is cheap: a build takes a second or two, and openclb rewrites
  `bitstream.c` and the header only when their content changes, so an unchanged design recompiles nothing.
- **Paths** in the line are relative to the `.X` folder. Forward slashes work, also for the program itself
  (`tools/openclb/openclb.exe`). Quote a path that contains spaces.
- **You don't need it.** Without the step, run `openclb build` yourself after changing the Verilog and commit the
  result; the project then builds on any machine, with or without openclb. With the step, every machine that builds
  the project needs openclb.
- **Every machine regenerates the bitstream.** The same openclb version and inputs always give the same bitstream,
  but a different version can place the design differently, and so can a wheel install that picked up a newer Yosys
  from PyPI (the installer, the portable zip and the offline zip pin it). Both placements pass openclb's simulation
  check, but a design near its speed limit can pass on the chip with one and fail with the other (seen at 32 MHz on a
  PIC16F13276). For a team, either copy the portable exe into the project and call it by its relative path, so
  everyone uses the same version, or leave the step off and commit the generated files.
- **Choose one place for the options.** The line must give the same `--device`, `--symbol`, `--autoload` and
  `--format` as the files your firmware expects; a mismatch shows up as a compile or link error, or as a CLB that
  doesn't load.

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

### 2.5 VS Code with the MPLAB extensions

Tested with the MPLAB extensions' CMake/Ninja build (CMake 4.5, Ninja 1.13, XC8 v4.00) on a PIC18F56Q35 project.

1. Run `openclb build` and `openclb drivers` once, as in 2.4, then add `clb/bitstream.c` and the driver `.c` to the
   project as ordinary source files.
2. Optional, to rebuild the bitstream when the Verilog changes: create `user.cmake` next to the generated
   `cmake/<project>/<configuration>/CMakeLists.txt`. The extension includes this file and never overwrites it:
   ```cmake
   # openclb: rebuild the CLB bitstream when the Verilog changes
   find_program(OPENCLB openclb REQUIRED)
   set(CLB_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../../../clb")
   cmake_path(NORMAL_PATH CLB_DIR)
   file(GLOB CLB_SOURCES CONFIGURE_DEPENDS "${CLB_DIR}/*.v" "${CLB_DIR}/*.sv")
   add_custom_command(
       OUTPUT  "${CLB_DIR}/bitstream.c" "${CLB_DIR}/clb_output_mappings.h"
       COMMAND "${OPENCLB}" build ${CLB_SOURCES} --device PIC18F56Q35 -o "${CLB_DIR}"
       DEPENDS ${CLB_SOURCES}
       COMMENT "openclb: Verilog -> CLB bitstream"
       VERBATIM)
   ```
   `../../../clb` is the `clb` folder in the project root. If `openclb` is not on PATH, add
   `HINTS "<folder of openclb.exe>"` to `find_program`. With `--format S`, the OUTPUT is `"${CLB_DIR}/bitstream.S"`.
   Don't use `target_sources` for it: the extension randomises the target name, and XC8's rules wouldn't apply.

The bitstream is rebuilt only when a `.v` file changes. If the new bitstream is identical, nothing is recompiled.
A design error fails the build with openclb's message.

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

Windows has a 260-character path limit. XC8 fails with *"unable to redirect stdout"* when the project folder is
nested so deeply that its object paths go past it. This affects any XC8 project, not only openclb.

### 2.6 Firmware

Include the header, then load and enable the CLB with the openclb driver (`openclb drivers`):

PIC18-Q35 (`clb_loader.c/.h`):
```c
#include "clb/clb_output_mappings.h"   // declares start_clb_config
#include "clb_loader.h"
CLB_Load((uint32_t)&start_clb_config, clbclk, NULL);    // loads; the CLB is left disabled
/* PPS, interrupts ... */
CLBCONbits.CLBEN = 1;
```
PIC16F131xx/132xx (`clb16.c/.h`):
```c
#include "clb/clb_output_mappings.h"
#include "clb16.h"
CLB16_Start(CLB16_ADDR(start_clb_config), CLB16_CLK_HFINTOSC);
```
With `--format S`, declare the label yourself instead of including the declaration: `extern uint32_t start_clb_config;`
(PIC18) or `extern uint16_t start_clb_config;` (PIC16). The header's placement notes still apply.

Use these loaders, not the one MCC generates.
- MCC's `clb1.c` (`CLB1_Configure(&start_clb_config)`) links with an openclb `bitstream.S`. The dice example was built
  that way and checked in simulation only.
- But it doesn't load on the boards. The scan needs `CRCCON0.CRCEN = 1` and `CRCGO = 1`, and MCC's code runs it with
  both off: in the dice project `CLB1_Initialize()` runs before `CRC_Initialize()`, which leaves CRCEN off anyway.
- Nothing loads then, not even Microchip's own bitstreams. On the Q35, MCC's load sequence stalled.

`clb_output_mappings.h` also lists where output enables and peripheral signals were placed, with the firmware line for
each (e.g. `CLB16_SetOutputEnable(3, CLB16_OE_BLE(7));`).

### 2.7 Writing the Verilog

The top module (default `main`, set with `--top`) uses the CLB Synthesizer's port names. Inputs are
`<SOURCE>_<sync|async|posedge|negedge>`, for example `CLBIN0PPS_sync` or `CLBSWIN3_sync` (PIC16), and
`CLBINL0_sync` or `TMR0_overflow_posedge` (PIC18-Q35). Outputs:

- PIC16: `PPS_OUT<n>`, `PPS_OE<n>`, `CLB_IRQ<n>` and, on the PIC16F132xx, `CLBSWOUT<k>`
- PIC18-Q35: `CLBOUTL<n>_async`, `CLBOUTH<n>_sync`, `CLBSWOUTL<n>_sync` and `CLB_IRQ<n>`

An input called `CLK` is the CLB clock. On the PIC16 the hardware counter is the `CLB_COUNTER` cell, and the clock
divider is the attribute `(* syscfg.clkdiv.DIV4 *)` on the top module (or `--clkdiv 4`). On the PIC18-Q35 the
divider is set in firmware (CLBCLK / CLBDIV), not in the bitstream.

**Choosing an output's BLE yourself (PIC16, since 0.1.4):** put `(* clb_ble = N *)` on the output port. The BLE
that drives that output is then BLE N.
```verilog
(* clb_ble = 7 *)      output PPS_OE3;    // the output enable of PPS_OUT3 comes from BLE 7
(* clb_ble = "auto" *) output PPS_OE4;    // the placer chooses (the same as no attribute)
```
- Without the attribute, or with `"auto"`, the placer chooses as before.
- N must be a BLE the chip allows for that output, or the build stops and lists the allowed BLEs:
  - `PPS_OEn` on the PIC16F131xx: 3, 7, … 31;
  - `PPS_OUTn`: 4n to 4n+3;
  - `CLB_IRQk`: 8k to 8k+7;
  - on the PIC16F132xx, `PPS_OEn` and `CLBSWOUTk`: rows 1–7 of their column.
- Two outputs can share a BLE only if they're the same signal.
- If the BLE's logic can't sit there, the placer puts a pass-through BLE at N.
- `clb_output_mappings.h` marks the output as fixed.

This matters most for `PPS_OEn` on the PIC16F131xx, where the firmware selects the BLE
(`CLB16_SetOutputEnable(n, CLB16_OE_BLE(7))`). With the attribute, the firmware no longer has to take it from
the header.

Tested on the boards (2026-11-27) with test 5's `placed.v`, all eight `PPS_OEn` fixed to BLEs that differ from the
placer's own choice in every position:
- **PIC16F13145:** BLEs 7, 11, … 31, 3. The pin follows the enable in all 30 rounds, with 0 mismatches.
- **PIC16F13276:** 0 mismatches, every round identical to the committed log.

### 2.8 What `bitstream.c` contains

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

**Why the PIC16 needs the function form** (checked with XC8 v4.00 on the PIC16F13145 and PIC16F13276):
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

**Board results for the C form:**
- **Q35 array form** (2026-11-27): the BMC loopback, 12/12 frames, from the array at 0x4FBC; `--autoload 0xFB00`,
  the counter advances about 120 per 20 ms; the MPLAB X button example `pic18f56q35-button-load`, LED0 follows SW0.
- **PIC16 function form** (2026-11-27): the PIC16F13145 quadrature decoder, 24 runs with 0 silent errors (exact to
  130 ns); `--autoload 0x3F00` on the PIC16F13276, loaded at reset (CLBSWOUT advancing about 104 per 20 ms; the
  control run with `CLBSU = OFF` stays at 0).
- Earlier forms passed too: the 2026-11-26 file-scope `asm` form (PIC16F13145 quadrature decoder, Q35 BMC loopback
  11/11 and 9/9 frames) and the function form on the Q35 (10/10 frames at the unaligned address 0xFB5A).

### 2.9 Automatic CLB configuration at start-up: `--autoload ADDR`

The PIC18-Q35 and the PIC16F132xx can load the CLB by themselves at reset, before any code runs. The PIC16F131xx
cannot, and `--autoload` refuses it.

**PIC16F131xx (PIC16F13113 … PIC16F13145): no start-up loading.** These chips have no `CLBSU`, `CPUHALT` or `CLBSA`
configuration bits, so there is no hardware loader to point at a bitstream. The firmware loads it instead, as in 2.6:
call `CLB16_Start(CLB16_ADDR(start_<sym>), …)` early in `main()`, then set up the PPS pins and enable the CLB. Until
then the CLB does nothing, and the pins it will drive are still inputs, as after any reset. If the outside world must
see a defined level from power-up, give those lines pull-up or pull-down resistors, or choose a PIC16F132xx or
PIC18-Q35, where the CLB is configured before the first instruction runs. The `examples\mplabx\` folder therefore has
only an explicit-load project for the PIC16F13145, and
[HOWTO-MPLABX-CREATE-NEW-PROJECT-MANUAL-LOAD.md](examples/mplabx/HOWTO-MPLABX-CREATE-NEW-PROJECT-MANUAL-LOAD.md) walks
through building one from an empty MPLAB X project.

`openclb build ... --autoload ADDR` places the bitstream at exactly ADDR: in `bitstream.c` `__at(ADDR)` on the array
(Q35) or on the function (PIC16), in `bitstream.S` an absolute psect with `ORG ADDR`.
- ADDR must be a multiple of 0x100, because the chip loads from `CLBSA × 256`.
- It is a byte address on the PIC18 and a word address on the PIC16.
- The build also adds `CLB_AUTOLOAD_ADDR` and `CLB_AUTOLOAD_CLBSA` to `clb_output_mappings.h`, with the configuration
  lines to use.
- **It writes 8 zero words straight after `_end_<sym>`**, in the same object, so the linker can't put anything else
  there. They end the start-up image: see "Why the zero words" below. They aren't part of the bitstream:
  `_end_<sym>`, `<SYM>_WORDS` and `<SYM>_SIZE` still count only the bitstream words.

Suggested addresses, the top of program memory but clear of the Storage Area Flash:

| Device | Address | Bitstream | Zero words | CLBSA |
|---|---|---|---|---|
| PIC18F56Q35 | 0xFB00 | bytes 0xFB00–0xFE43 | 0xFE44–0xFE53 | 0xFB |
| PIC16F13276 | 0x3F00 | words 0x3F00–0x3F6B | 0x3F6C–0x3F73 | 0x3F |

Firmware:
```c
#pragma config CLBSU = ON      // configure the CLB from CLBSA * 256 at start-up
#pragma config CPUHALT = OFF   // then run the CPU normally
#pragma config CLBSA = 0xFB    // = CLB_AUTOLOAD_CLBSA
```
Put these where the other configuration bits are; in an MCC project that is `config_bits.c`, since XC8 rejects a
setting made twice.

The firmware then **does not load the bitstream**: no `CLB_Load` / `CLB16_Start`. It still sets the CLB clock
(`CLBCLK`, or `CLB16_SetClock`), the PPS pins and the other CLB registers, and then sets the CLBCON enable bit
(`CLBCONbits.CLBEN = 1`, or `CLB16_Enable()`). That is the datasheets' "Automatic Configuration on Start-Up and CPU
Executes Code" mode. The mode with `CPUHALT = ON`, where the CPU never runs, is not supported. A complete autoload
project, from an empty MPLAB X project to a programmed board, is in
[HOWTO-MPLABX-CREATE-NEW-PROJECT-AUTOLOAD.md](examples/mplabx/HOWTO-MPLABX-CREATE-NEW-PROJECT-AUTOLOAD.md).

**Why the zero words.** The start-up state machine loads "the CLB, along with any other (user-defined) peripherals"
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

Tested on the boards (2026-11-27) with an 8-bit counter on the software outputs; the firmware only sets the clock and
enables the CLB:
- **PIC18F56Q35** at 0xFB00, `.S` and `.c`, with the zero words: the counter advances about 120 counts per 20 ms on
  LFINTOSC. Erased flash or junk in place of the zero words makes no difference.
- **PIC16F13276** at word 0x3F00, `.c` and `.S`, with the zero words: about 104 counts per 20 ms. This includes a
  build where string constants follow straight after the zero words. Without the zero words the same build never
  starts.
- **Control:** the same firmware with `CLBSU = OFF` reads 0, as expected, since nothing loads the CLB.

## 3. Command reference

No command needs the internet.

```
NAME
    openclb - offline Verilog to CLB bitstream for PIC18-Q35 and PIC16F131xx/132xx

SYNOPSIS
    openclb build INPUT... [-d DEVICE] [-o OUT] [--format c|S] [--symbol SYM] [--top TOP]
                  [--autoload ADDR] [--seed N] [--clkdiv N] [--fclb MHZ] [--keep]
    openclb drivers -d DEVICE [-o OUT]
    openclb devices
    openclb selftest
    openclb --version
    openclb [COMMAND] -h | --help
```

**DESCRIPTION**

`openclb build` synthesizes the design with Yosys (WebAssembly, bundled), places and routes it, assembles the
bitstream, checks the bitstream against the synthesized netlist in a simulator for 5000 cycles, prints a summary, the
placement notes and the timing estimate, and writes the output files. A file whose content has not changed is left
untouched, so incremental builds stay incremental.

**INPUT**

One or more `.v` / `.sv` files, a folder (all `.v` / `.sv` files in it), or a single `.clb` file from the MPLAB CLB
Synthesizer. A `.clb` file names its device, so `--device` is optional for it; its clock divider is used too.

**COMMANDS**

| Command | What it does |
|---|---|
| `build` | Verilog or `.clb` → `bitstream.c` (or `.S`) and `clb_output_mappings.h` |
| `drivers` | copies the device's C loader into OUT: `clb_loader.c/.h` (PIC18-Q35) or `clb16.c/.h` (PIC16) |
| `devices` | lists the supported families |
| `selftest` | builds a small design for each family and checks it in simulation; prints PASS/FAIL per family |

**OPTIONS for `build`**

| Option | Default | Meaning |
|---|---|---|
| `-d`, `--device DEVICE` | from a `.clb` file; else required | MPLAB device or family name, any case, with or without `PIC`: `PIC18F56Q35` (any `18F…Q35`), `PIC16F13145` (any `16F131xx`), `PIC16F13276` (any `16F132xx`), or a family name from `openclb devices` |
| `-o`, `--out OUT` | `clb-out` next to the first input | output folder, created if needed |
| `--format c\|S` | `c` (since 0.1.5) | `c`: `bitstream.c`, a C file for XC8 (2.3, 2.8). `S`: `bitstream.S`, the MCC-style assembler file. A build removes the other format's file if openclb wrote it |
| `--symbol SYM` | `clb_config` | name stem of the bitstream: `start_SYM` / `end_SYM` in C (`_start_SYM` / `_end_SYM` in assembler), and `SYM_WORDS` / `SYM_SIZE` (upper case) in the header. Give each bitstream its own to link several into one firmware |
| `--top TOP` | `main` (or the `.clb` file's) | top module |
| `--autoload ADDR` | off | PIC18-Q35 and PIC16F132xx: place the bitstream at ADDR for start-up configuration, followed by 8 zero words (2.9). ADDR is a multiple of 0x100: bytes on the PIC18, words on the PIC16. Decimal or `0x` hex |
| `--seed N` | 1 | placement seed. Different seeds give different, equally checked placements |
| `--clkdiv N` | the design's `syscfg.clkdiv` attribute | PIC16 CLB clock divider: 1, 2, 4, … 128. On the PIC18-Q35 the divider is set in firmware, and the option only prints a note |
| `--fclb MHZ` | none | PIC16: the CLB clock source in MHz; warns when the estimated logic delay is too slow for it |
| `--keep` | off | also write the record files (below). Without it, record files left by an earlier openclb build are removed |

**OPTIONS for `drivers`:** `-d DEVICE` (required), `-o OUT` (default: the current folder).

**FILES** written by `build` to OUT:

| File | When | Contents |
|---|---|---|
| `bitstream.c` | default | the bitstream as C (2.8) |
| `bitstream.S` | `--format S` | the bitstream as XC8 assembler, labels `_start_SYM` / `_end_SYM` as in MCC |
| `clb_output_mappings.h` | always | where output enables and peripheral signals were placed, with the firmware line for each; with `bitstream.c` the declarations of `start_SYM` / `end_SYM`; with `--autoload` `CLB_AUTOLOAD_ADDR` / `CLB_AUTOLOAD_CLBSA` |
| `out.fasm` | `--keep` | the result of place and route, one configuration setting per line; compare two to see whether a rebuild changed the placement |
| `bitstream.json` | `--keep` | the bitstream words in machine-readable form, for the simulator and the check tools |
| `timing.txt` | `--keep` | the timing estimate that the build prints |
| `synth.json`, `yosys.log` | `--keep` | Yosys's netlist and log |

A build without `--keep` removes those record files only if it recognises them as openclb's; any other file of the
same name is reported and left alone.

**EXIT STATUS:** 0 success; 1 a design error, a failed self-check, a Yosys error, a missing file or a failed
`selftest`; 2 a command-line error or no command.

**EXAMPLES**
```
openclb build clb\design.v -d PIC18F56Q35 -o clb                       bitstream.c + header
openclb build clb -d PIC16F13145 -o clb --symbol clb_quad --clkdiv 2   every .v in clb\, own symbol
openclb build design.clb -o out                                        a CLB Synthesizer project
openclb build clb\auto.v -d PIC16F13276 -o clb --autoload 0x3F00       loaded by the chip at reset
openclb build clb\design.v -d PIC18F56Q35 -o clb --format S            MCC-style bitstream.S
openclb drivers -d PIC16F13276 -o .                                    clb16.c / clb16.h
```

## 4. Build openclb from source

For working on openclb itself or making the release files. Run from a clone of this repository with Python 3.9 or
later.

| Step | Command | Writes | Internet? |
|---|---|---|---|
| Development install | `pip install -e .` | an editable install: source changes take effect at once | Yes: fetches setuptools and the dependencies. Without internet: install the dependencies from the offline zip first, have setuptools and wheel installed, then `pip install --no-build-isolation --no-deps -e .` |
| Wheel and offline zip | `python tools/build_dist.py` | `dist/openclb-<ver>-py3-none-any.whl`, `dist/openclb-<ver>-offline.zip` | Yes: downloads the pinned dependency wheels for every platform into `dist/wheels`. `--skip-download` reuses them and needs no internet |
| Windows exe zip | `python tools/build_exe.py` | `dist/openclb-<ver>-win64.zip` | No, once PyInstaller is installed (`pip install pyinstaller` needs internet) |
| Windows installer | `python tools/build_installer.py` | `dist/openclb-<ver>-win64-setup.exe`, from the exe zip | No, once Inno Setup 6 is installed (`winget install JRSoftware.InnoSetup` needs internet) |

Notes:
- `build_exe.py` takes `OPENCLB_EXE_WORK` for PyInstaller's work folder: put it outside OneDrive, whose sync can lock
  it ("Access is denied").
- The installer script is `tools/installer/openclb.iss`. Keep its `AppId`: that is how a newer installer finds the
  older install. `build_installer.py` finds `ISCC.exe` on PATH, in the usual Inno Setup folders, or through `ISCC`.
- `dist/` is not kept in git. The release files are attached to each GitHub release.

To publish a version: set it in `pyproject.toml` and `src/openclb/__init__.py`, add its section to `CHANGELOG.md`,
rebuild `dist/`, commit, tag `v<ver>` and push the tag, then create a release from the tag and attach the four files.
Update the version and links in section 1. Publishing needs the internet.

`tests/` holds the equivalence tests against the original JavaScript tools and the vendor samples. Those are not
included in the package.

## 5. Regression commands (developers)

None of these needs the internet.

`python -m openclb.regress <command>` runs the regressions of the original JavaScript tools (in `clb-re`) without
Node.js. Each prints the same report as its JS original; only the timings differ. The commands read the vendor samples
from `clb-re`. Give its location with `--clb-re DIR` before the command, or set `CLB_RE`. Each command exits with
status 1 if any check fails.

| Command | JS original (in `clb-re`) |
|---|---|
| `assemble --verify [samplesDir]` | `node tools/assemble.js --verify` |
| `run --selftest [samplesDir]` | `node frontend/run.js --selftest` |
| `threeway [namePrefix]` | `node frontend/threeway.js` |
| `synth --selftest` | `node frontend/synth.mjs --selftest` |
| `timing --measured-check` | `node frontend/timing.js --measured-check` |
| `assemble16 --verify [dir]` | `node tools/assemble16.js --verify` |
| `check16 [dir] [--cycles N] [--only X]` | `node frontend16/check16.js` |
| `check16 --dump <file or dir>` | `node frontend16/check16.js --dump` |
| `check16 --compare <bitstream> <sample dir> [--cycles N]` | `node frontend16/check16.js --compare` |
| `check16 --mutate [sample ...] [--cycles N]` | `node frontend16/check16.js --mutate` |
| `run16 --selftest [dir]` | `node frontend16/run16.js --selftest` |
| `synth16 --selftest [dir]` | `node frontend16/synth16.mjs --selftest` |
| `timing16 --selftest / --measured-check / --calibrate [dir]` | `node frontend16/timing16.js` (same options) |
| `all` | every default regression above, PIC16 ones on both sample sets, then a summary |

- The Q35 `samplesDir` is the folder that contains `unzipped`. Its default is `clb-re/samples`.
- The PIC16 `dir` defaults to `clb-re/samples-16f13145/unzipped`. For the PIC16F13276 samples, give
  `clb-re/samples-16f13276/unzipped`.
- `synth` and `synth16` use the pip Yosys (0.71), whose netlists differ from those of the npm Yosys build that the JS
  uses. Only PASS/FAIL per design and the totals are expected to agree; BLE counts may differ (at present they
  agree too).
