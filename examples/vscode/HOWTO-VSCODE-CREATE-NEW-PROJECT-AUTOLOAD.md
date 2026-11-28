# New bare-metal VS Code project (MPLAB extensions): button → CLB → LED, loaded at start-up

A step-by-step guide to a bare-metal (no MCC) VS Code project, made with Microchip's MPLAB extensions, in which the onboard SW0 drives LED0
through the CLB, and the chip loads the CLB by itself at reset (`--autoload`), so the firmware never loads the
bitstream. It is the VS Code version of
[HOWTO-MPLABX-CREATE-NEW-PROJECT-AUTOLOAD.md](../mplabx/HOWTO-MPLABX-CREATE-NEW-PROJECT-AUTOLOAD.md).

It is written for the **PIC18F56Q35 Curiosity Nano (EV55P36A)**. The changes for the **PIC16F13276 Curiosity Nano
(EV18Z11A)** are at the end. The **PIC16F13145** can't load the CLB at start-up; for it, and for loading the CLB from
the firmware on any of the three chips, see
[HOWTO-VSCODE-CREATE-NEW-PROJECT-MANUAL-LOAD.md](HOWTO-VSCODE-CREATE-NEW-PROJECT-MANUAL-LOAD.md).

The code and commands are those of the ready-made projects in this folder and of their MPLAB X twins in
[`../mplabx/`](../mplabx/), which pass on the boards (LED0 follows SW0), and the `user.cmake` recipe was tested with the extension's CMake build. The extension's own screens
(steps 1 and 7) weren't driven; their wording can differ between extension versions.

## Before you start

- **VS Code** with Microchip's **MPLAB extensions**, **XC8 v4.00** and the device pack for your chip.
- **openclb 0.1.5 or later.** On Windows, run `openclb-<ver>-win64-setup.exe` with "Add openclb to the PATH" ticked,
  then **restart VS Code**. Check it in a new VS Code terminal: `openclb --version`. See the
  [README](../../README.md#2-install-openclb).
- The board, plugged in by USB.

No step needs the internet once openclb is installed.

## 1. Create the project

1. Open the Command Palette (**Ctrl+Shift+P**) and run the MPLAB extension's new-project command (type "MPLAB" and
   look for **New Project**).
2. Choose a folder (a short path without spaces, e.g. `C:\Projects\button-autoload`), a project name, the **device**
   (`PIC18F56Q35`), the **toolchain** (XC8 v4.00) and the **tool** (the board's debugger, shown with its serial number).
3. The extension creates the project and writes its description to `.vscode/<project>.mplab.json`. Don't add MCC;
   this project is bare metal.

All of the paths below are relative to the project's root folder. **Terminal → New Terminal** opens a terminal there.

## 2. Write the initial CLB design

This is the starting design. After step 6 you can change it at any time: the build regenerates the bitstream.

Create the folder `clb` in the project's root folder, and in it the file `clb\button.v`:

```verilog
// SW0 (RA6, via CLBIN0PPS) -> CLB -> LED0 (RC2, via CLBOUTL0).
// Both are active low, so the LED is lit while SW0 is held.
module main(CLK, CLBIN0PPS_sync, CLBOUTL0_async);
    input  CLK, CLBIN0PPS_sync;
    output CLBOUTL0_async;
    assign CLBOUTL0_async = CLBIN0PPS_sync;
endmodule
```

## 3. Generate the initial bitstream

You run this by hand only once, to create the files the project needs. From step 6 on, `user.cmake` reruns it whenever
a `.v` file changes, so after editing `button.v` you only build again.

In the terminal, in the project's root folder:

```
openclb build clb\button.v -d PIC18F56Q35 -o clb --symbol clb_button --autoload 0xFB00
```

This writes `clb\bitstream.c` and `clb\clb_output_mappings.h`. `--autoload 0xFB00` places the bitstream where the chip
will load it from at reset. You don't need `openclb drivers` for an autoload project, because the firmware never
loads the bitstream itself.

## 4. Check that the project includes the files

You don't add files one by one in VS Code: a project made by the MPLAB extension includes every file in its folder.
Open `.vscode/<project>.mplab.json` and check that its `fileSets` has an entry like

```json
{ "include": "**/*", "exclude": "..." }
```

If it does, `clb/bitstream.c` and your `main.c` are built from now on. If your project lists its files one by one instead, add them there.

**Edit only `clb/button.v`.** `clb/bitstream.c` and `clb/clb_output_mappings.h` are generated from it: don't edit them,
because `user.cmake` (step 6) rewrites them when the Verilog changes. To change the CLB logic, change `button.v`.

## 5. Write `main.c`

Create `main.c` in the project's root folder with:

```c
#include <xc.h>
#include <stdint.h>
#include <stdbool.h>
#include "clb/clb_output_mappings.h"   // start_clb_button, CLB_AUTOLOAD_*

#pragma config FEXTOSC = OFF, RSTOSC = HFINTOSC_64MHZ
#pragma config CLKOUTEN = OFF, PR1WAY = ON, BBEN = OFF, CSWEN = ON, FCMEN = OFF, FCMENP = OFF, FCMENS = OFF
#pragma config MCLRE = EXTMCLR, PWRTS = PWRT_OFF, MVECEN = OFF, IVT1WAY = ON, LPBOREN = OFF, BOREN = ON
#pragma config BORV = VBOR_1P9, PPS1WAY = ON, STVREN = ON, LVP = ON, XINST = OFF
#pragma config WDTCPS = WDTCPS_31, WDTE = OFF, WDTCWS = WDTCWS_7, WDTCCS = SC
#pragma config BBSIZE = BBSIZE_32768
#pragma config WRTB = OFF, WRTC = OFF, WRTD = OFF, WRTSAF = OFF, WRTAPP = OFF, CP = OFF, CPD = OFF
#pragma config ICSPDIS = OFF, SAFLOCK = OFF, SAFSZ = SAFSZ_DIS
#pragma config CPUHALT = OFF, CLBSU = ON, CLBSA = 0xFB  // load the CLB from 0xFB00 at reset, then run
#if CLB_AUTOLOAD_ADDR != 0xFB00
#error clb/bitstream.c was built for another --autoload address: update CLBSA above
#endif

#define CLBCLK_LFINTOSC 0xA0           // CLB clock = LFINTOSC (31 kHz), divider /1

void main(void)
{
    // SW0 = RA6: digital input with the weak pull-up (the button pulls it to GND)
    ANSELAbits.ANSELA6 = 0;
    TRISAbits.TRISA6 = 1;
    WPUAbits.WPUA6 = 1;
    // LED0 = RC2: digital output, lit when low
    ANSELCbits.ANSELC2 = 0;
    LATCbits.LATC2 = 1;
    TRISCbits.TRISC2 = 0;
    // pins <-> CLB
    CLBIN0PPS = 0x06;                  // RA6 -> CLBIN0PPS
    RC2PPS = 0x2E;                     // CLBOUTL0 -> RC2

    // The chip has already loaded the bitstream at reset. Clock the CLB and enable it.
    OSCENbits.LFOEN = 1;
    CLBCONbits.CLBEN = 0;
    CLBCLK = CLBCLK_LFINTOSC;
    CLBCONbits.CLBEN = 1;

    while (true) {
        // nothing to do: the CLB relays the button to the LED
    }
}
```

What makes this an **autoload** project:
- `CLBSU = ON` and `CLBSA = 0xFB` make the chip load the CLB from 0xFB00 at reset. `CPUHALT = OFF` then lets your code
  run.
- There is no `CLB_Load()` call. The firmware only sets the CLB clock, the pins and the enable bit.
- The `#error` check catches a `bitstream.c` that was built for a different address.

## 6. Rebuild the bitstream when the Verilog changes

Build the project once (step 7) so that the extension generates `cmake/<project>/default/`. Then create
`cmake/<project>/default/user.cmake`, next to its `CMakeLists.txt`. The extension includes this file and never
overwrites it:

```cmake
# openclb: rebuild the CLB bitstream when the Verilog changes
find_program(OPENCLB openclb REQUIRED)
set(CLB_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../../../clb")
cmake_path(NORMAL_PATH CLB_DIR)
file(GLOB CLB_SOURCES CONFIGURE_DEPENDS "${CLB_DIR}/*.v" "${CLB_DIR}/*.sv")
add_custom_command(
    OUTPUT  "${CLB_DIR}/bitstream.c" "${CLB_DIR}/clb_output_mappings.h"
    COMMAND "${OPENCLB}" build ${CLB_SOURCES} --device PIC18F56Q35 -o "${CLB_DIR}" --symbol clb_button --autoload 0xFB00
    DEPENDS ${CLB_SOURCES}
    COMMENT "openclb: Verilog -> CLB bitstream"
    VERBATIM)
```

The options after `-o "${CLB_DIR}"` must match step 3. From now on, after editing `button.v` you just build again:
openclb runs only when a `.v` file changes, and if the new bitstream is identical, nothing is recompiled. Leave this
file out only if the project must also build on machines without openclb; then rerun step 3 by hand after editing
`button.v`. A Verilog error stops the build with openclb's message. This recipe was
tested with the extension's CMake 4.5 and Ninja 1.13 ([REFERENCE.md](../../REFERENCE.md#vs-code-cmake-recipe)). If
`openclb` is not found, restart VS Code after installing it, or add `HINTS "<folder of openclb.exe>"` to
`find_program`. For a team, read "Every machine regenerates the bitstream" in
[HOWTO-MPLABX-ADD-TO-EXISTING-PROJECT.md](../mplabx/HOWTO-MPLABX-ADD-TO-EXISTING-PROJECT.md#about-the-pre-build-step)
first: it applies here too.

## 7. Build, program and check

1. Build the project and program the board with the extension's commands (in its MPLAB view, or type "MPLAB" in the
   Command Palette).
2. Hold **SW0**: **LED0** lights. Release it: the LED goes off. The CPU does nothing in its loop; the CLB relays the
   button.

## If it doesn't work

| Symptom | Likely cause |
|---|---|
| `openclb` is not recognized in the terminal, or the build stops with `Could not find OPENCLB using the following names: openclb` | VS Code was started before openclb went on PATH. Restart VS Code, or add `HINTS` to `find_program` (step 6) |
| `#error … another --autoload address` | `bitstream.c` was built without `--autoload 0xFB00`, or with a different address. Rerun step 3, and check `user.cmake` if you use it |
| The LED never lights | Check that `CLBSU = ON` and `CLBSA = 0xFB` are in the config pragmas, and that `user.cmake` (if used) has `--autoload 0xFB00` |
| XC8 error 1098 "conflicting declarations" | You also wrote your own `extern … start_clb_button;`. Delete it; the header declares it |
| XC8 fails with "unable to redirect stdout" | The project path is too long for Windows' 260-character limit. Move the project to a shorter path |
| The pins act strangely after the board ran other firmware | PPS settings survive programming. Power-cycle the board (unplug and replug it) |

## For the PIC16F13276 Curiosity Nano (EV18Z11A)


Follow the same steps with these changes:

| Step | PIC18F56Q35 | PIC16F13276 |
|---|---|---|
| Device and pack | PIC18F56Q35, PIC18F-Q_DFP | PIC16F13276, PIC16F1xxxx_DFP (1.32.471 was used) |
| `button.v` output | `CLBOUTL0_async` | `PPS_OUT0` |
| Build command and `user.cmake` | `-d PIC18F56Q35 … --autoload 0xFB00` | `-d PIC16F13276 … --autoload 0x3F00` (a word address) |
| Config | `CLBSA = 0xFB`, `#if CLB_AUTOLOAD_ADDR != 0xFB00` | `CLBSA = 0x3F`, `#if CLB_AUTOLOAD_ADDR != 0x3F00` |
| SW0 | RA6, `CLBIN0PPS = 0x06` | RE1 (`ANSELE1`/`TRISE1`/`WPUE1`), `CLBIN0PPS = 0x21` |
| LED0 → CLB output | `RC2PPS = 0x2E` (CLBOUTL0) | `RC2PPS = 0x36` (CLBPPSOUT0) |
| Clock and enable | `CLBCLK = 0xA0`, `CLBCONbits.CLBEN` | `CLBCLK = 7`, `CLBCONbits.EN` |

The PIC16F13276 also has different config pragmas. Copy them from
[`pic16f13276-button-autoload.X/main.c`](../mplabx/pic16f13276-button-autoload.X/main.c), which is the full working version.
