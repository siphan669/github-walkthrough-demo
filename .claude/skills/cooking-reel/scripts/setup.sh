#!/usr/bin/env bash
# One-time setup for the free cooking-reel pipeline. Safe to re-run (skips what exists).
# Installs only free, open-source tools:
#   - ffmpeg (video encoding)            - Pillow + numpy (frame rendering)
#   - kokoro-onnx  (Kokoro-82M TTS, US female voice af_heart)  github.com/thewh1teagle/kokoro-onnx
#   - piper-tts    (Piper TTS, US female voice en_US-lessac-high) github.com/rhasspy/piper  [fallback]
set -euo pipefail

CACHE="${COOKING_REEL_CACHE:-$HOME/.cache/cooking-reel}"
mkdir -p "$CACHE/piper"

say() { printf '\033[1;32m[setup]\033[0m %s\n' "$*"; }

if ! command -v ffmpeg >/dev/null 2>&1; then
  say "installing ffmpeg"
  if command -v apt-get >/dev/null 2>&1; then (sudo -n true 2>/dev/null && sudo apt-get install -y ffmpeg) || apt-get install -y ffmpeg
  elif command -v brew >/dev/null 2>&1; then brew install ffmpeg
  else echo "Please install ffmpeg manually" >&2; exit 1; fi
fi

say "installing python packages"
python3 -m pip install -q --disable-pip-version-check numpy pillow soundfile kokoro-onnx piper-tts 2>&1 | grep -v -i "warning" || true

fetch() { # url dest  (skip if present, try mirrors in order)
  local dest="$1"; shift
  if [ -s "$dest" ]; then return 0; fi
  for url in "$@"; do
    say "downloading $(basename "$dest")"
    if curl -fsSL --retry 3 -o "$dest.part" "$url"; then mv "$dest.part" "$dest"; return 0; fi
  done
  rm -f "$dest.part"; echo "WARN: could not download $(basename "$dest")" >&2; return 1
}

# Kokoro model + voices (GitHub release, Hugging Face mirror as backup)
fetch "$CACHE/kokoro-v1.0.onnx" \
  https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx \
  https://huggingface.co/fastrtc/kokoro-onnx/resolve/main/kokoro-v1.0.onnx || true
fetch "$CACHE/voices-v1.0.bin" \
  https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin \
  https://huggingface.co/fastrtc/kokoro-onnx/resolve/main/voices-v1.0.bin || true

# Piper US female fallback voice
PV=https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/high/en_US-lessac-high
fetch "$CACHE/piper/en_US-lessac-high.onnx" "$PV.onnx" || true
fetch "$CACHE/piper/en_US-lessac-high.onnx.json" "$PV.onnx.json" || true

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
python3 "$HERE/../../us-female-voiceover/scripts/tts.py" --list
say "done. Models cached in $CACHE"
