#!/bin/sh
# usage: tools/dasm.sh <lo> <hi> [outfile]   (hex GSP bit addresses of BGT.OUT (or $BGT_OUT) code; runs MAME headless)
HERE=$(cd "$(dirname "$0")/.." && pwd)
OUT=${3:-/dev/stdout}
BGT_OUT=${BGT_OUT:-$HERE/bgtool/BGT.OUT} BGT_DASM="$1,$2,/tmp/bgt_dasm.$$" timeout 90 ${MAME:-mame} ${BGT_GAME:-mk2} -rompath ${BGT_ROMS:-$HERE/roms} -debug -debugger none -video none -sound none -seconds_to_run 2 -skip_gameinfo -autoboot_script $HERE/mame/bgt.lua >/dev/null 2>&1
cat /tmp/bgt_dasm.$$ > "$OUT"; rm -f /tmp/bgt_dasm.$$
