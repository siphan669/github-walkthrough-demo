---
name: recipe-voiceover-script
description: Writes an accurate recipe and a 150-165 word, text-to-speech-friendly voiceover script for a ~60 second cooking reel, and outputs it as the scene-by-scene spec.json that the reel-video-render skill renders. Use when turning a dish name or food photo into a recipe narration, cooking-instruction script or reel spec.
---

# Recipe voiceover script → spec.json

## 1. Build the recipe first (accuracy matters more than hype)
- Write a real, tested-style recipe for the dish in the photo: 4–9 key ingredients with **US measurements**, 3–5 steps,
  correct temperatures (°F) and times, and the servings count.
- Match the photo. If the picture shows rice, a garnish, a skillet or a crust, the recipe includes it.
- Keep the full written recipe for `post.md` (the facebook-reel-post-pack skill). The voiceover covers the essentials only.
- Food safety: give safe internal temperatures where relevant (chicken 165°F, pork 145°F, ground beef 160°F).

## 2. Timing budget (Kokoro speaks about 2.7 words per second at speed 1.05)

| Scene | Type | Seconds | Words | Content |
|-------|------|---------|-------|---------|
| 1 | `hook` | 3–5 | 12–20 | Hook line from viral-food-hooks |
| 2 | `ingredients` | 8–12 | 25–35 | Ingredients with amounts, said naturally |
| 3–6 | `step` ×3–5 | 6–10 each | 18–28 each | One action per step, with time/heat cues |
| 7 | `tip` (optional) | 4–6 | 12–16 | One pro tip, the payoff of the open loop |
| 8 | `reveal` | 4–6 | 10–16 | Sensory payoff + serving suggestion |
| 9 | `cta` | 3–5 | 10–15 | Save / follow (Facebook-safe) |
| | **Total** | **50–60** | **150–165** | |

The renderer measures the real audio. If the total is over 60 s it speeds the voice up (max 1.3×). If it is under 50 s it warns you.

## 3. Write for the ear (TTS-friendly rules)
- Use short sentences of 6–16 words. One idea per sentence. Use contractions ("it's", "you'll"). Address the viewer as "you".
- **Spell out numbers and units in `voice`:** "three hundred seventy-five degrees", "two tablespoons", "half a cup",
  "five minutes". Digits, fractions (1/2) and symbols (°F, &, %) can be misread.
  On-screen text (`title`, `items`) **should** use digits: "1/2 cup parmesan", "375°F".
- Avoid parentheses, slashes, emoji, ALL CAPS and abbreviations (tbsp, tsp, oz) in `voice`.
- Use commas for natural pauses and an exclamation mark for energy (at most 2 per video).
- Make the hook sentence complete and strong on its own. The first word should already be interesting.
- Use sensory verbs: sizzle, golden, crispy, silky, melty, juicy.
- Hard-to-pronounce dish names: write them phonetically in `voice` only (e.g. "pho" → "fuh", "gnocchi" → "nyoh-kee",
  "bruschetta" → "broo-sketta"), and keep the correct spelling in titles.

## 4. spec.json format
```json
{
  "dish": "Creamy Tuscan Chicken",
  "images": ["dish.jpg"],
  "handle": "@YourPageName",
  "voice": {"engine": "auto", "voice": "af_heart", "speed": 1.05},
  "sfx": true,
  "music": null,
  "scenes": [
    {"type": "hook", "title": "Better than Olive Garden?", "subtitle": "One pan. 20 minutes.", "focus": [0.5, 0.5],
     "voice": "This creamy Tuscan chicken tastes like a restaurant dinner, but it's one pan and twenty minutes."},
    {"type": "ingredients", "title": "You'll need", "items": ["2 chicken breasts", "4 cloves garlic", "..."],
     "voice": "Grab two chicken breasts, four cloves of garlic, ..."},
    {"type": "step", "title": "Season & sear", "voice": "...", "focus": [0.45, 0.55]},
    {"type": "tip", "title": "Don't skip this", "voice": "Pro tip: ..."},
    {"type": "reveal", "title": "Look at that sauce", "voice": "..."},
    {"type": "cta", "title": "Save this for dinner", "subtitle": "Follow for easy recipes", "voice": "..."}
  ]
}
```

Field rules:
- `title`: 2–5 words on screen (uppercased automatically). Use `\n` to force a clean line break. In `items`, prefer ½ ¼ ¾ over 1/2 ("1½ cups" reads better than "1 1/2"). `hook.subtitle` and `cta.subtitle` are optional.
- `items`: ≤ 10 entries (≤ 9 keeps one large column), each ≤ 26 characters, with digits/fractions. List them in the same order
  they are spoken. Each item pops in when its main word is spoken, so say every item in `voice`.
- `focus`: optional `[x, y]` in 0–1 of the hero photo to center Ken Burns moves on the best-looking part.
- `image`: optional integer index into `images` to force a specific photo for a scene.
- `voice.voice`: must be a US-English female voice (`af_heart` default; `af_bella`, `af_nicole`, `af_sarah`, `af_nova`… allowed).
- `voice.speed`: 0.95–1.15. Use 1.05 for an energetic but natural pace.
- `music`: optional path (relative to spec) to a royalty-free track you have rights to. The renderer ducks it under the voice.
  Otherwise leave it `null`; the user can add trending audio inside the Facebook app.

## 5. Self-check before rendering
- [ ] 150–165 words total in `voice` fields, and the hook is ≤ 20 words
- [ ] Every number and unit is spelled out in `voice`, digits are used in `items`/`title`
- [ ] Quantities, times and temperatures are correct and consistent between `items`, `voice` and post.md
- [ ] The CTA is Facebook-safe (no "comment/like/share/tag if…")
