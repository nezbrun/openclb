# VS Code (MPLAB extensions): step-by-step guides

How to use openclb in VS Code with Microchip's MPLAB extensions. There are no ready-made VS Code projects here: the
guides build the same button → CLB → LED design as the MPLAB X example projects in [`../mplabx/`](../mplabx/), whose
code passes on the boards.

- [HOWTO-VSCODE-CREATE-NEW-PROJECT-AUTOLOAD.md](HOWTO-VSCODE-CREATE-NEW-PROJECT-AUTOLOAD.md): a new project in which
  the chip loads the CLB at reset (PIC18F56Q35, PIC16F13276).
- [HOWTO-VSCODE-CREATE-NEW-PROJECT-MANUAL-LOAD.md](HOWTO-VSCODE-CREATE-NEW-PROJECT-MANUAL-LOAD.md): a new project in
  which the firmware loads the CLB with the openclb driver (all three chips, and the only way on the PIC16F13145).
- [HOWTO-VSCODE-ADD-TO-EXISTING-PROJECT.md](HOWTO-VSCODE-ADD-TO-EXISTING-PROJECT.md): adding openclb to a project you
  already have, including the `user.cmake` that rebuilds the bitstream when the Verilog changes.

The CMake part (`user.cmake`) was tested with the extensions' CMake 4.5 and Ninja 1.13 and XC8 v4.00
([REFERENCE.md](../../REFERENCE.md#vs-code-cmake-recipe)). The extension's own screens (creating, building and
programming a project) weren't driven in testing, and their wording can differ between extension versions.
