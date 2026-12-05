# github-walkthrough-demo
Demo repo created to walk through GitHub capabilities via Runable

## Cooking reel generator (Claude Code skills)

Give Claude a **dish name + photo** and it makes a ~60 s vertical Facebook Reel with a US-English female voiceover
that walks through the recipe. Everything is free and open source: Kokoro / Piper TTS, Pillow and ffmpeg.

| Skill | Role |
|-------|------|
| `cooking-reel` | End-to-end orchestrator (start here) |
| `viral-food-hooks` | Hook formulas, retention beats, Facebook-safe CTAs |
| `recipe-voiceover-script` | Recipe + 150–165 word TTS-friendly script → `spec.json` |
| `us-female-voiceover` | Kokoro `af_heart` (fallback Piper `en_US-lessac-high`) voice generation |
| `reel-video-render` | 1080×1920 renderer: Ken Burns, captions, badges, SFX, SRT, cover |
| `facebook-reel-post-pack` | Caption, full recipe, hashtags, posting checklist |

Setup once: `bash .claude/skills/cooking-reel/scripts/setup.sh`
