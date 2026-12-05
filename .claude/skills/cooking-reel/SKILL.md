---
name: cooking-reel
description: End-to-end maker of a ~1 minute vertical (9:16) Facebook Reel cooking video with a US-English female voiceover that gives the recipe and step-by-step cooking instructions. Use whenever the user gives a dish name and/or a picture of food and asks for a cooking video, reel, recipe video, or "make the video for <dish>". Orchestrates the viral-food-hooks, recipe-voiceover-script, us-female-voiceover, reel-video-render and facebook-reel-post-pack skills. Free and local only (Kokoro/Piper TTS + Pillow + ffmpeg).
---

# Cooking Reel: dish name + photo → 60-second Facebook Reel

The user gives you a **dish name** and a **picture** of the dish. You deliver:

1. `reels/<slug>/<slug>.mp4`: 1080×1920, 30 fps, H.264/AAC, 50–60 s, burned-in animated captions,
   US-English **female** voiceover (Kokoro `af_heart`, fallback Piper `en_US-lessac-high`)
2. `<slug>.srt`: caption file to upload to Facebook (improves reach for sound-off viewers)
3. `<slug>_cover.jpg`: cover/thumbnail (frame 0 with the hook title)
4. `post.md`: Facebook caption, full written recipe, hashtags, posting tips

Everything is free and open source. There are no paid APIs, keys or credits.

## Hard rules (every video)

- **Voice is always a US-English female voice.** Use Kokoro `af_heart` by default. Use only `af_*` Kokoro voices,
  or the Piper `en_US-lessac-high` fallback. Never use a male, British (`bf_*`) or other-language voice.
  `tts.py` enforces this.
- **Length 50–60 seconds.** The renderer speeds the voice up (max 1.3×) if the cut runs over 60 s. Aim for 150–165 spoken words.
- **The first 3 seconds carry a hook,** both as on-screen text and as the first spoken line (see `viral-food-hooks`).
- **The recipe must be real and cookable:** correct quantities, temperatures and times, in US units (cups, tbsp, °F).
- **No engagement bait** ("comment YES", "share if you…", "tag 3 friends"). Facebook demotes it.
  Use natural calls to action: save, follow, or "send this to the person who cooks with you".

## Workflow

### 0. One-time setup (skip if `python3 .claude/skills/us-female-voiceover/scripts/tts.py --list` shows "available")
```bash
bash .claude/skills/cooking-reel/scripts/setup.sh
```

### 1. Collect inputs
- Put the user's picture in `reels/<slug>/` (e.g. `reels/tuscan-chicken/dish.jpg`). `<slug>` = dish name, lowercase, hyphens.
- If the picture is a URL, download it there. If the user also sent extra photos (ingredients, steps), copy those too.
- **Look at the photo** (Read tool) and note: the hero element (where the most delicious part is, as x/y in 0..1),
  colors, garnish, serving vessel, and any visible ingredients. Use these details in the script so the voice matches the picture.
- If no dish name is given, identify the dish from the photo and state your assumption.

### 2. Write the recipe + script → `reels/<slug>/spec.json`
Follow **`recipe-voiceover-script`** (structure, word budget, TTS-friendly writing) and pick the hook with
**`viral-food-hooks`**. Start from `.claude/skills/cooking-reel/templates/reel_spec.example.json`.
Scene order: `hook → ingredients → step × 3–5 → tip (optional) → reveal → cta`.
Set `"focus": [x, y]` on hook/reveal/steps to keep the best part of the food in frame.
Set `"handle"` to the user's Facebook page name if known; otherwise remove it.

### 3. Optional extra visuals (free AI image generator)
If the user supplied only one photo, the renderer makes the video from it with different Ken Burns moves per scene.
For more variety you may try the free Pollinations generator (no key). If it fails, skip it:
```bash
python3 .claude/skills/reel-video-render/scripts/gen_images.py --out-dir reels/<slug> \
  --prompt "overhead flat lay of <ingredients> on a wooden board" --prompt "<key cooking action> in a pan, close-up"
```
Then add the files after the hero photo: `"images": ["dish.jpg", "step1.jpg", "step2.jpg"]` (index 0 = hero).

### 3b. Real-motion AI video clips (when the user wants video, not a still photo)
No free AI video model runs in this container (no GPU, and free online generators are blocked). The working route is the user's
connected **vidIQ** account with **MiniMax H3** (`vidiq_generate_video`, `model: minimax-h3`, `duration: 4`, `aspectRatio: 9:16`,
`voiceover: off_not_suited`). A 4-second 768p clip costs 20 credits, the cheapest per second (12 clips ≈ 48 s ≈ 240 credits).
1. Check `vidiq_balance` and quote with `vidiq_generation_models_list`. **Ask the user before spending credits.**
2. Plan 1 clip per scene (2 for long scenes like the hook, bake or frost scenes). Write a vivid prompt per clip that matches the
   dish photo exactly (colors, frosting, garnish, plate, table), with "Vertical food commercial … No text".
3. Start all clips in parallel. Poll with `vidiq_job_poll`, then download each `videoUrl` to `reels/<slug>/clips/NN-name.mp4`.
   The download host `videogen.vidiq.com` must be on the environment's allowed hosts.
4. Contact-sheet the clips (ffmpeg frames → Read). If a clip is off-topic, regenerate only that one (after asking).
5. Add `"videos": [...]` to each scene (see reel-video-render). Voiceover, captions and SFX stay free and local.

### 4. Fast QA pass (≈15 s)
```bash
python3 .claude/skills/reel-video-render/scripts/make_reel.py reels/<slug>/spec.json --stills-only
```
Read `<slug>_contact.jpg` and `<slug>_cover.jpg`. Check that text is not cut off, the food is in frame, there are no typos,
and ingredients are readable. Read `<slug>_timeline.json` to check that `total_seconds` is 50–60. If it is short, add a detail or tip;
if the renderer warned that it is long, cut words.

### 5. Render (≈1–2 min)
```bash
python3 .claude/skills/reel-video-render/scripts/make_reel.py reels/<slug>/spec.json
```

### 6. Post pack
Write `reels/<slug>/post.md` with **`facebook-reel-post-pack`**.

### 7. Deliver
Send the user the `.mp4`, cover and `post.md` (SendUserFile when available). Give the duration, the voice used and the hook used,
and offer 2 alternative hooks for A/B testing. Commit `spec.json` and `post.md`; MP4/JPG/SRT outputs are git-ignored.
