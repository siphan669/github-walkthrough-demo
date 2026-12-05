---
name: reel-video-render
description: Free local video generator that renders a 1080x1920 9:16 Facebook Reel from food photo(s) plus a scene spec.json - Ken Burns motion, hook title, ingredient checklist, step badges, word-by-word highlighted captions, progress bar, transitions, sound effects, voiceover mix and an SRT file - using Pillow + ffmpeg. Use to render, re-render, preview or debug the cooking reel video.
---

# Reel video renderer (Pillow + ffmpeg, free)

```bash
# quick QA: cover + contact sheet + timeline, no encode (~15 s)
python3 .claude/skills/reel-video-render/scripts/make_reel.py reels/<slug>/spec.json --stills-only
# full render (~1-2 min on CPU)
python3 .claude/skills/reel-video-render/scripts/make_reel.py reels/<slug>/spec.json [--out file.mp4] [--fps 30] [--max-seconds 60]
```
Spec format: see the `recipe-voiceover-script` skill. Paths in the spec are relative to the spec file.

## What it produces
| File | Purpose |
|------|---------|
| `<slug>.mp4` | 1080×1920, 30 fps, H.264 High (CRF 20), AAC 192k 48 kHz, −14 LUFS, `+faststart`. Meets Facebook Reels specs |
| `<slug>.srt` | Sentence-level captions. Upload to Facebook as the caption file (en_US) |
| `<slug>_cover.jpg` | Frame 0 (hook title over hero shot). Use as the Reel cover |
| `<slug>_contact.jpg` | One still per scene, for visual QA with the Read tool |
| `<slug>_timeline.json` | Scene start/duration, total seconds |

## Scene types and visuals
| `type` | Visual |
|--------|--------|
| `hook` | Punch-in zoom + micro-shake on the hero photo, yellow title box + white subtitle box. Fully visible on frame 0 for the cover/autoplay |
| `ingredients` | Blurred photo backdrop, dark card, items pop in (with a soft pop sound) the moment each is spoken |
| `step` | Ken Burns move (cycles push-in / pull-out / pan), orange `STEP n OF N` badge + title |
| `tip` | Like `step` with a green `PRO TIP` badge |
| `reveal` | Slow pull-back on the hero shot with a big outlined title |
| `cta` | Blurred backdrop, framed hero card gently bobbing, title + subtitle (no captions) |

Every scene: word-by-word highlighted captions (yellow active word, inside the Reels safe zone around y≈1250),
a top progress bar, an optional `@handle`, a white flash + whoosh transition, and the voiceover.

## Facebook Reels safe zones (built in)
Key text sits between y≈250 and y≈1350 of 1920 and at least 60 px from the sides.
Facebook's UI (page name, caption, buttons) covers the bottom ~25 % and the right edge.

## AI video clips (real motion instead of the still photo)
Any scene can play generated or filmed clips instead of Ken Burns on a photo:
```json
{"type": "step", "title": "Cream it", "videos": ["clips/04-cream.mp4"], "voice": "..."}
```
- `videos`: 1–2 clips per scene, in order. The scene's time is split evenly between them, and each clip is time-stretched
  to its share (frames blended when slowed). Clips are cover-cropped to 9:16 and their own audio is dropped.
- `video_trim`: optional seconds to skip at the start of each clip.
- `ingredients` blurs the footage behind the card. `cta` plays the footage full-bleed (no photo card).
- When every scene has `videos`, `images` is optional.
- See the cooking-reel skill, step 3b, for generating the clips with MiniMax H3.

## Customizing
- Fonts: drop a bold display TTF at `.claude/assets/fonts/display.ttf` (e.g. Montserrat ExtraBold or Anton from Google Fonts).
  Otherwise Inter Black or DejaVu Sans Bold is used.
- Colors: `ACCENT`, `YELLOW` at the top of `make_reel.py`. Caption position: `CAPTION_Y`. Title position: `TITLE_Y`.
- Extra photos: `"images": ["dish.jpg", "prep.jpg", "pan.jpg"]`. Index 0 is the hero (used for hook/reveal/cta),
  and the others rotate through steps. Optional free AI images: `scripts/gen_images.py` (Pollinations, no key; skip if offline).
- Music: `"music": "track.mp3"` (royalty-free only), with `"music_volume": 0.12`. It is auto-ducked under the voice.
- `"sfx": false` disables the whoosh and pop sounds.

## Troubleshooting
- `No TTS engine installed`: run `bash .claude/skills/cooking-reel/scripts/setup.sh`.
- Food cut off by the 9:16 crop: set `"focus": [x, y]` on the scene (0–1 coordinates of the photo).
- Ingredient text truncated with "…": shorten the item (≤ 26 characters) or use fewer items.
- Over 60 s warning: cut words from the steps. Under 50 s: add a detail, tip or serving suggestion.
