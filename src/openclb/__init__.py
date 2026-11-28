"""openclb: offline Verilog-to-bitstream flow for the Configurable Logic Block of PIC18F56Q35 (Q35) and
PIC16F131xx / PIC16F132xx microcontrollers.

Subpackages:
  openclb.q35    PIC18F56Q35 family: architecture, place and route, assembler, simulators, timing
  openclb.pic16  PIC16F131xx / PIC16F132xx: the same
Modules:
  openclb.yosys  Yosys (yowasp-yosys, WebAssembly, no native install) with the CLB cell library and mapping
  openclb.clb2v  CLB Synthesizer design files (.clb) -> Verilog
  openclb.cli    the `openclb` command
"""
__version__ = "0.1.10"
