# VS Code (MPLAB extensions) examples: button → CLB → LED

How to use openclb in VS Code with Microchip's MPLAB extensions: five ready-made bare-metal projects (no MCC) and
step-by-step guides. They build the same button → CLB → LED design, with the same code, as the MPLAB X example
projects in [`../mplabx/`](../mplabx/), which pass on the boards.

## Projects

| Project | Board | How the CLB gets its configuration |
|---|---|---|
| `pic18f56q35-button-autoload` | PIC18F56Q35 Curiosity Nano (EV55P36A) | **Autoload**: the chip loads it at reset from 0xFB00 |
| `pic18f56q35-button-load` | PIC18F56Q35 Curiosity Nano (EV55P36A) | **Manual load**: `CLB_Load()` (`clb_loader.c`) |
| `pic16f13276-button-autoload` | PIC16F13276 Curiosity Nano (EV18Z11A) | **Autoload**: the chip loads it at reset from word 0x3F00 |
| `pic16f13276-button-load` | PIC16F13276 Curiosity Nano (EV18Z11A) | **Manual load**: `CLB16_Start()` (`clb16.c`) |
| `pic16f13145-button-load` | PIC16F13145 Curiosity Nano (EV06M52A) | **Manual load**: `CLB16_Start()` (`clb16.c`) |

Each is the VS Code twin of `../mplabx/<name>.X`: the same `main.c`, `clb/` and driver, plus
`.vscode/<name>.mplab.json` (the extension's project file: device, pack, XC8 v4.00, the board's debugger, and every file
in the folder included) and `cmake/<name>/default/user.cmake`, which reruns openclb when `clb/button.v` changes.

- **Edit only `clb/button.v`.** `clb/bitstream.c` and `clb/clb_output_mappings.h` are generated from it and must not
  be edited: `user.cmake` rewrites them when the Verilog changes.
- **Open** a project folder in VS Code (File > Open Folder) with the MPLAB extensions installed. The extension
  generates the rest of `cmake/<name>/default/` (not kept in git). Select the board when it asks for the tool, then
  build and program with its commands.
- **Needs openclb on PATH** (the Windows installer adds it; restart VS Code afterwards). Without it the build stops
  with `Could not find OPENCLB using the following names: openclb`; delete `user.cmake` to build from the committed
  `clb/bitstream.c` instead.
- **Tested** (2026-11-28): all five build with the MPLAB extensions' CMake 4.5 and Ninja 1.13 and the openclb 0.1.6
  exe (with the CMake files the extension generates recreated for the test); openclb runs and leaves `bitstream.c`
  unchanged, and each hex is byte-identical to its MPLAB X twin's. Opening them in the extension itself wasn't tried.
- `make_projects.py` regenerates them from the MPLAB X projects (run `../mplabx/make_projects.py` first if those
  changed).

## Guides

- [HOWTO-VSCODE-CREATE-NEW-PROJECT-AUTOLOAD.md](HOWTO-VSCODE-CREATE-NEW-PROJECT-AUTOLOAD.md): a new project in which
  the chip loads the CLB at reset (PIC18F56Q35, PIC16F13276).
- [HOWTO-VSCODE-CREATE-NEW-PROJECT-MANUAL-LOAD.md](HOWTO-VSCODE-CREATE-NEW-PROJECT-MANUAL-LOAD.md): a new project in
  which the firmware loads the CLB with the openclb driver (all three chips, and the only way on the PIC16F13145).
- [HOWTO-VSCODE-ADD-TO-EXISTING-PROJECT.md](HOWTO-VSCODE-ADD-TO-EXISTING-PROJECT.md): adding openclb to a project you
  already have, including the `user.cmake` that rebuilds the bitstream when the Verilog changes.

The CMake part (`user.cmake`) was tested with the extensions' CMake 4.5 and Ninja 1.13 and XC8 v4.00
([REFERENCE.md](../../REFERENCE.md#vs-code-cmake-recipe)). The extension's own screens (creating, building and
programming a project) weren't driven in testing, and their wording can differ between extension versions.
