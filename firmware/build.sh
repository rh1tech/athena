#!/usr/bin/env bash
# build.sh — Athena's firmware for one board (frank-sdk's build.sh):
#   ./build.sh BOARD [release] [ru] [-clean]
#     BOARD    M2, Z0, NA (FRANK Next); default M2
#     release  the keyboard on the native USB port, the console on the UART
#              (M2, NA: the port is one or the other). Z0 needs none: its
#              console is on the native port, the keyboard on PIO-USB.
#     ru       the interface in Russian
# Output: build-<board>[-release][-ru]/<board>_athena.uf2 (board in lower case)
# FRANK_SDK may point at another frank-sdk checkout (default: ./frank-sdk).
# Copyright (c) 2026 Mikhail Matveev <xtreme@rh1.tech>
# https://github.com/rh1tech/athena
# SPDX-License-Identifier: GPL-3.0-or-later
set -euo pipefail
cd "$(dirname "$0")"
BOARD=M2; REL=0; RU=0; CLEAN=0; XOPTS=()
for a in "$@"; do
    case $a in
        release) REL=1 ;;
        ru) RU=1 ;;
        -clean) CLEAN=1 ;;
        -h|--help) sed -n 2,10p "$0"; exit 0 ;;
        -D*) XOPTS+=("$a") ;;   # a cmake option (-DATHENA_MHZ=252)
        *) BOARD=$(echo "$a" | tr a-z A-Z) ;;
    esac
done
B=build-$(echo "$BOARD" | tr A-Z a-z)
OPTS=()
if [ $REL = 1 ] && [ "$BOARD" != Z0 ]; then B=$B-release; OPTS+=(-DFRANK_CONSOLE=uart); fi
if [ $RU = 1 ]; then B=$B-ru; OPTS+=(-DATHENA_RU=ON); else OPTS+=(-DATHENA_RU=OFF); fi
[ $CLEAN = 1 ] && rm -rf "$B"
# The shell may export a stale PICO_SDK_PATH; use it only if it exists.
[ -d "${PICO_SDK_PATH:-}" ] || PICO_SDK_PATH="$HOME/pico/pico-sdk"
cmake -S . -B "$B" -G Ninja -DCMAKE_BUILD_TYPE=Release -DFRANK_BOARD="$BOARD" -DPICO_SDK_PATH="$PICO_SDK_PATH" \
    "${OPTS[@]}" ${XOPTS[@]+"${XOPTS[@]}"} ${FRANK_SDK:+-DFRANK_SDK=$FRANK_SDK} > "$B.cmake.log" 2>&1 || { tail -20 "$B.cmake.log"; exit 1; }
if ! cmake --build "$B" > "$B.build.log" 2>&1; then
    grep -E "error|FAILED" "$B.build.log" | head -20
    echo "build failed: $B.build.log" >&2; exit 1
fi
grep -E "warning:" "$B.build.log" | grep -v "pico-sdk/\|frank-sdk/" || true
arm-none-eabi-size "$B"/*_athena.elf | tail -1 | awk -v d="$B" '{printf "%s: text %d  data %d  bss %d\n", d, $1, $2, $3}'
ls -1 "$B"/*.uf2
