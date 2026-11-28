# Add openclb to an existing MPLAB X project

How to add a CLB design built by openclb to an MPLAB X project you already have. To start from an empty project
instead, follow [HOWTO-MPLABX-CREATE-NEW-PROJECT-AUTOLOAD.md](HOWTO-MPLABX-CREATE-NEW-PROJECT-AUTOLOAD.md) (the chip
loads the CLB at reset) or [HOWTO-MPLABX-CREATE-NEW-PROJECT-MANUAL-LOAD.md](HOWTO-MPLABX-CREATE-NEW-PROJECT-MANUAL-LOAD.md)
(the firmware loads it).

It works the same for a bare-metal project and for one made with MCC; for MCC, see the note on MCC's CLB module in
the steps.

Tested with MPLAB X v6.35's build tools (`prjMakefilesGenerator` + `make`) and XC8 v4.00: the five button → CLB → LED
projects in this folder, and a pre-build step on Microchip's PIC16F13145 dice example. Nothing here needs the
internet. The commands below assume the Verilog is in a `clb` folder next to the `.X` folder; adjust the paths to suit.

## Steps

1. **Generate the files once**, before opening the project, from the project's root folder:
   ```
   openclb build clb\design.v --device PIC16F13145 -o clb
   openclb drivers --device PIC16F13145 -o .
   ```
   MPLAB X will not open a project that refers to a missing file.

   **Already have a design from MCC's CLB module?** The MCC project holds its `.clb` design file, made with Microchip's
   online CLB Synthesizer. You can build that instead of writing Verilog:
   ```
   openclb build path\to\design.clb -o clb --format S
   ```
   The device comes from the file (see [README 3.7](../../README.md#37-importing-a-clb-synthesizer-clb-file)).
   Use `--format S` for MCC projects: MCC's `clb1.c` declares the label itself (`extern uint16_t start_clb_config;` on the
   PIC16, `uint32_t` on the PIC18-Q35), which matches `bitstream.S`. On the PIC16 the default `bitstream.c` makes XC8 stop
   with error 1098 ("conflicting declarations"); on the PIC18-Q35 it happens to build, but `--format S` is what was
   tested there too. Use the same line in the
   pre-build step (step 4), and put `clb\bitstream.S` in Source Files where MCC's `clbBitstream.S` was. To change such
   a design later, edit it in Microchip's tool and rebuild. Tested on Microchip's PIC16F13145 dice and PIC18F56Q35
   out-of-box examples ([REFERENCE.md](../../REFERENCE.md#clb-import-in-an-mcc-project)).
2. **Add them to the project:** `clb\bitstream.c` and the driver (`clb16.c` or `clb_loader.c`) to Source Files; the
   headers to Header Files if you like; and your Verilog (`clb\design.v`) to Important Files, so you can edit it in the
   IDE. Edit only the Verilog: `bitstream.c` and `clb_output_mappings.h` are generated from it and rewritten by the
   next build (step 4) or `openclb build`. In your `main.c`: `#include "clb/clb_output_mappings.h"` and the driver header.
3. **If the project was made with MCC's CLB module**, remove MCC's `clbBitstream.S` from the project and build with
   `--format S` (see above; required on the PIC16). MCC's `clb1.c` may then stay for the build, but load the CLB with the openclb driver, not
   `CLB1_Initialize()`: see [README 3.4](../../README.md#34-firmware).
4. **Rebuild the bitstream on every build** (recommended; the example projects do). Project Properties → Building → tick *Execute this line before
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

For the firmware side (including the header and the loader call), see [README 3.4](../../README.md#34-firmware). For
start-up loading, see [README 3.6](../../README.md#36-automatic-clb-configuration-at-start-up---autoload-addr).

## About the pre-build step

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

Test results for the pre-build step: [REFERENCE.md](../../REFERENCE.md#mplab-x-pre-build-step).
