#!/usr/bin/env bash
# Rebuilds the motion-design toolchain with the EXACT versions the studio runs.
# Why a script and not a zipped venv: a Python venv has its own machine's paths
# wired into it (and ours is 6.4 GB) — it would not run anywhere else.
# This script recreates the same environment anywhere on Linux.
# Usage: bash setup.sh
set -euo pipefail
cd "$(dirname "$0")"

echo "== 1/5 ffmpeg (video/audio engine) =="
if command -v ffmpeg >/dev/null 2>&1; then
  ffmpeg -version | head -1
else
  sudo apt-get update && sudo apt-get install -y ffmpeg
fi

echo "== 2/5 python venv =="
python3 -m venv .venv-tools
# shellcheck disable=SC1091
. .venv-tools/bin/activate
pip install --upgrade pip

echo "== 3/5 python packages (pinned to the studio's versions) =="
pip install -r requirements.txt

echo "== 4/5 pre-download models (so the first real job is not a download) =="
python3 - <<'EOF'
from faster_whisper import WhisperModel
WhisperModel("small", device="cpu", compute_type="int8")
print("whisper 'small' model ready")
from rembg import new_session
new_session("u2net")
print("rembg u2net model ready")
EOF

echo "== 5/5 checks =="
python3 transcribe.py --help >/dev/null && echo "transcribe.py OK"
if command -v npx >/dev/null 2>&1; then
  echo "node/npx present — HyperFrames (the render engine, in the engine zip) runs via:"
  echo "  npx --yes hyperframes@0.8.217 render -f 30 --format mp4 -c index.html -o out.mp4"
else
  echo "WARNING: Node.js/npx not found — install Node to render with HyperFrames."
fi
echo "Done. Activate the tools venv with:  source .venv-tools/bin/activate"
