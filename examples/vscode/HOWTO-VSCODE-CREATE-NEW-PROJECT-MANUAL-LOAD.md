# New bare-metal VS Code project (MPLAB extensions): button → CLB → LED, loaded by the firmware

A step-by-step guide to a bare-metal (no MCC) VS Code project, made with Microchip's MPLAB extensions, in which the onboard SW0 drives LED0
through the CLB, and the firmware loads the bitstream into the CLB at the start of `main()` with the openclb driver.
This works on all three chips, and it is the only way on the **PIC16F131xx** (PIC16F13113 … PIC16F13145), which can't
load the CLB at start-up. It is the VS Code version of
[HOWTO-MPLABX-CREATE-NEW-PROJECT-MANUAL-LOAD.md](../mplabx/HOWTO-MPLABX-CREATE-NEW-PROJECT-MANUAL-LOAD.md). For the
start-up (autoload) version, see [HOWTO-VSCODE-CREATE-NEW-PROJECT-AUTOLOAD.md](HOWTO-VSCODE-CREATE-NEW-PROJECT-AUTOLOAD.md).

It is written for the **PIC18F56Q35 Curiosity Nano (EV55P36A)** and the **PIC16F13145 Curiosity Nano (EV06M52A)**.
The changes for the **PIC16F13276 Curiosity Nano (EV18Z11A)** are at the end.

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
2. Choose a folder (a short path without spaces, e.g. `C:\Projects\button-load`), a project name, the **device**
   (`PIC18F56Q35` or `PIC16F13145`), the **toolchain** (XC8 v4.00) and the **tool** (the board's debugger, shown with its serial number).
3. The extension creates the project and writes its description to `.vscode/<project>.mplab.json`. Don't add MCC;
   this project is bare metal.

All of the paths below are relative to the project's root folder. **Terminal → New Terminal** opens a terminal there.

## 2. Write the initial CLB design

This is the starting design. After step 6 you can change it at any time: the build regenerates the bitstream.

Create the folder `clb` in the project's root folder, and in it the file `clb\button.v`. Both designs copy the button
input to an output; only the output port's name differs.

PIC18F56Q35:
```verilog
// SW0 (RA6, via CLBIN0PPS) -> CLB -> LED0 (RC2, via CLBOUTL0).
// Both are active low, so the LED is lit while SW0 is held.
module main(CLK, CLBIN0PPS_sync, CLBOUTL0_async);
    input  CLK, CLBIN0PPS_sync;
    output CLBOUTL0_async;
    assign CLBOUTL0_async = CLBIN0PPS_sync;
endmodule
```

PIC16F13145 (and PIC16F13276):
```verilog
// SW0 (via CLBIN0PPS) -> CLB -> LED0 (RC2, via CLBPPSOUT0).
// Both are active low, so the LED is lit while SW0 is held.
module main(CLK, CLBIN0PPS_sync, PPS_OUT0);
    input  CLK, CLBIN0PPS_sync;
    output PPS_OUT0;
    assign PPS_OUT0 = CLBIN0PPS_sync;
endmodule
```

## 3. Generate the initial bitstream and copy the driver

You run this by hand only once, to create the files the project needs. From step 6 on, `user.cmake` reruns it whenever
a `.v` file changes, so after editing `button.v` you only build again.

In the terminal, in the project's root folder, for the PIC18F56Q35:

```
openclb build clb\button.v -d PIC18F56Q35 -o clb --symbol clb_button
openclb drivers -d PIC18F56Q35 -o .
```

or for the PIC16F13145:

```
openclb build clb\button.v -d PIC16F13145 -o clb --symbol clb_button
openclb drivers -d PIC16F13145 -o .
```

`build` writes `clb\bitstream.c` and `clb\clb_output_mappings.h`. `drivers` copies the loader into the root folder:
`clb_loader.c` / `clb_loader.h` for the PIC18F56Q35, `clb16.c` / `clb16.h` for the PIC16. You only need to do this once
per project. Use this loader rather than the one MCC generates, which doesn't load on these boards
([REFERENCE.md](../../REFERENCE.md#why-mccs-loader-doesnt-load)).

## 4. Check that the project includes the files

You don't add files one by one in VS Code: a project made by the MPLAB extension includes every file in its folder.
Open `.vscode/<project>.mplab.json` and check that its `fileSets` has an entry like

```json
{ "include": "**/*", "exclude": "..." }
```

If it does, `clb/bitstream.c`, the driver (`clb_loader.c` or `clb16.c`) and your `main.c` are built from now on. If your project lists its files one by one instead, add them there.

**Edit only `clb/button.v`.** `clb/bitstream.c` and `clb/clb_output_mappings.h` are generated from it: don't edit them,
because `user.cmake` (step 6) rewrites them when the Verilog changes. To change the CLB logic, change `button.v`.

## 5. Write `main.c`

Create `main.c` in the project's root folder with the version for your chip.

**PIC18F56Q35:**

```c
#include <xc.h>
#include <stdint.h>
#include <stdbool.h>
#include "clb/clb_output_mappings.h"   // start_clb_button
#include "clb_loader.h"                 // openclb drivers -d PIC18F56Q35

#pragma config FEXTOSC = OFF, RSTOSC = HFINTOSC_64MHZ
#pragma config CLKOUTEN = OFF, PR1WAY = ON, BBEN = OFF, CSWEN = ON, FCMEN = OFF, FCMENP = OFF, FCMENS = OFF
#pragma config MCLRE = EXTMCLR, PWRTS = PWRT_OFF, MVECEN = OFF, IVT1WAY = ON, LPBOREN = OFF, BOREN = ON
#pragma config BORV = VBOR_1P9, PPS1WAY = ON, STVREN = ON, LVP = ON, XINST = OFF
#pragma config WDTCPS = WDTCPS_31, WDTE = OFF, WDTCWS = WDTCWS_7, WDTCCS = SC
#pragma config BBSIZE = BBSIZE_32768
#pragma config WRTB = OFF, WRTC = OFF, WRTD = OFF, WRTSAF = OFF, WRTAPP = OFF, CP = OFF, CPD = OFF
#pragma config ICSPDIS = OFF, SAFLOCK = OFF, SAFSZ = SAFSZ_DIS
#pragma config CPUHALT = OFF, CLBSU = OFF, CLBSA = 0xFF  // no CLB configuration at start-up: main() loads it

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

    // Load the bitstream into the CLB (clb_loader.c sets the clock first), then enable it.
    if (!CLB_Load((uint32_t)&start_clb_button, CLBCLK_LFINTOSC, NULL)) {
        // the load never finished: blink the LED instead
        RC2PPS = 0x00;
        while (true) { LATCbits.LATC2 ^= 1; for (volatile uint32_t i = 0; i < 200000UL; i++) { } }
    }
    CLBCONbits.CLBEN = 1;

    while (true) {
        // nothing to do: the CLB relays the button to the LED
    }
}
```

**PIC16F13145:**

```c
#include <xc.h>
#include <stdint.h>
#include <stdbool.h>
#include "clb/clb_output_mappings.h"   // start_clb_button
#include "clb16.h"                      // openclb drivers -d PIC16F13145

#pragma config FEXTOSC = OFF, RSTOSC = HFINTOSC_32MHz, CSWEN = ON, FCMEN = OFF
#pragma config MCLRE = EXTMCLR, BOREN = ON, PPS1WAY = OFF, STVREN = ON
#pragma config WDTE = OFF
#pragma config LVP = ON
#pragma config CP = OFF

#define _XTAL_FREQ 32000000UL

#define PPS_IN_SW0   0x13           // CLBIN0PPS value for RC3
#define PPS_OUT_CLB0 0x24           // RxyPPS value for CLBPPSOUT0 on the PIC16F13145

void main(void)
{
    // SW0 = RC3: digital input with the weak pull-up (the button pulls it to GND)
    ANSELCbits.ANSELC3 = 0;
    TRISCbits.TRISC3 = 1;
    WPUCbits.WPUC3 = 1;
    // LED0 = RC2: digital output, lit when low
    ANSELCbits.ANSELC2 = 0;
    LATCbits.LATC2 = 1;
    TRISCbits.TRISC2 = 0;
    // pins <-> CLB
    CLBIN0PPS = PPS_IN_SW0;            // RC3 -> CLBIN0PPS
    RC2PPS = PPS_OUT_CLB0;             // CLBPPSOUT0 -> RC2

    // Load the bitstream, select the clock and enable the CLB (clb16.c does all of it)
    if (CLB16_Start(CLB16_ADDR(start_clb_button), CLB16_CLK_LFINTOSC) != CLB16_OK) {
        // the load failed: blink the LED instead
        RC2PPS = 0x00;
        while (true) { LATCbits.LATC2 ^= 1; __delay_ms(100); }
    }

    while (true) {
        // nothing to do: the CLB relays the button to the LED
    }
}
```

What makes this an **explicit-load** project:
- `CLBSU = OFF` (PIC18F56Q35) means the chip doesn't load the CLB at reset. The PIC16F13145 has no such bit.
- `CLB_Load()` / `CLB16_Start()` copy the bitstream from flash into the CLB with the chip's NVM scanner. Until that
  call has finished, the CLB does nothing; call it early in `main()`.
- If the load fails, the LED blinks instead of following the button.
- The header declares `start_clb_button`. Don't add your own `extern` for it: XC8 rejects it (error 1098).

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
    COMMAND "${OPENCLB}" build ${CLB_SOURCES} --device PIC16F13145 -o "${CLB_DIR}" --symbol clb_button
    DEPENDS ${CLB_SOURCES}
    COMMENT "openclb: Verilog -> CLB bitstream"
    VERBATIM)
```

For the PIC18F56Q35, use `--device PIC18F56Q35`. The driver is copied once, not regenerated.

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
2. Hold **SW0**: **LED0** lights. Release it: the LED goes off. The CPU only loaded the CLB; the CLB relays the button.
3. If LED0 **blinks** instead, the load failed: see below.

## If it doesn't work

| Symptom | Likely cause |
|---|---|
| `openclb` is not recognized in the terminal, or the build stops with `Could not find OPENCLB using the following names: openclb` | VS Code was started before openclb went on PATH. Restart VS Code, or add `HINTS` to `find_program` (step 6) |
| `clb_loader.h` / `clb16.h` not found | `openclb drivers` wasn't run in the project's root folder (step 3) |
| LED0 blinks | `CLB_Load()` / `CLB16_Start()` failed. Check that the bitstream was built for this device (`-d`), and that you use the openclb driver, not MCC's `CLB1_Initialize()` |
| The LED never lights and doesn't blink | Check the PPS lines and the pin set-up against the example for your board |
| XC8 error 1098 "conflicting declarations" | You also wrote your own `extern … start_clb_button;`. Delete it; the header declares it |
| XC8 fails with "unable to redirect stdout" | The project path is too long for Windows' 260-character limit. Move the project to a shorter path |
| The pins act strangely after the board ran other firmware | PPS settings survive programming. Power-cycle the board (unplug and replug it) |

## For the PIC16F13276 Curiosity Nano (EV18Z11A)


Use the PIC16F13145 steps, `button.v` and `main.c` with these changes:

| Step | PIC16F13145 | PIC16F13276 |
|---|---|---|
| Device and pack | PIC16F13145, PIC16F1xxxx_DFP | PIC16F13276, PIC16F1xxxx_DFP (1.32.471 was used) |
| Commands and `user.cmake` | `-d PIC16F13145` | `-d PIC16F13276` (both `build` and `drivers`) |
| Config | as above | add `#pragma config ICSPDIS = OFF` and `#pragma config CLBSU = OFF, CPUHALT = OFF` (no start-up loading) |
| SW0 | RC3 (`ANSELC3`/`TRISC3`/`WPUC3`), `CLBIN0PPS = 0x13` | RE1 (`ANSELE1`/`TRISE1`/`WPUE1`), `CLBIN0PPS = 0x21` |
| LED0 → CLB output | `RC2PPS = 0x24` (CLBPPSOUT0) | `RC2PPS = 0x36` (CLBPPSOUT0) |

Everything else, including the `CLB16_Start()` call, is the same. The full working version is
[`pic16f13276-button-load.X/main.c`](../mplabx/pic16f13276-button-load.X/main.c).
