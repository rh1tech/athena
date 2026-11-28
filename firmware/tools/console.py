#!/usr/bin/env python3
# Athena — the board's console from the Mac: frank-sdk's protocol, each
# command sent as "~C line~" and answered up to its "OK name" line.
#   tools/console.py cmd "stat" [SECS]       a command; prints until its OK line
#   tools/console.py ask "QUESTION" [SECS]   types it on the terminal, prints the answer
#   tools/console.py put LOCAL REMOTE        upload a file to the microSD (CRC-checked)
#   tools/console.py boot | reset            "~BOOT~" (BOOTSEL) / "~RST~"
# Port: $CONSOLE, else the first VID 0x2E8A device that is not a Debug Probe.
# Copyright (c) 2026 Mikhail Matveev <xtreme@rh1.tech>
# https://github.com/rh1tech/athena
# SPDX-License-Identifier: GPL-3.0-or-later
import os
import sys
import time
import zlib

import serial
import serial.tools.list_ports


def find_port(wait=30):
    for _ in range(wait * 2):
        if os.environ.get("CONSOLE"):
            return os.environ["CONSOLE"]
        for p in serial.tools.list_ports.comports():
            if p.vid == 0x2E8A and p.pid != 0x000C:
                return p.device
        time.sleep(0.5)
    sys.exit("no athena console found")


def open_port():
    return serial.Serial(find_port(), 115200, timeout=0.2, write_timeout=5)


def read_until(s, done, secs):
    buf, end = b"", time.time() + secs
    while time.time() < end:
        buf += s.read(4096)
        lines = buf.decode(errors="replace").splitlines()
        if any(done(l) for l in lines):
            return buf.decode(errors="replace")
    return buf.decode(errors="replace")


def send(s, line):
    s.write(b"~C " + line.encode() + b"~")


def cmd(line, secs=10):
    s = open_port()
    s.reset_input_buffer()
    send(s, line)
    name = line.split(" ", 1)[0]
    out = read_until(s, lambda l: l == "OK " + name, secs)
    print(out.replace("\r", ""), end="")


def ask(q, secs=120):
    s = open_port()
    s.reset_input_buffer()
    send(s, "type " + q)
    out = read_until(s, lambda l: l.startswith("[") and "tok/s" in l, secs)
    print(out.replace("\r", ""), end="")


def put(local, remote):
    data = open(local, "rb").read()
    s = open_port()
    s.reset_input_buffer()
    send(s, "put %s %d" % (remote, len(data)))
    out = read_until(s, lambda l: l == "READY" or l.startswith("ERR"), 10)
    if "READY" not in out:
        sys.exit("no READY: %r" % out)
    t0 = time.time()
    for i in range(0, len(data), 4096):
        s.write(data[i:i + 4096])
    s.flush()
    out = read_until(s, lambda l: l.startswith("CRC") or l.startswith("ERR"), 60)
    want = "CRC %08x" % zlib.crc32(data)
    ok = want in out
    print("%s -> %s: %d bytes in %.1f s, %s" % (local, remote, len(data), time.time() - t0,
                                                 "crc ok" if ok else "BAD: %r" % out[-200:]))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__ or "usage: console.py cmd|ask|put|boot|reset ...")
    if a[0] == "cmd":
        cmd(a[1], float(a[2]) if len(a) > 2 else 10)
    elif a[0] == "ask":
        ask(a[1], float(a[2]) if len(a) > 2 else 120)
    elif a[0] == "put":
        put(a[1], a[2])
    elif a[0] in ("boot", "reset"):
        s = open_port()
        s.write(b"~BOOT~" if a[0] == "boot" else b"~RST~")
        s.flush()
    else:
        sys.exit("unknown command " + a[0])
