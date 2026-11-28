# Add openclb to an existing VS Code project (MPLAB extensions)

How to add a CLB design built by openclb to a project you already have in VS Code with Microchip's MPLAB extensions.
To start from an empty project instead, follow
[HOWTO-VSCODE-CREATE-NEW-PROJECT-AUTOLOAD.md](HOWTO-VSCODE-CREATE-NEW-PROJECT-AUTOLOAD.md) (the chip loads the CLB at
reset) or [HOWTO-VSCODE-CREATE-NEW-PROJECT-MANUAL-LOAD.md](HOWTO-VSCODE-CREATE-NEW-PROJECT-MANUAL-LOAD.md) (the
firmware loads it).

It works the same for a bare-metal project and for one made with MCC; for MCC, see the note on MCC's CLB module in
the steps.

Tested with the MPLAB extensions' CMake/Ninja build (CMake 4.5, Ninja 1.13, XC8 v4.00) on PIC18F56Q35 projects.
Nothing here needs the internet. The commands assume the Verilog is in a `clb` folder in the project root.

## Steps

1. **Generate the files once**, from the project's root folder (Terminal → New Terminal opens there):
   ```
   openclb build clb\design.v --device PIC18F56Q35 -o clb
   openclb drivers --device PIC18F56Q35 -o .
   ```

   **Already have a design from MCC's CLB module?** The MCC project holds its `.clb` design file, made with Microchip's
   online CLB Synthesizer. You can build that instead of writing Verilog:
   ```
   openclb build path\to\design.clb -o clb --format S
   ```
   The device comes from the file (see [README 3.7](../../README.md#37-importing-a-clb-synthesizer-clb-file)).
   Use `--format S` for MCC projects: MCC's `clb1.c` declares the label itself (`extern uint16_t start_clb_config;` on the
   PIC16, `uint32_t` on the PIC18-Q35), which matches `bitstream.S`. On the PIC16 the default `bitstream.c` makes XC8 stop
   with error 1098 ("conflicting declarations"); on the PIC18-Q35 it happens to build, but `--format S` is what was
   tested there too. In `user.cmake` (step 3), set `CLB_SOURCES` to the `.clb` instead of the `file(GLOB ...)` line,
   add `--format S` to the command and use `bitstream.S` as the OUTPUT. An MCC project often lists its files by pattern (e.g. `mcc_generated_files/clb/**/*`)
   rather than including everything: add `clb/**/*` and leave MCC's `clbBitstream.S` out. To change such a design
   later, edit it in Microchip's tool and rebuild. Tested on Microchip's PIC16F13145 dice and PIC18F56Q35 out-of-box
   examples ([REFERENCE.md](../../REFERENCE.md#clb-import-in-an-mcc-project)).
2. **Make sure the project includes them.** A project made by the MPLAB extension usually includes every file in its
   folder: `.vscode/<project>.mplab.json` has `"include": "**/*"` in its `fileSets`. Then `clb/bitstream.c` and the
   driver's `.c` are built without further steps. If your project lists its files one by one instead, add
   `clb/bitstream.c` and the driver's `.c` there. In your `main.c`: `#include "clb/clb_output_mappings.h"` and the
   driver header. Edit only the Verilog: `clb/bitstream.c` and `clb/clb_output_mappings.h` are generated from it and
   rewritten by `openclb build` (or `user.cmake`, step 3). If the project was made with MCC's CLB module, remove MCC's `clbBitstream.S` from it and load the
   CLB with the openclb driver (see [README 3.4](../../README.md#34-firmware)).
3. **Rebuild the bitstream when the Verilog changes** (recommended). Create `user.cmake` next to the generated
   `cmake/<project>/<configuration>/CMakeLists.txt` (the folder appears once the extension has configured the
   project). The extension includes this file and never overwrites it:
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
A design error fails the build with openclb's message. Test results: [REFERENCE.md](../../REFERENCE.md#vs-code-cmake-recipe).

The step runs openclb on every machine that builds the project, so the team advice for MPLAB X's pre-build step
applies here too: see "Every machine regenerates the bitstream" in
[HOWTO-MPLABX-ADD-TO-EXISTING-PROJECT.md](../mplabx/HOWTO-MPLABX-ADD-TO-EXISTING-PROJECT.md#about-the-pre-build-step).

Windows has a 260-character path limit. XC8 fails with *"unable to redirect stdout"* when the project folder is
nested so deeply that its object paths go past it. This affects any XC8 project, not only openclb.
