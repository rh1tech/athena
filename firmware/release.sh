#!/usr/bin/env bash
# release.sh [A.BB] — the release images into release/: for each board (M2,
# Z0) at 504 and 252 MHz the keyboard build with an English and with a
# Russian boot log (after
# loading, the interface follows the model's language), and the microSD
# packs: one per model, the files as they go on the card (/athena/...).
# Copyright (c) 2026 Mikhail Matveev <xtreme@rh1.tech>
# https://github.com/rh1tech/athena
# SPDX-License-Identifier: GPL-3.0-or-later
set -euo pipefail
cd "$(dirname "$0")"
if [ -n "${1:-}" ]; then
    MAJOR=${1%%.*}; MINOR=$((10#${1##*.}))
    echo "$MAJOR $MINOR" > version.txt
fi
read MAJOR MINOR < version.txt
V=${MAJOR}_$(printf %02d $MINOR)
rm -rf release && mkdir -p release
for mhz in 504 252; do
for B in M2 Z0; do
    b=$(echo $B | tr A-Z a-z)
    d=build-$b; [ $B = Z0 ] || d=$d-release      # Z0: the console and the keyboard have a port each
    ./build.sh $B release -clean -DATHENA_MHZ=$mhz
    cp $d/${b}_athena.uf2 release/${b}_athena_${mhz}_$V.uf2
    ./build.sh $B release ru -clean -DATHENA_MHZ=$mhz
    cp $d-ru/${b}_athena.uf2 release/${b}_athena-ru_${mhz}_$V.uf2
done
done
# the models: OUT=../out by default
OUT=${OUT:-../out}
pack() {   # pack NAME DENSE EXPERTS
    local t; t=$(mktemp -d)
    mkdir -p "$t/athena"
    cp "$OUT/$2" "$t/athena/ATHENA2.BIN"
    cp "$OUT/$3" "$t/athena/EXPERTS.BIN"
    (cd "$t" && zip -qr -X "$OLDPWD/release/$1_$V.zip" athena)
    rm -rf "$t"
}
pack athena-model-ru ATHENA2RU6.BIN EXPERTS_RU6.BIN
pack athena-model-en ATHENA2v5.BIN EXPERTS5.BIN
ls -la release
