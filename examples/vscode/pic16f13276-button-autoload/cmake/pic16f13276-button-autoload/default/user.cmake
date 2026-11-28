# openclb: rebuild the CLB bitstream when the Verilog changes (needs openclb on PATH).
# The MPLAB extension includes this file from the generated CMakeLists.txt next to it and never overwrites it.
# Options as for MPLAB X's pre-build step in ../mplabx/pic16f13276-button-autoload.X; --format c is explicit so an openclb older than
# 0.1.5 (default .S) still writes bitstream.c.
find_program(OPENCLB openclb REQUIRED)
set(CLB_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../../../clb")
cmake_path(NORMAL_PATH CLB_DIR)
file(GLOB CLB_SOURCES CONFIGURE_DEPENDS "${CLB_DIR}/*.v" "${CLB_DIR}/*.sv")
add_custom_command(
    OUTPUT  "${CLB_DIR}/bitstream.c" "${CLB_DIR}/clb_output_mappings.h"
    COMMAND "${OPENCLB}" build ${CLB_SOURCES} -d PIC16F13276 -o "${CLB_DIR}" --symbol clb_button --format c --autoload 0x3F00
    DEPENDS ${CLB_SOURCES}
    COMMENT "openclb: Verilog -> CLB bitstream"
    VERBATIM)
