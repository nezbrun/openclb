# MPLAB X examples: button → CLB → LED

Bare-metal MPLAB X projects (no MCC), one per board and load method. In each, the onboard button SW0 drives the
onboard LED0 **through the CLB**: the CLB design (`clb/button.v`) copies the button pin to the LED pin, and the CPU only
sets the CLB up and then idles. Both are active low, so the LED is lit while the button is held. All use the C
bitstream (`clb/bitstream.c`, from `openclb build --format c`), not a `.S` file.

**Edit only `clb/button.v`** (listed under Important Files). `clb/bitstream.c` (Source Files) and
`clb/clb_output_mappings.h` (Header Files) are generated from it and must not be edited: the pre-build step rewrites
them.

**Each project runs openclb as a pre-build step** (Project Properties > Building > *Execute this line before build*),
so after editing `clb/button.v` you just build again. Building the projects therefore needs openclb on PATH: install
it with the Windows installer and restart MPLAB X. Without openclb, the build stops at the pre-build step with
`process_begin: CreateProcess(NULL, openclb build …) failed`; untick the step to build from the committed
`clb/bitstream.c` instead. All five build this way with MPLAB X v6.35's tools and the openclb 0.1.5 exe (2026-11-28).

**To make such a project yourself**, from an empty MPLAB X project, follow one of the step-by-step guides:
- [HOWTO-MPLABX-CREATE-NEW-PROJECT-AUTOLOAD.md](HOWTO-MPLABX-CREATE-NEW-PROJECT-AUTOLOAD.md): the chip loads the CLB at reset (PIC18F56Q35, PIC16F13276);
- [HOWTO-MPLABX-CREATE-NEW-PROJECT-MANUAL-LOAD.md](HOWTO-MPLABX-CREATE-NEW-PROJECT-MANUAL-LOAD.md): the firmware loads it with the openclb driver (all three chips, and the
  only way on the PIC16F13145).

To add openclb to a project you already have, see [HOWTO-MPLABX-ADD-TO-EXISTING-PROJECT.md](HOWTO-MPLABX-ADD-TO-EXISTING-PROJECT.md).
For VS Code with the MPLAB extensions, see [`../vscode/`](../vscode/).

- **PIC18F56Q35:** the bitstream is a plain `const uint16_t start_clb_button[]` array: `__section()` for explicit
  load, `__at(0xFB00)` for autoload.
- **PIC16:** it's a function whose body holds the words. It is not executable code and is never called: it only lets
  the bitstream live in a `.c` file. A comment above it, and at its declaration in `clb_output_mappings.h`, says so.

| Project | Board | Button | LED | How the CLB gets its configuration |
|---|---|---|---|---|
| `pic18f56q35-button-autoload.X` | PIC18F56Q35 Curiosity Nano (EV55P36A) | RA6 | RC2 | **Autoload**: the chip loads it at reset from 0xFB00 (`CLBSU = ON`, `CLBSA = 0xFB`) |
| `pic18f56q35-button-load.X` | PIC18F56Q35 Curiosity Nano (EV55P36A) | RA6 | RC2 | **Explicit load**: `CLB_Load()` (`clb_loader.c`) |
| `pic16f13276-button-autoload.X` | PIC16F13276 Curiosity Nano (EV18Z11A) | RE1 | RC2 | **Autoload**: the chip loads it at reset from word 0x3F00 (`CLBSU = ON`, `CLBSA = 0x3F`) |
| `pic16f13276-button-load.X` | PIC16F13276 Curiosity Nano (EV18Z11A) | RE1 | RC2 | **Explicit load**: `CLB16_Start()` (`clb16.c`) |
| `pic16f13145-button-load.X` | PIC16F13145 Curiosity Nano (EV06M52A) | RC3 | RC2 | **Explicit load**: `CLB16_Start()` (`clb16.c`) |

There's no PIC16F13145 autoload project. The PIC16F131xx has no automatic CLB configuration at start-up: it has no
CLBSU/CLBSA configuration bits, and `openclb build --autoload` refuses it.

## Using a project

1. MPLAB X → File → Open Project → the `.X` folder.
2. Build (or Clean and Build), then Make and Program Device, or Debug Main Project.

Each project selects the device, its pack, XC8 v4.00 and the board's nEDBG debugger. If a different XC8 or pack
version is installed, pick it under Project Properties.

- **Explicit load:** if the load fails, the firmware blinks the LED instead.
- **Autoload:** the zero words after the bitstream in `clb/bitstream.c` end the chip's start-up image. Don't put
  anything else there. See the openclb README, "Why the zero words".

The debuggers on these boards keep their vectors in separate debug memory, outside user flash. So the autoload address
also works when debugging, and the debug build reserves nothing there.

## Changing the CLB design

Edit `clb/button.v`, then rebuild the bitstream from the `.X` folder. Each project's README has its exact command, e.g.

    %PY% -m openclb build clb\button.v -d PIC16F13276 -o clb --symbol clb_button --format c --autoload 0x3F00

`%PY%` is a Python with openclb installed. The projects don't run openclb as a build step, so they build without it.
To add that, see `..\..\README.md`, "MPLAB X".

## Regenerating the projects

`python make_projects.py` writes all five projects again: the bitstreams, drivers, `main.c` and the MPLAB X files.
It replaces the `.X` folders, so make your own changes in a copy. The MPLAB X settings are those of Microchip's own
MPLAB X example projects (the CLB dice example), without MCC.

## Checked (2026-11-27)

- **Builds:** all five build with MPLAB X v6.35's own tools (`prjMakefilesGenerator`, then `make`), in both the
  production and the debug image. The only warnings are 520, for the driver functions these examples don't call.
- **Autoload images:** the bitstream sits at 0xFB00 (Q35) or word 0x3F00 (PIC16F13276), with the same words as
  openclb's output, followed by the 8 zero words.
- **Files:** each project's `clb\` holds only `button.v`, `bitstream.c` and `clb_output_mappings.h`. Since openclb
  0.1.3 a build writes the record files (`bitstream.json`, `out.fasm`, `timing.txt`) only with `--keep`.
- **On the boards:** all five pass. Each production hex was programmed with pymcuprog, and LED0 follows SW0, lit while
  the button is held:
  - both autoload projects (Q35, PIC16F13276);
  - all three explicit-load projects (Q35, PIC16F13276, PIC16F13145).
- **Not checked here:** opening a project and running a debug session inside the MPLAB X IDE.
