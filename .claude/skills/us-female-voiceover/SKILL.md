---
name: us-female-voiceover
description: Generates natural US-English female voiceovers for free with local open-source TTS (Kokoro-82M voice af_heart, fallback Piper en_US-lessac-high), no API key. Use whenever a cooking reel or any video needs narration, or when the user asks to preview, change or regenerate the voice. Enforces American English female voices only.
---

# US-English female voiceover (free, local)

| Engine | Source (GitHub) | Voice | Quality | Notes |
|--------|-----------------|-------|---------|-------|
| **Kokoro-82M** (default) | `thewh1teagle/kokoro-onnx` (model `hexgrad/Kokoro-82M`, Apache-2.0) | `af_heart` | Very natural, warm | ~0.25 s CPU per second of audio |
| Piper (fallback) | `rhasspy/piper` (MIT) | `en_US-lessac-high` | Clear, slightly robotic | Used automatically if Kokoro is missing |

Install once: `bash .claude/skills/cooking-reel/scripts/setup.sh` (models are cached in `~/.cache/cooking-reel`).

## Allowed voices (American English, female only)
- Kokoro: `af_heart` (default: warm, friendly, best for food), `af_bella` (bright, energetic), `af_nicole` (soft, ASMR-like),
  `af_sarah`, `af_nova`, `af_jessica`, `af_river`, `af_sky`, `af_alloy`, `af_aoede`, `af_kore`
- Piper: `en_US-lessac-high`, `en_US-hfc_female-medium`, `en_US-amy-medium`

`tts.py` raises an error for any other voice. Never switch to `am_*` (male), `bf_*`/`bm_*` (British) or another language.
Keep the **same voice on every video** of a page for brand consistency, unless the user asks otherwise.

## Usage
The reel renderer calls it automatically, sentence by sentence, for word-level caption timing.
Standalone use (preview a voice or make a separate voiceover file):
```bash
python3 .claude/skills/us-female-voiceover/scripts/tts.py --list
python3 .claude/skills/us-female-voiceover/scripts/tts.py --text "Stop scrolling. This pasta takes fifteen minutes." --out preview.wav
python3 .claude/skills/us-female-voiceover/scripts/tts.py --file script.txt --voice af_bella --speed 1.08 --out vo.wav
```

## Delivery tips
- Use speed `1.0–1.1`. Above 1.15 sounds rushed. The renderer only goes higher (max 1.3) to fit 60 s.
- Kokoro reads plain prose best. Spell out numbers and units, avoid symbols, and use commas for pauses.
- If a word is mispronounced, rewrite it phonetically in the spec's `voice` text only ("gnocchi" → "nyoh-kee").
- Output is mono 24 kHz. The renderer loudness-normalizes the final mix to −14 LUFS (social-media standard).
