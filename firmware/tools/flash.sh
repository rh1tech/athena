#!/bin/bash
# Athena — flash the firmware with picotool, with nobody at the board
# (frank-ecat's flash.sh): a running build with a USB console is sent
# "~BOOT~" and reboots into BOOTSEL; then the image is loaded, verified and
# started. A board already in BOOTSEL is flashed at once.
#
# Usage: tools/flash.sh [build dir | image.uf2]   (default build-m2)
# Environment: CONSOLE=/dev/cu.usbmodemXXXX (default: the board's CDC ports)
#
# Copyright (c) 2026 Mikhail Matveev <xtreme@rh1.tech>
# https://github.com/rh1tech/athena
# SPDX-License-Identifier: GPL-3.0-or-later

set -u
cd "$(dirname "$0")/.."
ARG=${1:-build-m2}
if [ -f "$ARG" ]; then UF2=$ARG; else UF2=$(ls "$ARG"/*_athena.uf2 2>/dev/null | head -1); fi
[ -f "$UF2" ] || { echo "no image in $ARG: run ./build.sh" >&2; exit 1; }

# "info" fails on a half-written image too, so the device answering is what counts
in_bootsel() { ! timeout 5 picotool info 2>&1 | grep -q "No accessible RP"; }

if ! in_bootsel; then
    ports=${CONSOLE:-$(python3 -c "import serial.tools.list_ports as l; print(' '.join(p.device for p in l.comports() if p.vid == 0x2E8A and p.pid != 0x000C))")}
    for port in $ports; do
        [ -e "$port" ] || continue
        timeout 3 python3 -c "import serial,time,sys; s=serial.Serial(sys.argv[1],115200,timeout=0.2); s.write(b'~BOOT~'); s.flush(); time.sleep(1.0)" "$port" 2>/dev/null
    done
    echo "waiting for BOOTSEL..."
    for _ in $(seq 1 30); do in_bootsel && break; sleep 2; done
fi
in_bootsel || { echo "the board is not in BOOTSEL" >&2; exit 1; }
timeout 240 picotool load -v -x "$UF2" 2>&1 | tr '\r' '\n' | grep -v "^Loading\|^Verifying\|^$" | tail -3
