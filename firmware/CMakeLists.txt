# Athena firmware — the Athena language model on an RP2350 board, chatting on a
# green-phosphor terminal (HDMI 640x480). Built on frank-sdk (the platform,
# HDMI, the microSD, the USB keyboard); the model's engine is ref/athena_core.c.
#
#   ./build.sh BOARD [release] [ru]      BOARD: M2, Z0, NA (FRANK Next)
#
# Copyright (c) 2026 Mikhail Matveev <xtreme@rh1.tech>
# https://github.com/rh1tech/athena
# SPDX-License-Identifier: GPL-3.0-or-later
cmake_minimum_required(VERSION 3.19)

set(FRANK_BOARD "M2" CACHE STRING "Board: M2, Z0, NA (FRANK Next)")
if(NOT FRANK_SDK)
    set(FRANK_SDK ${CMAKE_CURRENT_LIST_DIR}/frank-sdk)
endif()
include(${FRANK_SDK}/cmake/board.cmake)

# -DATHENA_MHZ=252|504 runs this clock instead of the board file's (the
# release images come at both): every source gets it, frank-sdk's included
set(ATHENA_MHZ "" CACHE STRING "clk_sys in MHz (252 or 504) instead of the board file's")
if(ATHENA_MHZ)
    if(ATHENA_MHZ GREATER_EQUAL 504)
        set(_vreg VREG_VOLTAGE_1_65)
    elseif(ATHENA_MHZ GREATER_EQUAL 378)
        set(_vreg VREG_VOLTAGE_1_50)
    else()
        set(_vreg VREG_VOLTAGE_1_10)
    endif()
    add_compile_definitions(FRANK_CPU_MHZ=${ATHENA_MHZ} FRANK_VREG=${_vreg})
endif()
include(${FRANK_SDK_DIR}/pico_sdk_import.cmake)

project(athena C CXX ASM)
set(CMAKE_C_STANDARD 11)
set(CMAKE_CXX_STANDARD 17)
pico_sdk_init()

add_subdirectory(${FRANK_SDK_DIR} frank-sdk)

file(READ ${CMAKE_CURRENT_LIST_DIR}/version.txt _ver)
string(STRIP "${_ver}" _ver)
string(REGEX REPLACE "[ \t]+" ";" _ver "${_ver}")
list(GET _ver 0 _major)
list(GET _ver 1 _minor)
if(_minor LESS 10)
    set(ATHENA_VERSION "${_major}.0${_minor}")
else()
    set(ATHENA_VERSION "${_major}.${_minor}")
endif()

# the board as the status bar shows it
set(_short_M2 "FRANK M2")
set(_short_Z0 "RP2350-PIZERO")
set(_short_NA "FRANK NEXT")
set(ATHENA_BOARD "${_short_${FRANK_BOARD}}")
if(NOT ATHENA_BOARD)
    set(ATHENA_BOARD "${FRANK_BOARD}")
endif()

option(ATHENA_RU "The interface in Russian (the boot log; after loading it follows the model)" OFF)

add_executable(athena
    src/main.c
    src/term.c
    src/video8.c
    src/model.c
    src/matvec.c
    src/engine.c
    src/font8x16.c
)
target_include_directories(athena PRIVATE src ${CMAKE_CURRENT_LIST_DIR}/../ref)
target_compile_definitions(athena PRIVATE
    ATHENA_VERSION="${ATHENA_VERSION}" ATHENA_BOARD_NAME="${ATHENA_BOARD}"
    $<$<BOOL:${ATHENA_RU}>:ATHENA_RU=1>
    FRANK_INPUT_NO_MOUSE=1)         # a keyboard only: no PS/2 mouse
# -ffp-contract=off: the engine's float order as on the Mac (ref/Makefile), so
# the board's logits match ref/athena bit for bit
target_compile_options(athena PRIVATE -O2 -Wall -Wno-unused-parameter -Wno-unused-function -ffp-contract=off)
target_link_libraries(athena frank_video frank_storage frank_input
    hardware_dma hardware_flash hardware_xip_cache pico_multicore)
frank_firmware(athena NAME athena)
message(STATUS "Athena ${ATHENA_VERSION} for ${ATHENA_BOARD}, console ${FRANK_CONSOLE}, USB host ${FRANK_USB_HOST}")
