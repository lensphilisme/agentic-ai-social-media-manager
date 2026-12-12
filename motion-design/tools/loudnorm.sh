#!/usr/bin/env bash
# Two-pass loudnorm to the studio master spec: -16 LUFS integrated, true peak <= -1.5 dBTP.
# Usage: loudnorm.sh IN OUT
# Pass 1 measures, pass 2 applies with the measured values (single-pass loudnorm is not accurate enough).
# NOTE: AAC encoding can add ~3 dB of true peak on top of the WAV master — always re-measure the FINAL muxed file.
set -euo pipefail
IN="${1:?usage: loudnorm.sh IN OUT}"
OUT="${2:?usage: loudnorm.sh IN OUT}"
TARGET_I=-16
TARGET_TP=-1.5
TARGET_LRA=11

MEAS=$(ffmpeg -hide_banner -i "$IN" -af "loudnorm=I=${TARGET_I}:TP=${TARGET_TP}:LRA=${TARGET_LRA}:print_format=json" -f null - 2>&1)

read -r M_I M_TP M_LRA M_THRESH M_OFFSET < <(python3 -c '
import json, re, sys
m = re.search(r"\{\s*\"input_i\".*?\}", sys.stdin.read(), re.S)
d = json.loads(m.group(0))
print(d["input_i"], d["input_tp"], d["input_lra"], d["input_thresh"], d["target_offset"])
' <<< "$MEAS")

ffmpeg -hide_banner -y -i "$IN" -af "loudnorm=I=${TARGET_I}:TP=${TARGET_TP}:LRA=${TARGET_LRA}:measured_I=${M_I}:measured_TP=${M_TP}:measured_LRA=${M_LRA}:measured_thresh=${M_THRESH}:offset=${M_OFFSET}:linear=true" -ar 48000 "$OUT"
echo "loudnorm done: $OUT (target ${TARGET_I} LUFS / ${TARGET_TP} dBTP)"
