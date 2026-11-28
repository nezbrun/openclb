# Changelog

All notable changes to openclb. Install files for each version are attached to its
[release](https://github.com/nezbrun/openclb/releases).

## Unreleased

### Documentation
- The guides and READMEs say to edit only the Verilog: in MPLAB X it goes under Important Files, while `bitstream.c`
  (Source Files) and `clb_output_mappings.h` (Header Files) are generated and must not be edited.
- README opens with its Contents, then a new section 1, "What is openclb?": what it does, Verilog only, the supported
  chips, what it is not, and where the internet is needed. The other sections move down one (install is now 2, "Using
  openclb in your MPLAB X or VS Code project" 3 with subsections 3.1-3.6, command reference 4, building from source 5, regressions 6).

## 0.1.8 (2026-11-28)

No change to openclb itself (the same code as 0.1.5 to 0.1.7); documentation only.

### Documentation
- README says plainly, at the top and in "Start here", that designs are written in Verilog: no schematic capture or
  graphical editor (a `.clb` file from Microchip's CLB Synthesizer is also accepted).
- README 2.5 explains the PIC16 hardware counter (`CLB_COUNTER`): ports, behaviour, limits, an example and how it was
  tested; the device table has a "Hardware counter" column.

## 0.1.7 (2026-11-28)

No change to openclb itself (the same code as 0.1.5 and 0.1.6); new example projects and documentation.

### Examples
- `examples/vscode/` has the five button → CLB → LED projects as VS Code projects for the MPLAB extensions, the twins of
  `examples/mplabx/`: the same code, plus `.vscode/<name>.mplab.json` and a `user.cmake` that reruns openclb when the
  Verilog changes. `examples/vscode/make_projects.py` generates them from the MPLAB X projects. All five build with
  the extensions' CMake/Ninja, with hex files identical to the MPLAB X builds.

### Documentation
- README "Start here" gives MPLAB X and VS Code parallel parts; two control characters in the README fixed.
- README sections "2.4 MPLAB X" and "2.5 VS Code" removed: they only repeated Start here. Firmware, Verilog and autoload
  are now 2.4, 2.5 and 2.6.
- The README's device table says how the CLB is loaded: manual load on every chip, start-up loading (`--autoload`) as an
  option on the PIC18-Q35 and PIC16F132xx, manual load only on the PIC16F131xx.
- "Bare metal (no MCC)" stated where it applies: the new-project HOWTOs' titles, Start here, the VS Code example
  READMEs; the add-to-existing guides say they work for bare-metal and MCC projects alike.
- The four new-project HOWTOs call steps 2 and 3 the "initial" design and bitstream: run once by hand, after which the
  build (pre-build step or `user.cmake`, step 6) regenerates the bitstream.

## 0.1.6 (2026-11-28)

No change to openclb itself (the same code as 0.1.5); new documentation and example-project settings.

### Documentation
- README section 2 starts with "Start here": the example projects and two new step-by-step guides for creating an
  MPLAB X project from scratch (`examples/mplabx/HOWTO-MPLABX-CREATE-NEW-PROJECT-AUTOLOAD.md` and
  `…-MANUAL-LOAD.md`).
- Deep background and test records moved from the README to `REFERENCE.md`: what `bitstream.c` contains, why
  `--autoload` writes zero words, why MCC's loader doesn't load, and the MPLAB X, VS Code and `clb_ble` test results.
- VS Code guides in `examples/vscode/`: `HOWTO-VSCODE-CREATE-NEW-PROJECT-AUTOLOAD.md` and `…-MANUAL-LOAD.md` (the same
  two cases as for MPLAB X), and `HOWTO-VSCODE-ADD-TO-EXISTING-PROJECT.md`. The MPLAB X details for an existing
  project, including the pre-build step, moved from the README to `examples/mplabx/HOWTO-MPLABX-ADD-TO-EXISTING-PROJECT.md`;
  README 2.4 and 2.5 now list the guides with a short summary.
- The MPLAB X example projects run openclb as a pre-build step (`make_projects.py` sets it), so editing `button.v` and
  building again is enough; building them needs openclb on PATH. All five build this way with the 0.1.5 exe. The
  HOWTOs make the pre-build step (MPLAB X) and `user.cmake` (VS Code) a regular step instead of an optional one.
- README: the pre-build step explained (and why a team should pin the openclb version), Windows-only testing stated,
  and why the PIC16F131xx can't load the CLB at start-up.

## 0.1.5 (2026-11-28)

### Changed
- **`openclb build` writes `bitstream.c` by default.** `--format S` writes the MCC-style `bitstream.S`, the default up
  to 0.1.4. Reasons: the project needs no assembler source, the header declares the bitstream with the right type,
  and `--autoload` is plain C. The words in flash are the same; only where the linker puts them differs. A build that
  relied on the old default now gets `bitstream.c` and removes the `bitstream.S` openclb wrote earlier: add
  `--format S` to keep the assembler file.
- `--symbol` help describes the C names (`start_<sym>`) rather than only the assembler labels.

### Documentation
- README reorganised: install, use in MPLAB X / VS Code projects, a command reference (synopsis, every option with
  its default, files, exit status, examples), building from source, and where the internet is needed for each.

### Fixed
- `openclb build --help`: `--format c` now says the PIC18-Q35 gets a word-aligned `const` array and only the PIC16 gets
  the never-called function. The text had not been updated in 0.1.2.

## 0.1.4 (2026-11-27)

### Added
- `(* clb_ble = N *)` on a PIC16 output port fixes the BLE that drives it. `"auto"` or no attribute lets the placer
  choose, as before. A BLE the chip doesn't allow for that output is an error that lists the allowed ones, and so are two
  different signals on one BLE. `clb_output_mappings.h` marks a fixed output. Builds without the attribute are unchanged.
  Tested on the PIC16F13145 and PIC16F13276 boards with all eight `PPS_OEn` enables fixed away from the placer's choice.

### Release files
- 2026-11-28: added a Windows installer, `openclb-0.1.4-win64-setup.exe` (`tools/build_installer.py`, Inno Setup). It
  holds the same files as `openclb-0.1.4-win64.zip`, installs per user (no administrator rights) or for all users, adds
  openclb to PATH by default, and its uninstaller takes the PATH entry out again. openclb itself is unchanged.

## 0.1.3 (2026-11-27)

### Changed
- `openclb build` writes only what the firmware needs: `bitstream.S` (or `.c`) and `clb_output_mappings.h`. The
  record files `bitstream.json`, `out.fasm`, `timing.txt`, `synth.json` and `yosys.log` need `--keep`. The timing
  estimate is still printed.
- A build without `--keep` removes record files that an earlier openclb build left in the output folder. It recognises
  them by content and reports and leaves any other file with the same name.

## 0.1.2 (2026-11-27)

### Changed
- PIC18-Q35 `--format c`: the words are a plain `const uint16_t` array, with no function and no inline assembly.
  `__section()` keeps it word-aligned, which the CLB scanner needs: a plain large const array can land at an odd
  address. `--autoload` uses `__at()`, with the eight zero words as the array's last elements.
- PIC16 `--format c` keeps the function form. The file and the header's declaration now say clearly that it is not
  executable code and must never be called. PIC16 output is otherwise byte-identical.

## 0.1.1 (2026-11-27)

### Added
- `--format c` writes `bitstream.c` instead of `bitstream.S`, so no assembler file is needed in the project. The words
  are the body of a never-called function `start_<sym>` (kept by XC8 with `FNROOT`), followed by an `_end_<sym>` label.
  With it, `clb_output_mappings.h` declares `start_<sym>`/`end_<sym>` and `CLB_<SYM>_WORDS`/`_SIZE`, so firmware must
  include the header. The default `.S` output is unchanged.
- `--autoload ADDR` places the bitstream at a fixed address so the chip configures the CLB at start-up
  (`CLBSU = ON`, `CLBSA = ADDR >> 8`). PIC18-Q35 and PIC16F132xx only; suggested addresses 0xFB00 (PIC18F56Q35) and
  0x3F00 (PIC16F13276).

### Fixed
- `--autoload` writes eight zero words straight after the bitstream. The start-up loader reads past the bitstream, and
  on the PIC16F13276 string constants or erased flash there stopped the firmware from starting. Builds without
  `--autoload` are byte-identical.

## 0.1.0 (2026-11-25)

First release: the Python port of the reverse-engineered CLB flow, with output identical to the original JavaScript
tools for the FASM, the bitstreams and the simulators.

- `openclb build`: Verilog (`.v`/`.sv` files or a folder) or one CLB Synthesizer `.clb` file to `bitstream.S` and
  `clb_output_mappings.h`, for the PIC18-Q35, PIC16F131xx and PIC16F132xx families. Yosys runs as WebAssembly
  (`yowasp-yosys`), so nothing native needs installing. Every build checks the bitstream against the synthesized netlist
  in a simulator and exits 1 on a design error or a failed check. Options `--device`, `--out`, `--top`, `--symbol`,
  `--seed`, `--clkdiv` and `--fclb` (PIC16 timing warning).
- `openclb drivers`, `openclb devices` and `openclb selftest`.
- C drivers: `clb_loader` for the PIC18-Q35 and `clb16` for the PIC16 families.
- Release files: wheel, offline zip with every dependency wheel, and a standalone Windows exe zip.
- Rebuilt on 2026-11-26 with the same version number. This added the regressions as `python -m openclb.regress` and a
  fix for the PIC16 self-check, which had rejected designs that use `CLB_TMR0_IN`/`CLB_TMR1_IN`.
