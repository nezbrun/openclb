"""Generate the MPLAB X button -> LED example projects (bare metal, C bitstreams) in this folder.

  python make_projects.py            (needs openclb installed in this Python)

Each <name>.X project is self-contained: main.c, clb/button.v and what `openclb build --format c` wrote for it
(clb/bitstream.c, clb/clb_output_mappings.h, ...), the CLB driver for the explicit-load projects, and the MPLAB X files
(Makefile, nbproject/project.xml, nbproject/configurations.xml). Running this again rewrites the projects: it deletes
every file in them first (including MPLAB X's build output and private settings), so make your own changes in a copy. The nbproject settings are those of Microchip's own
MPLAB X example projects (pic16f13276-clb-dice-mplab-mcc), without MCC, for XC8 v4.00 and the nEDBG debugger.
"""
import os
import re
import subprocess
import sys
import time
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
XC8_VERSION = '4.00'

# ---------------------------------------------------------------------------------------------------------------------
# The CLB designs: the button pin straight to the LED pin, through the CLB. Both are active low on these boards (SW0
# pulls to GND, the LED is lit by a low), so a plain copy lights the LED while the button is held.

V_Q35 = """// PIC18F56Q35 Curiosity Nano: SW0 (RA6, via CLBIN0PPS) -> CLB -> LED0 (RC2, via CLBOUTL0)
// Both are active low, so the LED is lit while SW0 is held. The input is synchronised to the CLB clock.
module main(CLK, CLBIN0PPS_sync, CLBOUTL0_async);
    input  CLK, CLBIN0PPS_sync;
    output CLBOUTL0_async;
    assign CLBOUTL0_async = CLBIN0PPS_sync;
endmodule
"""

V_PIC16 = """// {board}: SW0 ({sw}, via CLBIN0PPS) -> CLB -> LED0 (RC2, via CLBPPSOUT0)
// Both are active low, so the LED is lit while SW0 is held. The input is synchronised to the CLB clock.
module main(CLK, CLBIN0PPS_sync, PPS_OUT0);
    input  CLK, CLBIN0PPS_sync;
    output PPS_OUT0;
    assign PPS_OUT0 = CLBIN0PPS_sync;
endmodule
"""

# ---------------------------------------------------------------------------------------------------------------------
# Configuration bits (bare metal: every setting the firmware relies on is here)

CFG_Q35 = """#pragma config FEXTOSC = OFF, RSTOSC = HFINTOSC_64MHZ
#pragma config CLKOUTEN = OFF, PR1WAY = ON, BBEN = OFF, CSWEN = ON, FCMEN = OFF, FCMENP = OFF, FCMENS = OFF
#pragma config MCLRE = EXTMCLR, PWRTS = PWRT_OFF, MVECEN = OFF, IVT1WAY = ON, LPBOREN = OFF, BOREN = ON
#pragma config BORV = VBOR_1P9, PPS1WAY = ON, STVREN = ON, LVP = ON, XINST = OFF
#pragma config WDTCPS = WDTCPS_31, WDTE = OFF, WDTCWS = WDTCWS_7, WDTCCS = SC
#pragma config BBSIZE = BBSIZE_32768
#pragma config WRTB = OFF, WRTC = OFF, WRTD = OFF, WRTSAF = OFF, WRTAPP = OFF, CP = OFF, CPD = OFF
#pragma config ICSPDIS = OFF, SAFLOCK = OFF, SAFSZ = SAFSZ_DIS
"""

CFG_PIC16 = """#pragma config FEXTOSC = OFF, RSTOSC = HFINTOSC_32MHz, CSWEN = ON, FCMEN = OFF
#pragma config MCLRE = EXTMCLR, BOREN = ON, PPS1WAY = OFF, STVREN = ON
#pragma config WDTE = OFF
#pragma config LVP = ON
#pragma config CP = OFF
"""

# ---------------------------------------------------------------------------------------------------------------------
# main.c per project

MAIN_Q35 = """/*
 * {title}
 *
 * PIC18F56Q35 Curiosity Nano (EV55P36A), bare metal (no MCC). SW0 (RA6) -> CLB -> LED0 (RC2): the LED is lit while
 * the button is held. The relay is done entirely by the CLB (clb/button.v); the CPU only sets it up and then idles.
 * {how}
 */
#include <xc.h>
#include <stdint.h>
#include <stdbool.h>
#include "clb/clb_output_mappings.h"   // start_clb_button, CLB_AUTOLOAD_* (from openclb build --format c)
{include}
{cfg}{cfg_clb}
#define CLBCLK_LFINTOSC 0xA0           // CLB clock = LFINTOSC (31 kHz), divider /1

void main(void)
{{
    // SW0 = RA6: digital input with the weak pull-up (the button pulls it to GND)
    ANSELAbits.ANSELA6 = 0;
    TRISAbits.TRISA6 = 1;
    WPUAbits.WPUA6 = 1;
    // LED0 = RC2: digital output, lit when low
    ANSELCbits.ANSELC2 = 0;
    LATCbits.LATC2 = 1;
    TRISCbits.TRISC2 = 0;
    // pins <-> CLB (before any PPS lock; PPS1WAY = ON allows one lock per reset, and this firmware never locks)
    CLBIN0PPS = 0x06;                  // RA6 -> CLBIN0PPS
    RC2PPS = 0x2E;                     // CLBOUTL0 -> RC2
{body}
    while (true) {{
        // nothing to do: the CLB relays the button to the LED
    }}
}}
"""

BODY_Q35_AUTO = """
    // The chip has already loaded the bitstream into the CLB at reset (CLBSU = ON, CLBSA). Clock it and enable it.
    OSCENbits.LFOEN = 1;
    CLBCONbits.CLBEN = 0;
    CLBCLK = CLBCLK_LFINTOSC;
    CLBCONbits.CLBEN = 1;
"""

BODY_Q35_LOAD = """
    // Load the bitstream into the CLB with the NVM scanner (clb_loader.c sets the clock first), then enable it.
    if (!CLB_Load((uint32_t)&start_clb_button, CLBCLK_LFINTOSC, NULL)) {
        // the scanner never finished: blink the LED instead
        RC2PPS = 0x00;
        while (true) { LATCbits.LATC2 ^= 1; for (volatile uint32_t i = 0; i < 200000UL; i++) { } }
    }
    CLBCONbits.CLBEN = 1;
"""

MAIN_PIC16 = """/*
 * {title}
 *
 * {board} Curiosity Nano ({kit}), bare metal (no MCC). SW0 ({sw}) -> CLB -> LED0 (RC2): the LED is lit while the
 * button is held. The relay is done entirely by the CLB (clb/button.v); the CPU only sets it up and then idles.
 * {how}
 */
#include <xc.h>
#include <stdint.h>
#include <stdbool.h>
#include "clb/clb_output_mappings.h"   // start_clb_button, CLB_AUTOLOAD_* (from openclb build --format c)
{include}
{cfg}{cfg_clb}
#define _XTAL_FREQ 32000000UL
{ppsdefs}
void main(void)
{{
    // SW0 = {sw}: digital input with the weak pull-up (the button pulls it to GND)
{sw_setup}
    // LED0 = RC2: digital output, lit when low
    ANSELCbits.ANSELC2 = 0;
    LATCbits.LATC2 = 1;
    TRISCbits.TRISC2 = 0;
    // pins <-> CLB
    CLBIN0PPS = PPS_IN_SW0;            // {sw} -> CLBIN0PPS
    RC2PPS = PPS_OUT_CLB0;             // CLBPPSOUT0 -> RC2
{body}
    while (true) {{
        // nothing to do: the CLB relays the button to the LED
    }}
}}
"""

BODY_PIC16_AUTO = """
    // The chip has already loaded the bitstream into the CLB at reset (CLBSU = ON, CLBSA). Clock it and enable it.
    OSCENbits.LFOEN = 1;
    CLBCONbits.EN = 0;
    CLBCLK = 7;                        // LFINTOSC (31 kHz)
    CLBCONbits.EN = 1;
"""

BODY_PIC16_LOAD = """
    // Load the bitstream with the NVM scanner, select the clock and enable the CLB (clb16.c does all of it)
    if (CLB16_Start(CLB16_ADDR(start_clb_button), CLB16_CLK_LFINTOSC) != CLB16_OK) {
        // the load failed: blink the LED instead
        RC2PPS = 0x00;
        while (true) { LATCbits.LATC2 ^= 1; __delay_ms(100); }
    }
"""

# ---------------------------------------------------------------------------------------------------------------------
# MPLAB X project files

MAKEFILE = """#
#  There exist several targets which are by default empty and which can be
#  used for execution of your targets. These targets are usually executed
#  before and after some main targets. They are:
#
#     .build-pre:              called before 'build' target
#     .build-post:             called after 'build' target
#     .clean-pre:              called before 'clean' target
#     .clean-post:             called after 'clean' target
#     .clobber-pre:            called before 'clobber' target
#     .clobber-post:           called after 'clobber' target
#     .all-pre:                called before 'all' target
#     .all-post:               called after 'all' target
#     .help-pre:               called before 'help' target
#     .help-post:              called after 'help' target
#
#  Targets beginning with '.' are not intended to be called on their own.
#
#  Main targets can be executed directly, and they are:
#
#     build                    build a specific configuration
#     clean                    remove built files from a configuration
#     clobber                  remove all built files
#     all                      build all configurations
#     help                     print help mesage
#
#  Targets .build-impl, .clean-impl, .clobber-impl, .all-impl, and
#  .help-impl are implemented in nbproject/makefile-impl.mk.
#
#  Available make variables:
#
#     CND_BASEDIR                base directory for relative paths
#     CND_DISTDIR                default top distribution directory (build artifacts)
#     CND_BUILDDIR               default top build directory (object files, ...)
#     CONF                       name of current configuration
#     CND_ARTIFACT_DIR_${CONF}   directory of build artifact (current configuration)
#     CND_ARTIFACT_NAME_${CONF}  name of build artifact (current configuration)
#     CND_ARTIFACT_PATH_${CONF}  path to build artifact (current configuration)
#     CND_PACKAGE_DIR_${CONF}    directory of package (current configuration)
#     CND_PACKAGE_NAME_${CONF}   name of package (current configuration)
#     CND_PACKAGE_PATH_${CONF}   path to package (current configuration)
#
# NOCDDL


# Environment
MKDIR=mkdir
CP=cp
CCADMIN=CCadmin
RANLIB=ranlib


# build
build: .build-post

.build-pre:
# Add your pre 'build' code here...

.build-post: .build-impl
# Add your post 'build' code here...


# clean
clean: .clean-post

.clean-pre:
# Add your pre 'clean' code here...
# WARNING: the IDE does not call this target since it takes a long time to
# simply run make. Instead, the IDE removes the configuration directories
# under build and dist directly without calling make.
# This target is left here so people can do a clean when running a clean
# outside the IDE.

.clean-post: .clean-impl
# Add your post 'clean' code here...


# clobber
clobber: .clobber-post

.clobber-pre:
# Add your pre 'clobber' code here...

.clobber-post: .clobber-impl
# Add your post 'clobber' code here...


# all
all: .all-post

.all-pre:
# Add your pre 'all' code here...

.all-post: .all-impl
# Add your post 'all' code here...


# help
help: .help-post

.help-pre:
# Add your pre 'help' code here...

.help-post: .help-impl
# Add your post 'help' code here...



# include project implementation makefile
include nbproject/Makefile-impl.mk

# include project make variables
include nbproject/Makefile-variables.mk
"""

PROJECT_XML = """<?xml version="1.0" encoding="UTF-8"?>
<project xmlns="http://www.netbeans.org/ns/project/1">
    <type>com.microchip.mplab.nbide.embedded.makeproject</type>
    <configuration>
        <data xmlns="http://www.netbeans.org/ns/make-project/1">
            <name>{name}</name>
            <creation-uuid>{uuid}</creation-uuid>
            <make-project-type>0</make-project-type>
            <sourceEncoding>UTF-8</sourceEncoding>
            <make-dep-projects/>
            <sourceRootList/>
            <confList>
                <confElem>
                    <name>default</name>
                    <type>2</type>
                </confElem>
            </confList>
            <formatting>
                <project-formatting-style>false</project-formatting-style>
            </formatting>
        </data>
    </configuration>
</project>
"""

TOOL_PROPS = """        <property key="AutoSelectMemRanges" value="auto"/>
        <property key="Freeze Peripherals" value="true"/>
        <property key="communication.activationmode" value="nohv"/>
        <property key="communication.interface" value="${communication.interface.default}"/>
        <property key="communication.speed" value="${communication.speed.default}"/>
        <property key="debugoptions.debug-startup" value="Use system settings"/>
        <property key="debugoptions.reset-behaviour" value="Use system settings"/>
        <property key="debugoptions.useswbreakpoints" value="false"/>
        <property key="event.recorder.debugger.behavior" value="Running"/>
        <property key="event.recorder.enabled" value="false"/>
        <property key="event.recorder.scvd.files" value=""/>
        <property key="firmware.path" value="Press to browse for a specific firmware version"/>
        <property key="firmware.toolpack" value="Press to select which tool pack to use"/>
        <property key="firmware.update.action" value="firmware.update.use.latest"/>
        <property key="freeze.timers" value="false"/>
        <property key="lastid" value=""/>
        <property key="memories.aux" value="false"/>
        <property key="memories.bootflash" value="true"/>
        <property key="memories.configurationmemory" value="true"/>
        <property key="memories.configurationmemory2" value="true"/>
        <property key="memories.dataflash" value="true"/>
        <property key="memories.eeprom" value="true"/>
        <property key="memories.exclude.configurationmemory" value="true"/>
        <property key="memories.flashdata" value="true"/>
        <property key="memories.id" value="true"/>
        <property key="memories.instruction.ram.ranges" value="${memories.instruction.ram.ranges}"/>
        <property key="memories.programmemory" value="true"/>
        <property key="poweroptions.powerenable" value="false"/>
        <property key="programoptions.eraseb4program" value="true"/>
        <property key="programoptions.preservedataflash" value="false"/>
        <property key="programoptions.preservedataflash.ranges" value="${memories.dataflash.default}"/>
        <property key="programoptions.preserveeeprom" value="false"/>
        <property key="programoptions.preserveprogram.ranges" value=""/>
        <property key="programoptions.preserveprogramrange" value="false"/>
        <property key="programoptions.preserveuserid" value="false"/>
        <property key="programoptions.programuserotp" value="false"/>
        <property key="toolpack.updateoptions" value="toolpack.updateoptions.uselatestoolpack"/>
        <property key="toolpack.updateoptions.packversion" value="Press to select which tool pack to use"/>
        <property key="voltagevalue" value=""/>
"""

CONFIGURATIONS_XML = """<?xml version="1.0" encoding="UTF-8"?>
<configurationDescriptor version="65">
  <logicalFolder name="root" displayName="root" projectFiles="true">
    <logicalFolder name="HeaderFiles" displayName="Header Files" projectFiles="true">
{headers}    </logicalFolder>
    <logicalFolder name="ExternalFiles" displayName="Important Files" projectFiles="true">
      <itemPath>Makefile</itemPath>
      <itemPath>clb/button.v</itemPath>
      <itemPath>README.md</itemPath>
    </logicalFolder>
    <logicalFolder name="LinkerScript" displayName="Linker Files" projectFiles="true">
    </logicalFolder>
    <logicalFolder name="SourceFiles" displayName="Source Files" projectFiles="true">
{sources}    </logicalFolder>
  </logicalFolder>
  <projectmakefile>Makefile</projectmakefile>
  <confs>
    <conf name="default" type="2">
      <toolsSet>
        <developmentServer>localhost</developmentServer>
        <targetDevice>{device}</targetDevice>
        <targetHeader></targetHeader>
        <targetPluginBoard></targetPluginBoard>
        <platformTool>nEdbgTool</platformTool>
        <languageToolchain>XC8</languageToolchain>
        <languageToolchainVersion>{xc8}</languageToolchainVersion>
        <platform>3</platform>
      </toolsSet>
      <packs>
        <pack name="{pack}" vendor="Microchip" version="{pack_version}"/>
      </packs>
      <ScriptingSettings>
      </ScriptingSettings>
      <compileType>
        <linkerTool>
          <linkerLibItems>
          </linkerLibItems>
        </linkerTool>
        <archiverTool>
        </archiverTool>
        <loading>
          <useAlternateLoadableFile>false</useAlternateLoadableFile>
          <parseOnProdLoad>false</parseOnProdLoad>
          <alternateLoadableFile></alternateLoadableFile>
        </loading>
        <subordinates>
        </subordinates>
      </compileType>
      <makeCustomizationType>
        <makeCustomizationPreStepEnabled>true</makeCustomizationPreStepEnabled>
        <makeUseCleanTarget>false</makeUseCleanTarget>
        <makeCustomizationPreStep>{prestep}</makeCustomizationPreStep>
        <makeCustomizationPostStepEnabled>false</makeCustomizationPostStepEnabled>
        <makeCustomizationPostStep></makeCustomizationPostStep>
        <makeCustomizationPutChecksumInUserID>false</makeCustomizationPutChecksumInUserID>
        <makeCustomizationEnableLongLines>false</makeCustomizationEnableLongLines>
        <makeCustomizationNormalizeHexFile>false</makeCustomizationNormalizeHexFile>
      </makeCustomizationType>
      <HI-TECH-COMP>
        <property key="additional-warnings" value="true"/>
        <property key="asmlist" value="true"/>
        <property key="call-prologues" value="false"/>
        <property key="default-bitfield-type" value="true"/>
        <property key="default-char-type" value="true"/>
        <property key="define-macros" value=""/>
        <property key="disable-optimizations" value="true"/>
        <property key="extra-include-directories" value=""/>
        <property key="favor-optimization-for" value="-speed,+space"/>
        <property key="garbage-collect-data" value="true"/>
        <property key="garbage-collect-functions" value="true"/>
        <property key="identifier-length" value="255"/>
        <property key="local-generation" value="false"/>
        <property key="operation-mode" value="free"/>
        <property key="opt-xc8-compiler-strict_ansi" value="false"/>
        <property key="optimization-assembler" value="true"/>
        <property key="optimization-assembler-files" value="true"/>
        <property key="optimization-debug" value="false"/>
        <property key="optimization-invariant-enable" value="false"/>
        <property key="optimization-invariant-value" value="16"/>
        <property key="optimization-level" value="-O0"/>
        <property key="optimization-speed" value="false"/>
        <property key="optimization-stable-enable" value="false"/>
        <property key="preprocess-assembler" value="true"/>
        <property key="short-enums" value="true"/>
        <property key="tentative-definitions" value="-fno-common"/>
        <property key="undefine-macros" value=""/>
        <property key="use-cci" value="false"/>
        <property key="use-iar" value="false"/>
        <property key="verbose" value="false"/>
        <property key="warning-level" value="-3"/>
        <property key="what-to-do" value="ignore"/>
      </HI-TECH-COMP>
      <HI-TECH-LINK>
        <property key="additional-options-checksum" value=""/>
        <property key="additional-options-code-offset" value=""/>
        <property key="additional-options-command-line" value=""/>
        <property key="additional-options-errata" value=""/>
        <property key="additional-options-extend-address" value="false"/>
        <property key="additional-options-trace-type" value=""/>
        <property key="additional-options-use-response-files" value="false"/>
        <property key="backup-reset-condition-flags" value="false"/>
        <property key="calibrate-oscillator" value="false"/>
        <property key="calibrate-oscillator-value" value="0x3400"/>
        <property key="clear-bss" value="true"/>
        <property key="code-model-external" value="wordwrite"/>
        <property key="code-model-rom" value=""/>
        <property key="create-html-files" value="false"/>
        <property key="data-model-ram" value=""/>
        <property key="data-model-size-of-double" value="24"/>
        <property key="data-model-size-of-double-gcc" value="no-short-double"/>
        <property key="data-model-size-of-float" value="24"/>
        <property key="data-model-size-of-float-gcc" value="no-short-float"/>
        <property key="display-class-usage" value="false"/>
        <property key="display-hex-usage" value="false"/>
        <property key="display-overall-usage" value="true"/>
        <property key="display-psect-usage" value="false"/>
        <property key="extra-lib-directories" value=""/>
        <property key="fill-flash-options-addr" value=""/>
        <property key="fill-flash-options-const" value=""/>
        <property key="fill-flash-options-how" value="0"/>
        <property key="fill-flash-options-inc-const" value="1"/>
        <property key="fill-flash-options-increment" value=""/>
        <property key="fill-flash-options-seq" value=""/>
        <property key="fill-flash-options-what" value="0"/>
        <property key="format-hex-file-for-download" value="false"/>
        <property key="initialize-data" value="true"/>
        <property key="input-libraries" value="libm"/>
        <property key="keep-generated-startup.as" value="false"/>
        <property key="link-in-c-library" value="true"/>
        <property key="link-in-c-library-gcc" value=""/>
        <property key="link-in-peripheral-library" value="false"/>
        <property key="managed-stack" value="false"/>
        <property key="opt-xc8-linker-file" value="false"/>
        <property key="opt-xc8-linker-link_startup" value="false"/>
        <property key="opt-xc8-linker-serial" value=""/>
        <property key="program-the-device-with-default-config-words" value="false"/>
        <property key="remove-unused-sections" value="true"/>
      </HI-TECH-LINK>
      <Tool>
{tool}      </Tool>
      <XC8-CO>
        <property key="coverage-enable" value=""/>
        <property key="stack-guidance" value="false"/>
      </XC8-CO>
      <XC8-config-global>
        <property key="advanced-elf" value="true"/>
        <property key="constdata-progmem" value="false"/>
        <property key="gcc-opt-driver-new" value="true"/>
        <property key="gcc-opt-std" value="-std=c99"/>
        <property key="gcc-output-file-format" value="dwarf-3"/>
        <property key="mapped-progmem" value="false"/>
        <property key="omit-pack-options" value="false"/>
        <property key="omit-pack-options-new" value="1"/>
        <property key="output-file-format" value="-mcof,+elf"/>
        <property key="smart-io-format" value=""/>
        <property key="stack-size-high" value="auto"/>
        <property key="stack-size-low" value="auto"/>
        <property key="stack-size-main" value="auto"/>
        <property key="stack-type" value="compiled"/>
        <property key="user-pack-device-support" value=""/>
        <property key="wpo-lto" value="false"/>
      </XC8-config-global>
      <nEdbgTool>
{tool}      </nEdbgTool>
    </conf>
  </confs>
</configurationDescriptor>
"""

# ---------------------------------------------------------------------------------------------------------------------
# The projects

BOARDS = {
    'PIC18F56Q35': dict(kit='EV55P36A', pack='PIC18F-Q_DFP', pack_version='1.31.492', family='q35'),
    'PIC16F13145': dict(kit='EV06M52A', pack='PIC16F1xxxx_DFP', pack_version='1.29.444', family='pic16',
                        sw='RC3', sw_setup='    ANSELCbits.ANSELC3 = 0;\n    TRISCbits.TRISC3 = 1;\n    WPUCbits.WPUC3 = 1;',
                        pps_in='0x13', pps_out='0x24'),
    'PIC16F13276': dict(kit='EV18Z11A', pack='PIC16F1xxxx_DFP', pack_version='1.32.471', family='pic16',
                        sw='RE1', sw_setup='    ANSELEbits.ANSELE1 = 0;\n    TRISEbits.TRISE1 = 1;\n    WPUEbits.WPUE1 = 1;',
                        pps_in='0x21', pps_out='0x36'),
}

# (project name, device, autoload address or None)
PROJECTS = [
    ('pic18f56q35-button-autoload', 'PIC18F56Q35', 0xFB00),
    ('pic18f56q35-button-load', 'PIC18F56Q35', None),
    ('pic16f13276-button-autoload', 'PIC16F13276', 0x3F00),
    ('pic16f13276-button-load', 'PIC16F13276', None),
    ('pic16f13145-button-load', 'PIC16F13145', None),
]


def run(args):
    r = subprocess.run([sys.executable, '-m', 'openclb'] + args, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f'openclb {" ".join(args)} failed:\n{r.stdout}\n{r.stderr}')
    return r.stdout


def clear(proj):
    """Delete every file in an existing project folder (folders are kept: OneDrive's sync can hold a lock on a folder
    for a moment, which makes removing it fail; files are retried for the same reason)."""
    if not os.path.isdir(proj):
        return
    for d, _subs, files in os.walk(proj, topdown=False):
        for f in files:
            p = os.path.join(d, f)
            for attempt in range(20):
                try:
                    os.remove(p)
                    break
                except PermissionError:
                    if attempt == 19:
                        raise
                    time.sleep(0.25)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(text)


def make(name, device, autoload):
    b = BOARDS[device]
    q35 = b['family'] == 'q35'
    proj = os.path.join(HERE, name + '.X')
    # keep the project's creation UUID, so regenerating doesn't change project.xml for nothing
    old_uuid = None
    pxml = os.path.join(proj, 'nbproject', 'project.xml')
    if os.path.isfile(pxml):
        with open(pxml, encoding='utf-8') as fh:
            m = re.search(r'<creation-uuid>([^<]+)</creation-uuid>', fh.read())
        old_uuid = m.group(1) if m else None
    clear(proj)
    clb = os.path.join(proj, 'clb')
    write(os.path.join(clb, 'button.v'),
          V_Q35 if q35 else V_PIC16.format(board=f'{device} Curiosity Nano', sw=b['sw']))
    args = ['build', os.path.join(clb, 'button.v'), '-d', device, '-o', clb, '--symbol', 'clb_button', '--format', 'c']
    if autoload is not None:
        args += ['--autoload', hex(autoload)]
    build_log = run(args)
    sources, headers = ['main.c', 'clb/bitstream.c'], ['clb/clb_output_mappings.h']
    if autoload is None:
        run(['drivers', '-d', device, '-o', proj])
        drv = 'clb_loader' if q35 else 'clb16'
        sources.append(f'{drv}.c')
        headers.append(f'{drv}.h')
        include = f'#include "{drv}.h"                 // openclb drivers -d {device}\n'
    else:
        include = ''
    if autoload is not None:
        how = (f'Autoload: the chip loads the CLB by itself at reset, from 0x{autoload:X} (CLBSU = ON, CLBSA = '
               f'0x{autoload >> 8:02X}); the firmware never loads it.\n * The bitstream is placed there by '
               f'`openclb build --format c --autoload 0x{autoload:X}` (__at() in clb/bitstream.c).')
        cfg_clb = (f'#pragma config CLBSU = ON, CPUHALT = OFF, CLBSA = 0x{autoload >> 8:02X}  '
                   f'// load the CLB from 0x{autoload:X} at reset, then run\n'
                   '#if CLB_AUTOLOAD_ADDR != ' + f'0x{autoload:X}' + '\n'
                   '#error clb/bitstream.c was built for another --autoload address: update CLBSA above\n#endif\n')
    else:
        how = ('Explicit load: the firmware loads the bitstream (clb/bitstream.c, anywhere in flash) into the CLB with '
               'the NVM scanner.')
        cfg_clb = ('#pragma config CLBSU = OFF, CPUHALT = OFF  // no CLB configuration at start-up: main() loads it\n'
                   if device != 'PIC16F13145' else '')
    if device == 'PIC16F13276':
        cfg_extra = '#pragma config ICSPDIS = OFF          // never disable ICSP\n'
    else:
        cfg_extra = ''
    title = f'{name}: SW0 -> CLB -> LED0, ' + ('CLB configured by the chip at start-up' if autoload is not None
                                              else 'CLB loaded by the firmware')
    if q35:
        cfg_q =(f'#pragma config CPUHALT = OFF, CLBSU = {"ON" if autoload is not None else "OFF"}, '
                 f'CLBSA = 0x{(autoload >> 8) if autoload is not None else 0xFF:02X}'
                 f'  // {"load the CLB from 0x%X at reset, then run" % autoload if autoload is not None else "no CLB configuration at start-up: main() loads it"}\n')
        if autoload is not None:
            cfg_q += (f'#if CLB_AUTOLOAD_ADDR != 0x{autoload:X}\n'
                      '#error clb/bitstream.c was built for another --autoload address: update CLBSA above\n#endif\n')
        main = MAIN_Q35.format(title=title, how=how, include=include, cfg=CFG_Q35, cfg_clb=cfg_q,
                               body=BODY_Q35_AUTO if autoload is not None else BODY_Q35_LOAD)
    else:
        ppsdefs = (f'\n#define PPS_IN_SW0   {b["pps_in"]}           // CLBIN0PPS value for {b["sw"]}\n'
                   f'#define PPS_OUT_CLB0 {b["pps_out"]}           // RxyPPS value for CLBPPSOUT0 on the {device}\n')
        main = MAIN_PIC16.format(title=title, board=device, kit=b['kit'], sw=b['sw'], how=how, include=include,
                                 cfg=CFG_PIC16 + cfg_extra, cfg_clb=cfg_clb, ppsdefs=ppsdefs, sw_setup=b['sw_setup'],
                                 body=BODY_PIC16_AUTO if autoload is not None else BODY_PIC16_LOAD)
    write(os.path.join(proj, 'main.c'), main)
    write(os.path.join(proj, 'Makefile'), MAKEFILE)
    write(os.path.join(proj, 'nbproject', 'project.xml'), PROJECT_XML.format(name=name, uuid=old_uuid or uuid.uuid4()))
    # MPLAB X's pre-build step: the same build, run in the .X folder before every build (needs openclb on PATH).
    # --format c is given explicitly, so that an openclb older than 0.1.5 (default .S) still writes bitstream.c.
    prestep = 'openclb ' + ' '.join(args).replace(os.path.join(clb, 'button.v'), 'clb/button.v').replace(clb, 'clb')
    items = lambda xs: ''.join(f'      <itemPath>{x}</itemPath>\n' for x in xs)
    write(os.path.join(proj, 'nbproject', 'configurations.xml'), CONFIGURATIONS_XML.format(
        headers=items(headers), sources=items(sources), device=device, xc8=XC8_VERSION, pack=b['pack'],
        pack_version=b['pack_version'], tool=TOOL_PROPS, prestep=prestep))
    write(os.path.join(proj, 'README.md'), README.format(
        name=name, device=device, kit=b['kit'], sw='RA6' if q35 else b['sw'], how=how.replace('\n * ', ' '),
        prestep=prestep, files='\n'.join(f'- `{f}`' for f in sources + headers + ['clb/button.v'])))
    print(f'{name}.X: ' + build_log.strip().splitlines()[0])


README = """# {name}

Bare-metal MPLAB X project (no MCC) for the {device} Curiosity Nano ({kit}): SW0 ({sw}) -> CLB -> LED0 (RC2). The
LED is lit while the button is held; the CLB does the relaying (`clb/button.v`), and the CPU only sets it up.

{how}

Open the `.X` folder in MPLAB X (File > Open Project), then Build, Make and Program, or Debug. XC8 v4.00, the
{device} pack and the board's nEDBG debugger are selected in the project.

Files:
{files}

The bitstream is the C form (`clb/bitstream.c`), made with openclb. **The project's pre-build step rebuilds it before
every build**, so after editing `clb/button.v` just build again. The step runs, in this folder:

    {prestep}

This needs openclb on PATH: install it with the Windows installer (which adds it to PATH) and restart MPLAB X. To
build without openclb, untick *Execute this line before build* in Project Properties > Building; the committed
`clb/bitstream.c` is then used as it is.

Generated by `..\\make_projects.py`.
"""


def main():
    for name, device, autoload in PROJECTS:
        make(name, device, autoload)


if __name__ == '__main__':
    main()
