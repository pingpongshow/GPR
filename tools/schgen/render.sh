#!/bin/bash
# render.sh <project_dir> <outdir> : export all sheets to PNG
K=/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli
mkdir -p "$2"
$K sch export svg -o "$2" "$1/GPR.kicad_sch" 2>&1 | grep -v Fontconfig | grep -v Plotted
for f in "$2"/*.svg; do rsvg-convert -b white -w 3300 "$f" -o "${f%.svg}.png"; done
ls "$2"
