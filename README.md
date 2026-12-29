# openclb

Offline Verilog → bitstream tool for the Configurable Logic Block (CLB) in Microchip's PIC18-Q35, PIC16F131xx and
PIC16F132xx microcontrollers. It also builds `.clb` design files made with Microchip's CLB Synthesizer (3.7).

**Contents**

1. [What is openclb?](#1-what-is-openclb)
2. [Install openclb](#2-install-openclb)
3. [Using openclb in your MPLAB X or VS Code project](#3-using-openclb-in-your-mplab-x-or-vs-code-project)
4. [Command reference](#4-command-reference)
5. [Build openclb from source](#5-build-openclb-from-source)
6. [Regression commands (developers)](#6-regression-commands-developers)

Also: [REFERENCE.md](REFERENCE.md) (background and test records) and [CHANGELOG.md](CHANGELOG.md) (what changed in
each version).

## 1. What is openclb?

openclb turns a CLB design written in Verilog into the bitstream that configures the CLB, without Microchip's online
CLB Synthesizer and without an internet connection. It synthesizes the design with Yosys, which runs as WebAssembly
(pip package `yowasp-yosys`), then places, routes and assembles the bitstream and writes it as a C file for XC8, with a
header for your firmware and a small driver that loads it into the CLB. It is a command-line tool that fits into MPLAB X
and VS Code (MPLAB extensions) projects. Nothing else needs installing: no native Yosys, Node.js or Microchip tools.

**You describe the CLB design in Verilog.** openclb has no schematic capture or other graphical editor. It also accepts
a `.clb` design file, which only Microchip's online CLB Synthesizer makes (in a web browser, or through MCC's CLB
module in MPLAB X or VS Code, which use the same online tool). A design drawn there can then be built offline with
openclb (3.7).

**Supported chips:**

| Family | Devices | Bitstream | How the CLB is loaded | Hardware counter |
|---|---|---|---|---|
| PIC18-Q35 | PIC18F24/25/26/44/45/46/54/55/56Q35 | 418 words | manual load by the firmware, or optionally at start-up (`--autoload`) | none |
| PIC16F131xx | PIC16F13113/14/15, 13123/24/25, 13143/44/45 | 102 words | **manual load only**: no start-up loading | one, 3-bit (3.5) |
| PIC16F132xx | PIC16F13214/15, 13224/25/26, 13244/45/46, 13254/55/56, 13274/75/76 | 108 words | manual load by the firmware, or optionally at start-up (`--autoload`) | one, 3-bit (3.5) |

All 32 parts are supported: each is built for and compiled with its driver by `tests/all_devices.py`, and `openclb
devices` lists them with their pins and flash size. Run on hardware: the PIC18F56Q35, PIC16F13145 and PIC16F13276
(everything here) and the PIC16F13246 (loading, pin outputs and enables, `CLBSWOUTL`, Sleep). The other 28 have not
been tried on a chip.

Manual load works on every chip: the firmware loads the bitstream with the openclb driver (3.4). Loading the CLB at
start-up, before any code runs, is an option on the PIC18-Q35 and the PIC16F132xx only; the PIC16F131xx (e.g. the
PIC16F13145) has no start-up loader (3.6).

**What it is not:** openclb is built on a reverse-engineered description of the bitstream. It is not a Microchip
product and Microchip does not support it. Every build checks its bitstream against the synthesized netlist in a
simulator, but the simulator models are reverse-engineered too, so test designs on the hardware. MIT license (see
LICENSE).

**Tested on Windows only** (Windows 11, x64). The Linux and macOS parts of the offline zip and the wheel are built for
those systems but have never been run there, and neither has MPLAB X on them.

**Where the internet is needed:**

| Task | Internet? |
|---|---|
| Install from the Windows installer, the portable zip or the offline zip | No (only to download the file) |
| Install from the wheel | Yes: pip fetches Yosys and the other dependencies from PyPI |
| Use openclb (`build`, `drivers`, `devices`, `selftest`), in a terminal, MPLAB X or VS Code | **Never.** Yosys runs locally as WebAssembly; nothing is fetched or sent |
| Make or edit a `.clb` design (optional; 3.7) | Yes, but that is Microchip's online CLB Synthesizer, not openclb: openclb then builds the `.clb` offline |
| Build openclb from source | Yes, to fetch the build tools and the dependency wheels, except where noted in section 5 |

## 2. Install openclb

Download one of the install files from the
[v0.1.10 release](https://github.com/nezbrun/openclb/releases/tag/v0.1.10) (all versions:
[Releases](https://github.com/nezbrun/openclb/releases)):

| File | Size | Needs | Internet when installing |
|---|---|---|---|
| [openclb-0.1.10-win64-setup.exe](https://github.com/nezbrun/openclb/releases/download/v0.1.10/openclb-0.1.10-win64-setup.exe) | 25 MB | Windows x64; no Python | No |
| [openclb-0.1.10-win64.zip](https://github.com/nezbrun/openclb/releases/download/v0.1.10/openclb-0.1.10-win64.zip) | 35 MB | Windows x64; no Python | No |
| [openclb-0.1.10-offline.zip](https://github.com/nezbrun/openclb/releases/download/v0.1.10/openclb-0.1.10-offline.zip) | 63 MB | Python 3.9 or later (Windows, Linux, macOS) | No |
| [openclb-0.1.10-py3-none-any.whl](https://github.com/nezbrun/openclb/releases/download/v0.1.10/openclb-0.1.10-py3-none-any.whl) | 125 KB | Python 3.9 or later | Yes (PyPI) |

> **Upgrading from 0.1.4 or earlier:** 0.1.5 writes `bitstream.c` by default, where earlier versions wrote
> `bitstream.S` unless you gave `--format c`. Add `--format S` to keep a project on the assembler file (see 3.3).

**Windows installer** (recommended on Windows). Run it.
- It installs for you only (no administrator rights, in `%LOCALAPPDATA%\Programs\openclb`) or, if you choose, for all
  users (Program Files).
- "Add openclb to the PATH" is ticked by default. Restart MPLAB X, VS Code and open terminals afterwards so they see
  the new PATH.
- Uninstall from Windows' Installed apps; that takes the PATH entry out again. A newer installer replaces an older
  install in place.
- Silent install: `openclb-0.1.10-win64-setup.exe /VERYSILENT /CURRENTUSER /TASKS="addtopath"`.

**Windows portable zip.** Unzip it to a folder without spaces (e.g. `C:\Tools\openclb`), then put the
`openclb-0.1.10-win64` folder on PATH (then restart MPLAB X and VS Code, see below) or call `openclb.exe` by its
full path. It holds the same files as the installer and writes nothing outside its folder. For a team, you can copy
the folder into the project (e.g. `tools\openclb\`), so everyone builds with the same version.

**Offline zip** (any OS with Python). Unzip it, then run `install.bat` (Windows) or `install.sh` (Linux, macOS). It
holds the openclb wheel and every dependency wheel, including wasmtime for Windows x64, Linux x64/arm64 and macOS
x64/arm64, and pip runs with `--no-index`, so nothing is downloaded. Tested on Windows only: `install.sh` and the
Linux and macOS wheels have not been tried.

**Wheel.** `pip install openclb-0.1.10-py3-none-any.whl` fetches `yowasp-yosys` and its dependencies from PyPI. It is
pure Python, so it should install anywhere Python and those dependencies do, but it has been tested on Windows only.

The installer and the exe are not signed, so SmartScreen ("Windows protected your PC": choose More info, then Run
anyway) or antivirus may warn the first time.

**Restart MPLAB X and VS Code after installing.** Programs read PATH only when they start, so MPLAB X, VS Code
(including its terminals) and any command windows that were already open won't find `openclb` until you close and
reopen them. This applies to every install that puts openclb on PATH: the installer, the portable zip once its folder
is on PATH, and the offline zip or wheel when Python's `Scripts` folder was added to PATH. Until then:
- MPLAB X's pre-build step stops with `process_begin: CreateProcess(NULL, openclb build …) failed`;
- the VS Code build stops with `Could not find OPENCLB using the following names: openclb`;
- a terminal says `'openclb' is not recognized as an internal or external command`.

**Check the install:** `openclb selftest` builds one design per family and checks each in simulation (3/3 PASS).
`openclb --version` prints the version.

## 3. Using openclb in your MPLAB X or VS Code project

Nothing in this section needs the internet: openclb builds offline, and the MPLAB tools build the firmware as usual.

### 3.1 Start here

New to openclb? Don't read this whole section first: pick your IDE below, start from a project that works, then come
back to the rest as reference. Both IDEs build the same bare-metal (no MCC) button → CLB → LED design with the same code.

**Designs are written in Verilog.** openclb has no schematic capture or other graphical editor: you describe the
CLB logic in Verilog (3.5), or import a `.clb` file made with Microchip's online CLB Synthesizer (3.7).

**Which loading method?** In an *autoload* project the chip loads the CLB by itself at reset (PIC18F56Q35,
PIC16F13276). In a *manual-load* project the firmware loads it with the openclb driver at the start of `main()` (all
three chips, and the only way on the PIC16F13145). If unsure, start with manual load.

#### MPLAB X

- **New project, step by step** (from the New Project wizard to a programmed board):
  - [HOWTO-MPLABX-CREATE-NEW-PROJECT-AUTOLOAD.md](examples/mplabx/HOWTO-MPLABX-CREATE-NEW-PROJECT-AUTOLOAD.md)
  - [HOWTO-MPLABX-CREATE-NEW-PROJECT-MANUAL-LOAD.md](examples/mplabx/HOWTO-MPLABX-CREATE-NEW-PROJECT-MANUAL-LOAD.md)
- **Existing project:** [HOWTO-MPLABX-ADD-TO-EXISTING-PROJECT.md](examples/mplabx/HOWTO-MPLABX-ADD-TO-EXISTING-PROJECT.md)
- **Ready-made projects:** `examples\mplabx\` has five bare-metal MPLAB X projects (no MCC), one per board and loading
  method: autoload and manual load for the PIC18F56Q35 and the PIC16F13276, manual load for the PIC16F13145. Open the
  `.X` folder and build. They build with MPLAB X's tools as they are, in the production and debug images, and all five
  pass on the boards (2026-11-27); a debug session in the IDE wasn't tried. Each runs openclb as a pre-build step, so
  editing `clb\button.v` and building again is enough; building them therefore needs openclb on PATH.
  `make_projects.py` regenerates them.

#### VS Code with the MPLAB extensions

- **New project, step by step** (from the extension's New Project command to a programmed board):
  - [HOWTO-VSCODE-CREATE-NEW-PROJECT-AUTOLOAD.md](examples/vscode/HOWTO-VSCODE-CREATE-NEW-PROJECT-AUTOLOAD.md)
  - [HOWTO-VSCODE-CREATE-NEW-PROJECT-MANUAL-LOAD.md](examples/vscode/HOWTO-VSCODE-CREATE-NEW-PROJECT-MANUAL-LOAD.md)
- **Existing project:** [HOWTO-VSCODE-ADD-TO-EXISTING-PROJECT.md](examples/vscode/HOWTO-VSCODE-ADD-TO-EXISTING-PROJECT.md)
- **Ready-made projects:** `examples\vscode\` has the same five projects as `examples\mplabx\`, with the same code,
  as bare-metal VS Code projects (no MCC) for the MPLAB extensions. Open a project folder in VS Code; the extension reads its
  `.vscode\<name>.mplab.json` and generates the CMake files. Each has a `user.cmake` that reruns openclb when
  `clb\button.v` changes, so building them needs openclb on PATH. The five build with the MPLAB extensions' CMake 4.5 and Ninja 1.13 (with the CMake files the extension generates
  recreated for the test) and the openclb 0.1.6 exe, and each hex is byte-identical to its MPLAB X twin's, which
  passes on the board (2026-11-28). Opening them in the extension itself wasn't tried.
  `make_projects.py` there regenerates them from the MPLAB X projects.

#### Either IDE

- **More designs:** `examples\c-bitstreams\` has five (Q35, PIC16F13145, PIC16F13276, including an `--autoload` build),
  each with its Verilog source, its generated `bitstream.c` and, for the board-tested ones, the test firmware.

The rest of this section is reference:
- 3.2 shows how the pieces fit together;
- 3.4 and 3.5 cover the firmware and the Verilog;
- 3.3 and 3.6 are background: why the output is C, and loading the CLB at start-up;
- 3.7 is for designs made with Microchip's CLB Synthesizer (`.clb` files).

Deeper background (what `bitstream.c` holds and why, why the autoload needs zero words, why MCC's loader fails) and the
test records are in [REFERENCE.md](REFERENCE.md).

### 3.2 The idea

Put your CLB design (Verilog) in a folder of the project, e.g. `clb\design.v`. openclb turns it into two files that
you add to the project like any other source:

```
openclb build clb\design.v --device PIC18F56Q35 -o clb
  -> clb\bitstream.c            the bitstream, as C (add it to Source Files)
  -> clb\clb_output_mappings.h  declarations and placement notes (include it in your firmware)
openclb drivers --device PIC18F56Q35 -o .
  -> clb_loader.c / .h          the loader that copies the bitstream into the CLB (once per project)
```

The Verilog is the only one of these you edit. `bitstream.c` and `clb_output_mappings.h` are generated, and their
first lines say so:
```
/* CLB bitstream for PIC18F56Q35 family. Generated by openclb from design.v.
   DO NOT EDIT: change the Verilog and rebuild (openclb build). */
```
The next `openclb build` rewrites them. (In MPLAB X, keep the `.v` file under Important Files, as the example projects
do.) Your firmware includes the header and calls the loader (see 3.4). You can run `openclb build` by hand whenever the
Verilog changes and commit the result, or let the project run it before every build (the guides in 3.1 show how).

**Commit the generated files** either way. A different openclb version or `--seed` can place the design differently.
Both placements are checked in simulation, but a design close to its timing limit can pass on the chip with one
placement and fail with another (seen at 32 MHz on a PIC16F13276). Regenerate deliberately and retest on the board.

### 3.3 Why `bitstream.c` and not `bitstream.S`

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

How the C form works on each chip: [REFERENCE.md](REFERENCE.md#what-bitstreamc-contains).

### 3.4 Firmware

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

Use these loaders, not the one MCC generates: MCC's `clb1.c` links with an openclb bitstream but doesn't load it on
the boards ([REFERENCE.md](REFERENCE.md#why-mccs-loader-doesnt-load)).

`clb_output_mappings.h` also lists where output enables and peripheral signals were placed, with the firmware line for
each (e.g. `CLB16_SetOutputEnable(3, CLB16_OE_BLE(7));`).

It also has a `#define` for every output of the design, which need no driver header:

| Output | PIC16 | PIC18-Q35 |
|---|---|---|
| pin, value for `RxyPPS` | `CLB_PPS_OUTn_RXYPPS` | `CLB_CLBOUTLn_RXYPPS`, `…OUTHn…` |
| output enable, value for `TRISxyPPS` (3.8) | PIC16F132xx: `CLB_PPS_OEn_TRISPPS` | `CLB_CLBOUTLn_TRISPPS`; for a `TRISCn` port `CLB_TRISCn_TRISPPS` |
| software output, bit number | PIC16F132xx: `CLB_SWOUTk_BIT` (in `CLBSWOUTH:L`) | `CLB_SWOUTLn_BIT`, `…OUTHn…` (in `CLBSWOUTL`/`H`) |
| interrupt, bit number | `CLB_IRQk_BIT` (in `PIR7`) | `CLB_IRQk_BIT` (in `PIR1`) |
| `TMRnCLK` / `TMRnRST` port | (listed as before) | `CLB_TMRnCLK_INPPS`, `CLB_TMRnRST_INPPS` |

A PIC16F131xx output enable is selected in the driver (`CLB_PPS_OEn_BLE`, above).

### 3.5 Writing the Verilog

The design is plain Verilog (`.v` or `.sv` files); there is no schematic entry. The top module (default `main`, set
with `--top`) uses the CLB Synthesizer's port names. Inputs are `<SOURCE>_<sync|async|posedge|negedge>`, for example `CLBIN0PPS_sync` or `CLBSWIN3_sync` (PIC16), and
`CLBINL0_sync` or `TMR0_overflow_posedge` (PIC18-Q35). Outputs:

- PIC16: `PPS_OUT<n>`, `PPS_OE<n>`, `CLB_IRQ<n>` and, on the PIC16F132xx, `CLBSWOUT<k>`
- PIC18-Q35: `CLBOUTL<n>_async`, `CLBOUTH<n>_sync`, `CLBSWOUTL<n>_sync` and `CLB_IRQ<n>`

On PIC18-Q35 silicon A0, the inputs `MFINTOSC`, `TX1`, `TX2`, `RX1`, `RX2` and `SDI1` give the CLB a different
signal from the one named (errata DS80001196B and DS80001199B, 1.1); openclb warns and names the workaround.

An input called `CLK` is the CLB clock. On the PIC16 the clock divider is the attribute `(* syscfg.clkdiv.DIV4 *)` on
the top module (or `--clkdiv 4`). On the PIC18-Q35 the divider is set in firmware (CLBCLK / CLBDIV), not in the
bitstream.

**Using the hardware counter (PIC16F131xx and PIC16F132xx only):** the PIC16 CLB has one 3-bit counter. Use it by
instantiating the `CLB_COUNTER` primitive; openclb provides its declaration, so you don't write one.
```verilog
CLB_COUNTER cnt(.CLK(CLK), .STOP(stop), .RESET(reset),
                .COUNT_IS_0(c0), /* ... */ .COUNT_IS_7(c7));   // connect only the COUNT_IS_n you need
```
- It counts 0 to 7 and wraps. `COUNT_IS_n` is 1 while the count equals n.
- It is synchronous to the CLB clock. RESET wins over STOP; otherwise it counts up on every clock unless STOP is 1.
  It starts at 0 after loading.
- `STOP` and `RESET` can come from any signal: a pin input, logic or a constant (the placer adds a pass-through or
  constant BLE where needed). Unconnected, they read 0.
- At most one per design; a second one is an error. The PIC18-Q35 has no counter, and openclb rejects the cell there.
- The BLEs read the `COUNT_IS` values through the CLB's eight counter selects, which the placer assigns for you.

Example: a divide-by-8 prescaler in front of a 12-bit counter, e.g. for a slow LED blinker.
```verilog
CLB_COUNTER cnt(.CLK(CLK), .STOP(~run), .RESET(1'b0), .COUNT_IS_7(c7));   // c7 = 1 on every 8th clock
reg [11:0] q = 0;
always @(posedge CLK) if (c7 & run) q <= q + 1'b1;
```
Tested on both PIC16 boards: a single-step test compared the counter with the simulator clock by clock (including
RESET winning over STOP), and a free-running counter design built this way runs exactly up to 32 MHz on the
PIC16F13276. Paths through the counter are included in the timing estimate.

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
the header. Board test: [REFERENCE.md](REFERENCE.md#clb_ble-on-the-boards).

### 3.6 Automatic CLB configuration at start-up: `--autoload ADDR`

The PIC18-Q35 and the PIC16F132xx can load the CLB by themselves at reset, before any code runs. The PIC16F131xx
cannot, and `--autoload` refuses it.

**PIC16F131xx (PIC16F13113 … PIC16F13145): no start-up loading.** These chips have no `CLBSU`, `CPUHALT` or `CLBSA`
configuration bits, so there is no hardware loader to point at a bitstream. The firmware loads it instead, as in 3.4:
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
  there. They end the start-up image (why: [REFERENCE.md](REFERENCE.md#why-the-zero-words)). They aren't part of the bitstream:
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
Smaller parts need a lower address. openclb stops if the image doesn't fit the part's flash, and names the highest
address that does:

| Flash | Devices | Highest `ADDR` |
|---|---|---|
| 4K / 8K / 16K words | PIC16F132x4 / x5 / x6 | 0x0F00 / 0x1F00 / 0x3F00 |
| 16 / 32 / 64 KB | PIC18F x4 / x5 / x6 Q35 | 0x3C00 / 0x7C00 / 0xFC00 |

Put these where the other configuration bits are; in an MCC project that is `config_bits.c`, since XC8 rejects a
setting made twice.

The firmware then **does not load the bitstream**: no `CLB_Load` / `CLB16_Start`. It still sets the CLB clock
(`CLBCLK`, or `CLB16_SetClock`), the PPS pins and the other CLB registers, and then sets the CLBCON enable bit
(`CLBCONbits.CLBEN = 1`, or `CLB16_Enable()`). That is the datasheets' "Automatic Configuration on Start-Up and CPU
Executes Code" mode. The mode with `CPUHALT = ON`, where the CPU never runs, is not supported. A complete autoload
project, from an empty MPLAB X project to a programmed board, is in
[HOWTO-MPLABX-CREATE-NEW-PROJECT-AUTOLOAD.md](examples/mplabx/HOWTO-MPLABX-CREATE-NEW-PROJECT-AUTOLOAD.md).
Why the zero words, and the board tests: [REFERENCE.md](REFERENCE.md#loading-at-start-up).

### 3.7 Importing a CLB Synthesizer `.clb` file

**Where `.clb` files come from.** A `.clb` file is the design file of Microchip's **CLB Synthesizer**, an online tool:
nothing else makes one. You reach it either in a web browser or through **MCC's CLB module** in MPLAB X or VS Code,
which opens the same online tool. Either way, drawing or editing a `.clb` design needs an internet connection. Once you
have the file, openclb builds it offline, like any Verilog design. Microchip's MCC example projects ship their `.clb`
file in the project, next to the bitstream MCC generated from it.

**Building one:**
```
openclb build design.clb -o clb
```
- openclb converts the `.clb` to Verilog and then runs its normal flow. It does not use the bitstream Microchip's tool
  made; it synthesizes, places and checks the design itself.
- The converter reads format versions 2.0 and 1.0: schematic blocks (and, or, xor, nand, nor, xnor and not with up to
  four inputs; `lut4`, `mux2`, `mux4`; the `dff`, `dffe`, `dffer` and `jkff` flip-flops; constants), sub-module sheets,
  net labels and Verilog modules written in the tool, with the tool's port names and their sync / edge / async
  settings.
- **Device:** the `.clb` names its device, so `-d` is optional. A `-d` for another family is an error. (One of
  Microchip's own examples ships a `.clb` for the wrong chip.)
- **Clock divider:** taken from the `.clb` when it is stored there. MCC often sets it instead; then give `--clkdiv` on
  the PIC16 (on the PIC18-Q35 the divider is set in firmware anyway).
- **Limits:** one `.clb` per build, not mixed with `.v` files. The converted Verilog is not written out.
- **In an MCC project:** build with `--format S` and use `bitstream.S` in place of MCC's `clbBitstream.S`. MCC's
  `clb1.c` declares the bitstream label itself: on the PIC16 that clashes with `bitstream.c` (XC8 error 1098); on the
  PIC18-Q35 `bitstream.c` happens to build, but `--format S` is the tested choice for both. Load it with the openclb
  driver (3.4), not MCC's `clb1.c`. The add-to-existing guides show the pre-build step and `user.cmake` for a
  `.clb`.

**How well it works:** each probe design's `.clb` builds to the same behaviour as Microchip's own bitstream for it, in
simulation (36/36, 55/55 and 68/68 designs for the three chip families). Microchip's MCC example projects: PIC18-Q35
14/14, PIC16F13145 18/19, PIC16F13276 19/21; the three failures are faults in Microchip's files (a project holding a
second design its bitstream wasn't built from, and an LFSR bitstream built from another sub-module than the saved
`.clb` uses). openclb's builds of those example designs pass on the boards: 28/28, 38/38 and 42/42 bitstreams.
In Microchip's PIC16F13145 dice and PIC18F56Q35 out-of-box examples (MCC projects), the `.clb` builds in MPLAB X's
pre-build step and in VS Code's `user.cmake`, and Microchip's own bitstream behaves the same as openclb's build of the
`.clb` in simulation
([REFERENCE.md](REFERENCE.md#clb-import-in-an-mcc-project)).

### 3.8 Which pins the CLB can switch between driving and floating

Any PPS-capable output pin can show a CLB output. Letting the CLB also decide whether the pin drives differs by
family and package:

| Family | Pins | Devices | The CLB can set the direction of |
|---|---|---|---|
| PIC16F131xx | 8, 14, 20 | all nine | any pin showing `PPS_OUTn`, with `CLB16_SetOutputEnable` (no `TRISxyPPS`) |
| PIC16F132xx | 8 | 13214, 13215 | port A |
| PIC16F132xx | 14 | 13224, 13225, 13226 | port A |
| PIC16F132xx | 20 | 13244, 13245, 13246 | port A (on the 13246: RA0, RA1, RA2, RA4, RA5) |
| PIC16F132xx | 28 | 13254, 13255, 13256 | port C |
| PIC16F132xx | 40 | 13274, 13275, 13276 | port C |
| PIC18-Q35 | 28, 40, 48 | all nine | port C |

(`TRISxyPPS`: Table 18-3 of DS40002686B, DS40002682B, DS40002669C and DS40002664C, Table 22-3 of DS40002678B and
DS40002671B.) Choose these pins before
designing a board. Keep the pin's `TRIS` bit at 1 and write the `…_TRISPPS` value from `clb_output_mappings.h` to
`TRISxyPPS`. On the PIC18-Q35 openclb rejects a `TRISA…`, `TRISB…` (etc.) output port.

**Device pack problem (PIC16F1xxxx_DFP 1.32.471).** On the 14- and 20-pin PIC16F132xx the header declares
`TRISC0PPS` … instead of the port A registers, and on the 8-pin parts none. Code that uses the `TRISC` ones compiles
and does nothing (on the PIC16F13246 they read 0). `clb16.h` declares the real ones for all eight parts as
`CLB16_TRISA0PPS`, `A1`, `A2`, `A4` and `A5`:

```c
CLB16_TRISA2PPS = CLB_PPS_OE0_TRISPPS;     // RA2
```
The other 24 headers agree with a hardware-proven part of their family on every CLB-related register.

**A pin without `TRISxyPPS`: open drain** (PIC16F132xx and PIC18-Q35). Route a CLB output to the pin and turn open
drain on. A 1 releases the pin and a 0 pulls it low, so one output is both the level and the enable. It can't drive
high. It works on any pin that has an `RxyPPS` register and an `ODCON` bit; `MCLR` (and `RE3` on the Q35) is an input
only.

```c
ODCONCbits.ODCC0 = 1U;
RC0PPS = CLB_PPS_OUT0_RXYPPS;      // PIC18-Q35: CLB_CLBOUTL0_RXYPPS
TRISCbits.TRISC0 = 0U;
```

### 3.9 PIC16: running the CLB in Sleep

The CLB keeps running in Sleep if its clock does. One arrangement, confirmed on a PIC16F13246:

- Timer2 clocked from LFINTOSC and free running (`T2HLT = 0`) is the CLB clock (`CLB16_CLK_TMR2`).
- The same Timer2 output triggers an ADC conversion (`ADACT = 4`, ADC clock ADCRC).
- The CPU wakes only on the ADC threshold interrupt flag (`ADTIF`).

With a 45 ms Timer2 period and the design below, a whole board drew 1.24 µA average at 3.0 V (Nordic PPK2, 100 nF at
VDD, 10 s). That was one chip at room temperature, not a specification.

[examples/c-bitstreams/pic16f13246-sleep](examples/c-bitstreams/pic16f13246-sleep) has the design and a minimal
firmware of this pattern. The firmware compiles with XC8 4.00 but is not the one measured and has not run on a board.

## 4. Command reference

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

One or more `.v` / `.sv` files, a folder (all `.v` / `.sv` files in it), or a single `.clb` file from Microchip's
online CLB Synthesizer (3.7). A `.clb` file names its device, so `--device` is optional for it; its clock divider is used too.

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
| `-d`, `--device DEVICE` | from a `.clb` file; else required | MPLAB device or family name, any case, with or without `PIC`: a part `openclb devices` lists (`PIC18F56Q35`, `PIC16F13145`, …), or a family name (`Q35`, `16F131xx`, `16F132xx`) |
| `-o`, `--out OUT` | `clb-out` next to the first input | output folder, created if needed |
| `--format c\|S` | `c` (since 0.1.5) | `c`: `bitstream.c`, a C file for XC8 (3.3; layout in [REFERENCE.md](REFERENCE.md#what-bitstreamc-contains)). `S`: `bitstream.S`, the MCC-style assembler file. A build removes the other format's file if openclb wrote it |
| `--symbol SYM` | `clb_config` | name stem of the bitstream: `start_SYM` / `end_SYM` in C (`_start_SYM` / `_end_SYM` in assembler), and `SYM_WORDS` / `SYM_SIZE` (upper case) in the header. Give each bitstream its own to link several into one firmware |
| `--top TOP` | `main` (or the `.clb` file's) | top module |
| `--autoload ADDR` | off | PIC18-Q35 and PIC16F132xx: place the bitstream at ADDR for start-up configuration, followed by 8 zero words (3.6). ADDR is a multiple of 0x100: bytes on the PIC18, words on the PIC16. Decimal or `0x` hex |
| `--seed N` | 1 | placement seed. Different seeds give different, equally checked placements |
| `--clkdiv N` | the design's `syscfg.clkdiv` attribute | PIC16 CLB clock divider: 1, 2, 4, … 128. On the PIC18-Q35 the divider is set in firmware, and the option only prints a note |
| `--fclb MHZ` | none | PIC16: the CLB clock source in MHz; warns when the estimated logic delay is too slow for it |
| `--keep` | off | also write the record files (below). Without it, record files left by an earlier openclb build are removed |

**OPTIONS for `drivers`:** `-d DEVICE` (required), `-o OUT` (default: the current folder).

**FILES** written by `build` to OUT:

| File | When | Contents |
|---|---|---|
| `bitstream.c` | default | the bitstream as C ([REFERENCE.md](REFERENCE.md#what-bitstreamc-contains)) |
| `bitstream.S` | `--format S` | the bitstream as XC8 assembler, labels `_start_SYM` / `_end_SYM` as in MCC |
| `clb_output_mappings.h` | always | where output enables and peripheral signals were placed, with the firmware line for each; on the PIC16 the values for each output (3.4); with `bitstream.c` the declarations of `start_SYM` / `end_SYM`; with `--autoload` `CLB_AUTOLOAD_ADDR` / `CLB_AUTOLOAD_CLBSA` |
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

## 5. Build openclb from source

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
Update the version and links in section 2 (Install). Publishing needs the internet.

`tests/` holds the equivalence tests against the original JavaScript tools and the vendor samples. Those are not
included in the package.

## 6. Regression commands (developers)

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
