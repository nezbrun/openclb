# openclb

Offline Verilog → CLB bitstream for Microchip's Configurable Logic Block on:

| Family | Devices | Bitstream |
|---|---|---|
| PIC18-Q35 | PIC18F56Q35 family | 418 words |
| PIC16F131xx | PIC16F13113 … PIC16F13145 | 102 words |
| PIC16F132xx | PIC16F13256, PIC16F13276 | 108 words |

openclb synthesizes with Yosys, which runs as WebAssembly (pip package `yowasp-yosys`). It then places, routes and
assembles the bitstream. Nothing else needs installing: no native Yosys, Node.js or Microchip tools.

openclb is built on a reverse-engineered description of the bitstream. It is not a Microchip product and Microchip does
not support it. Every build checks its bitstream against the synthesized netlist in a simulator, but the simulator
models are reverse-engineered too, so test designs on the hardware. MIT license (see LICENSE).

## Install

Download one of the install files from the
[v0.1.4 release](https://github.com/nezbrun/openclb/releases/tag/v0.1.4) (all versions:
[Releases](https://github.com/nezbrun/openclb/releases)):

| File | Size | For |
|---|---|---|
| [openclb-0.1.4-py3-none-any.whl](https://github.com/nezbrun/openclb/releases/download/v0.1.4/openclb-0.1.4-py3-none-any.whl) | 120 KB | Python 3.9 or later, with internet |
| [openclb-0.1.4-offline.zip](https://github.com/nezbrun/openclb/releases/download/v0.1.4/openclb-0.1.4-offline.zip) | 63 MB | Python 3.9 or later, no internet |
| [openclb-0.1.4-win64-setup.exe](https://github.com/nezbrun/openclb/releases/download/v0.1.4/openclb-0.1.4-win64-setup.exe) | 25 MB | Windows x64, no Python needed: installer |
| [openclb-0.1.4-win64.zip](https://github.com/nezbrun/openclb/releases/download/v0.1.4/openclb-0.1.4-win64.zip) | 35 MB | Windows x64, no Python needed: portable |

- Windows installer: run it. It installs for you only (no administrator rights, in
  `%LOCALAPPDATA%\Programs\openclb`) or, if you choose, for all users (Program Files), and by default adds openclb to
  your PATH. Restart MPLAB X and open terminals afterwards so they see the new PATH. Uninstall from Windows' Installed
  apps; that takes the PATH entry out again. A newer installer replaces an older install in place. Silent install:
  `openclb-0.1.4-win64-setup.exe /VERYSILENT /CURRENTUSER /TASKS="addtopath"`.
- Wheel (fetches Yosys from PyPI): `pip install openclb-0.1.4-py3-none-any.whl`
- Offline zip: unzip it, then run `install.bat` (Windows) or `install.sh` (Linux, macOS). It holds every dependency
  wheel, so nothing is downloaded. Python is still needed.
- Windows portable zip: unzip it and put the `openclb-0.1.4-win64` folder on PATH (or call `openclb.exe` by its full
  path). It holds the same files as the installer, and nothing is written outside the folder.

The installer and the exe are not signed, so SmartScreen ("Windows protected your PC": choose More info, then Run
anyway) or antivirus may warn the first time.

To install from the source instead: `pip install .` in a clone of this repository.

Then check the install: `openclb selftest`

What changed in each version: [CHANGELOG.md](CHANGELOG.md).

## Use

```
openclb build clb\design.v --device PIC18F56Q35 -o clb      (also: several .v/.sv files, a folder, or one .clb file;
                                                             --format c for bitstream.c instead of bitstream.S;
                                                             --autoload ADDR for loading at start-up)
openclb drivers --device PIC18F56Q35 -o clb                 (copies the C loader into clb\)
openclb devices
```

`build` writes only what the firmware needs to the output folder. A file whose content has not changed is left
untouched, so incremental builds stay incremental:

| File | Contents |
|---|---|
| `bitstream.S` | the bitstream (labels `_start_clb_config` / `_end_clb_config` as in MCC; change them with `--symbol`) |
| `bitstream.c` | instead of `bitstream.S` with `--format c`: the same bitstream as a C file (see below) |
| `clb_output_mappings.h` | where output enables and peripheral signals were placed, and the firmware line for each; with `--format c` also the declarations of `start_<sym>` / `end_<sym>` |

The timing estimate (the worst-case logic delay and the maximum CLB clock, vendor-calibrated and measured) is printed
on every build. With `--fclb MHz` it also warns when the clock is too fast.

**`--keep` also writes the record files.** The firmware doesn't need them; they record and check a build:

| File | Contents |
|---|---|
| `out.fasm` | the result of place and route, one configuration setting per line; compare two of them to see whether a rebuild changed the placement |
| `bitstream.json` | the bitstream words in machine-readable form, for the simulator and the check tools |
| `timing.txt` | the timing estimate that the build prints |
| `synth.json`, `yosys.log` | Yosys's netlist and log |

Since 0.1.3, a build without `--keep` writes none of them. It also removes any left in the output folder by an
earlier openclb build, because they would no longer match the bitstream. Only files it recognises as openclb's are
removed; any other file of the same name is reported and left alone.

For a `.clb` file from the MPLAB CLB Synthesizer, `--device` is optional because the file names its device. The
clock divider is also taken from the file.

### Writing the Verilog

The top module (default `main`, set with `--top`) uses the CLB Synthesizer's port names. Inputs are
`<SOURCE>_<sync|async|posedge|negedge>`, for example `CLBIN0PPS_sync` or `CLBSWIN3_sync` (PIC16), and
`CLBINL0_sync` or `TMR0_overflow_posedge` (PIC18-Q35). Outputs:

- PIC16: `PPS_OUT<n>`, `PPS_OE<n>`, `CLB_IRQ<n>` and, on the PIC16F132xx, `CLBSWOUT<k>`
- PIC18-Q35: `CLBOUTL<n>_async`, `CLBOUTH<n>_sync`, `CLBSWOUTL<n>_sync` and `CLB_IRQ<n>`

An input called `CLK` is the CLB clock. On the PIC16 the hardware counter is the `CLB_COUNTER` cell, and the clock
divider is the attribute `(* syscfg.clkdiv.DIV4 *)` on the top module (or `--clkdiv 4`).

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

### Firmware

PIC18-Q35 (`openclb drivers` → `clb_loader.c/.h`):
```c
extern uint32_t start_clb_config;
CLB_Load((uint32_t)&start_clb_config, clbclk, NULL);    // loads; the CLB is left disabled
/* PPS, interrupts ... */
CLBCONbits.CLBEN = 1;
```
PIC16F131xx/132xx (`openclb drivers` → `clb16.c/.h`):
```c
extern uint16_t start_clb_config;
CLB16_Start(CLB16_ADDR(start_clb_config), CLB16_CLK_HFINTOSC);
```
Use these loaders, not the one MCC generates.
- MCC's `clb1.c` (`CLB1_Configure(&start_clb_config)`) links with an openclb `bitstream.S`. The dice example was built
  that way and checked in simulation only.
- But it doesn't load on the boards. The scan needs `CRCCON0.CRCEN = 1` and `CRCGO = 1`, and MCC's code runs it with
  both off: in the dice project `CLB1_Initialize()` runs before `CRC_Initialize()`, which leaves CRCEN off anyway.
- Nothing loads then, not even Microchip's own bitstreams. On the Q35, MCC's load sequence stalled.

### Without an assembler file: `--format c`

`openclb build ... --format c` writes `bitstream.c` instead of `bitstream.S`, so the project needs no assembler
source at all.

**What the file contains** depends on the chip (`--symbol` changes `<sym>`; the default is `clb_config`).

**PIC18-Q35: a `const` array** (2026-11-27, later).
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
- The loader call is unchanged: `CLB_Load((uint32_t)&start_clb_config, ...)`.

**PIC16: a function that is never called** (2026-11-27). Its body is the bitstream:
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
- The loader call is unchanged: `CLB16_Start(CLB16_ADDR(start_clb_config), ...)`.

On both chips, include the header and leave out your own `extern uint32_t start_...;` / `extern uint16_t start_...;`.
XC8 rejects such a declaration against this file's definition: error 1098, "conflicting declarations".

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

**Rules:**
- Use `bitstream.c` or `bitstream.S`, never both: they define the same labels.
- When the output folder switches format, `build` deletes the other format's file, but only if openclb wrote it.
- `bitstream.S` and its `clb_output_mappings.h` are unchanged: firmware built from a `.S` keeps its own declarations.

**The hex file is not byte-identical to a `bitstream.S` build.** The words are the same, but the linker places the
bitstream elsewhere. Board results:
- **Q35 array form** (2026-11-27, later):
  - the BMC loopback, 12/12 frames, from the array at 0x4FBC;
  - `--autoload 0xFB00`: the counter advances about 120 per 20 ms;
  - the MPLAB X button example `pic18f56q35-button-load`: LED0 follows SW0.
- **Earlier forms:** the 2026-11-26 form (file-scope `asm` with the `.S` psect) passed the PIC16F13145 quadrature
  decoder and the PIC18F56Q35 BMC loopback (11/11 and 9/9 frames).
- **Function form** (2026-11-27; the Q35 has since moved to the array):
  - the Q35 BMC loopback, 10/10 frames, with the bitstream at the unaligned address 0xFB5A;
  - the PIC16F13145 quadrature decoder, 24 runs with 0 silent errors (exact to 130 ns), with the bitstream at word
    0x167;
  - `--autoload 0x3F00` on the PIC16F13276. `__at(0x3F00)` put the words at 0x3F00–0x3F6B and the zero words after
    them, and the chip loaded them at reset, with CLBSWOUT advancing about 104 per 20 ms. In the control run
    (`CLBSU = OFF`) it stays at 0.

In the MPLAB X and VS Code recipes below, use `bitstream.c` in place of `bitstream.S`, and add `--format c` to the
command.

**Examples:** `examples\c-bitstreams\` has five designs (Q35, PIC16F13145, PIC16F13276, including an `--autoload`
build), each with its Verilog source, its generated `bitstream.c` and, for the board-tested ones, the test firmware.
See the README in that folder.

**MPLAB X projects:** `examples\mplabx\` has five bare-metal MPLAB X projects (no MCC), in which the onboard button
drives the onboard LED through the CLB, with a C bitstream:
- PIC18F56Q35 and PIC16F13276: one autoload project and one explicit-load project each;
- PIC16F13145: explicit load only, since it has no start-up loading.

They build with MPLAB X's tools as they are, in the production and debug images, and all five pass on the boards
(2026-11-27). A debug session in the IDE wasn't tried. `make_projects.py` regenerates them.

### Automatic CLB configuration at start-up: `--autoload ADDR`

The PIC18-Q35 and the PIC16F132xx can load the CLB by themselves at reset, before any code runs. The PIC16F131xx
cannot, and `--autoload` refuses it.

`openclb build ... --autoload ADDR` places the bitstream at exactly ADDR: in `bitstream.S` an absolute psect with
`ORG ADDR`, in `bitstream.c` `__at(ADDR)` on the array (Q35) or on the function (PIC16).
- ADDR must be a multiple of 0x100, because the chip loads from `CLBSA × 256`.
- It is a byte address on the PIC18 and a word address on the PIC16.
- The build also adds `CLB_AUTOLOAD_ADDR` and `CLB_AUTOLOAD_CLBSA` to `clb_output_mappings.h`, with the configuration
  lines to use.
- **It writes 8 zero words straight after `_end_<sym>`**, in the same psect or function, so the linker can't put
  anything else there. They end the start-up image: see "Why the zero words" below. They aren't part of the
  bitstream: `_end_<sym>`, `<SYM>_WORDS` and `<SYM>_SIZE` still count only the bitstream words.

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
Executes Code" mode. The mode with `CPUHALT = ON`, where the CPU never runs, is not supported.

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

## MPLAB X

Tested with MPLAB X v6.35 and XC8 v4.00 on Microchip's PIC16F13145 dice example.

1. Run `openclb build` once, so that `bitstream.S` exists. MPLAB X will not open a project that refers to a missing
   file.
2. Add `clb/bitstream.S` (and the driver `.c`, if you use it) to Source Files. If the project was made with MCC's
   CLB module, remove MCC's `clbBitstream.S` from the project. MCC's `clb1.c` may stay for the build, but load the
   CLB with the openclb driver (`openclb drivers`), not `CLB1_Initialize()`: see "Firmware" above.
3. Project Properties → Building → tick *Execute this line before build*. The command runs in the `.X` folder:
   ```
   openclb build ../clb/design.v --device PIC16F13145 -o ../clb
   ```
   If `openclb` is not on PATH for MPLAB X, give its full path, e.g.
   `C:\Users\<you>\AppData\Local\Programs\Python\Python312\Scripts\openclb.exe`.

The command runs on every build. It takes a second or two, and when nothing changed `bitstream.S` keeps its time
stamp, so nothing is reassembled.

## VS Code with the MPLAB extensions

Tested with the MPLAB extensions' CMake/Ninja build (CMake 4.5, Ninja 1.13, XC8 v4.00) on a PIC18F56Q35 project.

1. Run `openclb build` once, then add `clb/bitstream.S` (and the driver `.c`) to the project as ordinary source files.
   That way XC8's assembler rules and options apply to them.
2. Create `user.cmake` next to the generated `cmake/<project>/<configuration>/CMakeLists.txt`. The extension includes
   this file and never overwrites it:
   ```cmake
   # openclb: rebuild the CLB bitstream when the Verilog changes
   find_program(OPENCLB openclb REQUIRED)
   set(CLB_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../../../clb")
   cmake_path(NORMAL_PATH CLB_DIR)
   file(GLOB CLB_SOURCES CONFIGURE_DEPENDS "${CLB_DIR}/*.v" "${CLB_DIR}/*.sv")
   add_custom_command(
       OUTPUT  "${CLB_DIR}/bitstream.S" "${CLB_DIR}/clb_output_mappings.h"
       COMMAND "${OPENCLB}" build ${CLB_SOURCES} --device PIC18F56Q35 -o "${CLB_DIR}"
       DEPENDS ${CLB_SOURCES}
       COMMENT "openclb: Verilog -> CLB bitstream"
       VERBATIM)
   ```
   `../../../clb` is the `clb` folder in the project root. If `openclb` is not on PATH, add
   `HINTS "<folder of openclb.exe>"` to `find_program`.
   With `--format c`, the OUTPUT is `"${CLB_DIR}/bitstream.c"`, and `bitstream.c` is the project source.

The bitstream is rebuilt only when a `.v` file changes. If the new bitstream is identical, nothing is reassembled.

Windows has a 260-character path limit. XC8 fails with *"unable to redirect stdout"* when the project folder is
nested so deeply that its object paths go past it. This affects any XC8 project, not only openclb.

## Building openclb itself

```
pip install -e .                  (needs setuptools; add --no-build-isolation without internet)
python tools/build_dist.py        dist/openclb-<ver>-py3-none-any.whl and dist/openclb-<ver>-offline.zip
python tools/build_exe.py         dist/openclb-<ver>-win64.zip (needs pyinstaller)
python tools/build_installer.py   dist/openclb-<ver>-win64-setup.exe from that zip (needs Inno Setup 6)
```
The installer script is `tools/installer/openclb.iss`. Keep its `AppId`: that is how a newer installer finds the older
install. `dist/` is not kept in git. To publish a version: set it in `pyproject.toml` and `src/openclb/__init__.py`,
add its section to `CHANGELOG.md`, rebuild `dist/`, commit, tag `v<ver>` and push the tag, then create a release from the tag and attach the four files.
Update the version and links in "Install" above.

`tests/` holds the equivalence tests against the original JavaScript tools and the vendor samples. Those are not
included in the package.

## Regression commands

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
