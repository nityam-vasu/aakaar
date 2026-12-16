#!/usr/bin/env bash
set -euo pipefail

if [ "$#" -lt 2 ]; then
  echo "Usage: $0 <input_icon.svg> <output_icon.icns>"
  exit 1
fi

INPUT_ICON="$1"
OUTPUT_ICNS="$2"

if [ ! -f "$INPUT_ICON" ]; then
  echo "Error: Input file '$INPUT_ICON' not found."
  exit 1
fi

ICONSET_DIR=Icon.iconset
mkdir -p $ICONSET_DIR

for s in 16 32 64 128 256; do
  rsvg-convert -w $s -h $s $INPUT_ICON -o $ICONSET_DIR/icon_${s}x${s}.png
  s=$(( $s * 2 ))
  rsvg-convert -w $s -h $s $INPUT_ICON -o $ICONSET_DIR/icon_${s}x${s}@2x.png
done

iconutil -c icns "$ICONSET_DIR" -o "$OUTPUT_ICNS"
