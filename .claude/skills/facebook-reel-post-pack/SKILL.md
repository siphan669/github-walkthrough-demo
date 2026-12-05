---
name: facebook-reel-post-pack
description: Writes the Facebook Reel publishing pack for a cooking video - scroll-stopping caption, full written recipe, hashtags, cover/title text, SRT upload and best-practice posting checklist - saved as post.md next to the video. Use after rendering a cooking reel or when the user asks for a Facebook caption, description, hashtags or posting tips for a food video.
---

# Facebook Reel post pack → `reels/<slug>/post.md`

## Template
```markdown
# <Dish name>: Facebook Reel post

## Caption (paste into Facebook)
<Hook line: echo the video hook in different words, ≤ 125 characters so it shows before "See more">
<1–2 short lines: why they'll love it (time, cost, taste)>

🛒 INGREDIENTS (serves <n>)
• <qty unit ingredient>
• …

👩‍🍳 HOW TO MAKE IT
1. <step with time/temperature>
2. …

💡 TIP: <the pro tip>

Save this for later and follow <Page Name> for more easy recipes!

#<hashtags>

## Hashtags (3–8, already in the caption)
## Cover text: <2–5 words, same as hook title>
## Alt hooks for A/B testing
1. title: "…" | voice: "…"
2. title: "…" | voice: "…"
## Posting checklist
```

## Rules
- **Caption hook**: the first ~125 characters show before "See more". Front-load the benefit or the curiosity. Emoji are fine in the caption (not in the voiceover).
- **The full recipe goes in the caption.** Viewers save posts that contain the recipe, and saves are a strong ranking signal.
  Quantities and steps must match the video exactly.
- **Hashtags**: 3–8 relevant ones. Mix the dish (`#tuscanchicken`), the category (`#easydinner`, `#onepanmeal`) and broad
  (`#recipe`, `#cooking`, `#foodreels`). Avoid irrelevant trending tags.
- **No engagement bait** (comment/like/share/tag-to-win). It is demoted by Facebook. Questions that start a real conversation are OK:
  "What would you serve this with?"
- Write in US English with US measurements.

## Posting checklist (include in post.md)
- [ ] Upload `<slug>.mp4` as a **Reel** (not a regular video) from the Page
- [ ] Set the cover to `<slug>_cover.jpg` (or choose frame 0)
- [ ] Upload `<slug>.srt` under captions (English, US). Many viewers watch muted
- [ ] Add trending or royalty-free audio from Facebook's library at low volume if the video has no music (keep the voiceover dominant)
- [ ] Post when the audience is active (check Page Insights; typical food peaks: 11am–1pm and 5–8pm local, Tue–Thu and Sunday)
- [ ] Reply to early comments within the first hour
- [ ] Cross-post to Instagram Reels from Meta Business Suite
- [ ] After 48 h, compare 3-second views and average watch time. If the hook is weak, re-render with an alternate hook
