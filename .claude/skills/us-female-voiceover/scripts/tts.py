#!/usr/bin/env python3
"""Free, local, open-source text-to-speech locked to US-English FEMALE voices.

Engines (both free, open source, hosted on GitHub / Hugging Face, no API key):
  * kokoro  - Kokoro-82M via kokoro-onnx (github.com/thewh1teagle/kokoro-onnx).
              Default voice: af_heart (American English, female). Best quality.
  * piper   - Piper (github.com/rhasspy/piper). Voice: en_US-lessac-high (US female).
              Fallback when Kokoro is unavailable.

Use as a module (make_reel.py does) or from the command line:
  python tts.py --text "Hello there" --out hello.wav
  python tts.py --file script.txt --out vo.wav --speed 1.08
  python tts.py --list
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

SR = 24000  # output sample rate for everything in the pipeline
CACHE = Path(os.environ.get("COOKING_REEL_CACHE", Path.home() / ".cache" / "cooking-reel"))

# Every Kokoro voice whose id starts with "af_" is American English + female.
KOKORO_US_FEMALE = [
    "af_heart", "af_bella", "af_nicole", "af_sarah", "af_nova", "af_jessica",
    "af_river", "af_sky", "af_alloy", "af_aoede", "af_kore",
]
DEFAULT_KOKORO_VOICE = "af_heart"
# Piper US-English female voices (downloaded by setup.sh).
PIPER_US_FEMALE = ["en_US-lessac-high", "en_US-hfc_female-medium", "en_US-amy-medium"]
DEFAULT_PIPER_VOICE = "en_US-lessac-high"

_kokoro = None


def kokoro_available() -> bool:
    try:
        import kokoro_onnx  # noqa: F401
    except ImportError:
        return False
    return (CACHE / "kokoro-v1.0.onnx").exists() and (CACHE / "voices-v1.0.bin").exists()


def piper_available(voice: str = DEFAULT_PIPER_VOICE) -> bool:
    import importlib.util
    if importlib.util.find_spec("piper") is None:
        return False
    return (CACHE / "piper" / f"{voice}.onnx").exists()


def _get_kokoro():
    global _kokoro
    if _kokoro is None:
        from kokoro_onnx import Kokoro
        _kokoro = Kokoro(str(CACHE / "kokoro-v1.0.onnx"), str(CACHE / "voices-v1.0.bin"))
    return _kokoro


def _resample(a: np.ndarray, sr_in: int, sr_out: int = SR) -> np.ndarray:
    if sr_in == sr_out:
        return a.astype(np.float32)
    n_out = int(round(len(a) * sr_out / sr_in))
    x_old = np.linspace(0.0, 1.0, num=len(a), endpoint=False)
    x_new = np.linspace(0.0, 1.0, num=n_out, endpoint=False)
    return np.interp(x_new, x_old, a).astype(np.float32)


def trim_silence(a: np.ndarray, thresh: float = 0.012, keep_ms: int = 35) -> np.ndarray:
    idx = np.where(np.abs(a) > thresh)[0]
    if len(idx) == 0:
        return a
    keep = int(SR * keep_ms / 1000)
    return a[max(0, idx[0] - keep): min(len(a), idx[-1] + keep)]


def resolve_engine(engine: str) -> str:
    if engine in ("kokoro", "piper"):
        return engine
    if kokoro_available():
        return "kokoro"
    if piper_available():
        return "piper"
    raise RuntimeError(
        "No TTS engine installed. Run: bash .claude/skills/cooking-reel/scripts/setup.sh"
    )


def synth(text: str, engine: str = "auto", voice: str | None = None, speed: float = 1.0) -> np.ndarray:
    """Return mono float32 audio at SR (24 kHz), leading/trailing silence trimmed."""
    engine = resolve_engine(engine)
    text = text.strip()
    if not text:
        return np.zeros(0, dtype=np.float32)
    if engine == "kokoro":
        voice = voice or DEFAULT_KOKORO_VOICE
        if voice not in KOKORO_US_FEMALE:
            raise ValueError(f"Voice {voice!r} is not a US-English female Kokoro voice. "
                             f"Choose one of {KOKORO_US_FEMALE}")
        samples, sr = _get_kokoro().create(text, voice=voice, speed=float(speed), lang="en-us")
        audio = _resample(np.asarray(samples, dtype=np.float32), sr)
    else:
        voice = voice if voice in PIPER_US_FEMALE else DEFAULT_PIPER_VOICE
        import soundfile as sf
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "p.wav"
            subprocess.run(
                [sys.executable, "-m", "piper", "-m", str(CACHE / "piper" / f"{voice}.onnx"),
                 "-f", str(out), "--length-scale", f"{1.0 / float(speed):.3f}"],
                input=text.encode(), check=True, capture_output=True,
            )
            data, sr = sf.read(str(out), dtype="float32")
        if data.ndim > 1:
            data = data.mean(axis=1)
        audio = _resample(data, sr)
    return trim_silence(audio)


def write_wav(path: str | Path, audio: np.ndarray) -> None:
    import soundfile as sf
    sf.write(str(path), audio, SR, subtype="PCM_16")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--text")
    ap.add_argument("--file")
    ap.add_argument("--out", default="voiceover.wav")
    ap.add_argument("--engine", default="auto", choices=["auto", "kokoro", "piper"])
    ap.add_argument("--voice", default=None)
    ap.add_argument("--speed", type=float, default=1.05)
    ap.add_argument("--list", action="store_true", help="list allowed US female voices")
    args = ap.parse_args()
    if args.list:
        print("kokoro (US female):", ", ".join(KOKORO_US_FEMALE), f"[default {DEFAULT_KOKORO_VOICE}]",
              "available" if kokoro_available() else "NOT INSTALLED")
        print("piper  (US female):", ", ".join(PIPER_US_FEMALE), f"[default {DEFAULT_PIPER_VOICE}]",
              "available" if piper_available() else "NOT INSTALLED")
        return
    text = args.text if args.text else Path(args.file).read_text()
    audio = synth(text, args.engine, args.voice, args.speed)
    write_wav(args.out, audio)
    print(f"wrote {args.out}: {len(audio) / SR:.2f}s ({resolve_engine(args.engine)})")


if __name__ == "__main__":
    main()
