#!/usr/bin/env python3
"""Render a ~60 second 9:16 Facebook cooking reel from a JSON spec.

100% free + local: Kokoro/Piper TTS (US female voice) -> Pillow frame renderer -> ffmpeg (H.264/AAC).

  python make_reel.py reels/garlic-pasta/spec.json
  python make_reel.py spec.json --out out.mp4 --fps 30 --max-seconds 60

Outputs (next to --out): <name>.mp4, <name>.srt, <name>_cover.jpg, <name>_contact.jpg, <name>_timeline.json
See ../SKILL.md for the spec format.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "us-female-voiceover" / "scripts"))
import tts  # noqa: E402

W, H = 1080, 1920
SR = tts.SR
ACCENT = (255, 94, 58)      # warm tomato orange
YELLOW = (255, 214, 10)
WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
CAPTION_Y = 1250            # centre line of burned-in captions (inside Facebook Reels safe zone)
TITLE_Y = 270               # top of title blocks (below the Reels top UI)

# --------------------------------------------------------------------------- fonts
FONT_CANDIDATES = [
    str(HERE.parents[2] / "assets" / "fonts" / "display.ttf"),   # optional user-supplied font
    "/usr/share/fonts/opentype/inter/InterDisplay-Black.otf",
    "/usr/share/fonts/opentype/inter/Inter-Black.otf",
    "/usr/share/fonts/opentype/inter/InterDisplay-ExtraBold.otf",
    "/System/Library/Fonts/Supplemental/Arial Black.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
]


def _find_font() -> str:
    for p in FONT_CANDIDATES:
        if Path(p).exists():
            return p
    try:
        out = subprocess.run(["fc-match", "-f", "%{file}", "sans:bold"], capture_output=True, text=True)
        if out.stdout and Path(out.stdout).exists():
            return out.stdout
    except FileNotFoundError:
        pass
    raise RuntimeError("No bold font found; put a TTF at .claude/assets/fonts/display.ttf")


FONT_PATH = _find_font()


@lru_cache(maxsize=64)
def font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT_PATH, size)


def text_w(txt: str, f) -> int:
    b = f.getbbox(txt)
    return b[2] - b[0]


def wrap(txt: str, f, max_w: int) -> list[str]:
    """Word-wrap to max_w; an explicit newline in the text forces a line break."""
    if "\n" in txt:
        return [l for part in txt.split("\n") for l in wrap(part, f, max_w)]
    words, lines, cur = txt.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if text_w(t, f) <= max_w or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


# --------------------------------------------------------------------------- easing
def ease_out(x: float) -> float:
    x = min(max(x, 0.0), 1.0)
    return 1 - (1 - x) ** 3


def ease_in_out(x: float) -> float:
    x = min(max(x, 0.0), 1.0)
    return -(math.cos(math.pi * x) - 1) / 2


# --------------------------------------------------------------------------- images
class Photo:
    """A source photo prepared for fast Ken Burns crops plus a blurred backdrop."""
    K = 1.6  # internal oversampling so zooms up to ~1.6x stay sharp

    def __init__(self, path: Path):
        im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
        s = max(W / im.width, H / im.height) * self.K
        self.src = im.resize((max(1, round(im.width * s)), max(1, round(im.height * s))), Image.Resampling.LANCZOS)
        cov = ImageOps.fit(im, (W, H), Image.Resampling.LANCZOS)
        self.blur = ImageEnhance.Brightness(cov.filter(ImageFilter.GaussianBlur(38))).enhance(0.5)
        self.original = im

    def frame(self, zoom: float, fx: float, fy: float, dx: float = 0, dy: float = 0) -> Image.Image:
        zoom = max(zoom, 1.0)
        bw, bh = W * self.K / zoom, H * self.K / zoom
        sw, sh = self.src.size
        cx = min(max(fx * sw + dx, bw / 2), sw - bw / 2)
        cy = min(max(fy * sh + dy, bh / 2), sh - bh / 2)
        box = (cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2)
        return self.src.resize((W, H), Image.Resampling.BILINEAR, box=box)


def rounded_card(im: Image.Image, size: tuple[int, int], radius: int, border: int = 8) -> Image.Image:
    card = ImageOps.fit(im, size, Image.Resampling.LANCZOS).convert("RGBA")
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), radius, fill=255)
    out = Image.new("RGBA", (size[0] + 2 * border, size[1] + 2 * border), (0, 0, 0, 0))
    ImageDraw.Draw(out).rounded_rectangle((0, 0, out.width - 1, out.height - 1), radius + border, fill=WHITE + (255,))
    out.paste(card, (border, border), mask)
    return out


class VideoSegment:
    """One AI/stock video clip time-stretched to fill [start, start+dur) of a scene, read sequentially via ffmpeg.

    The clip is cover-cropped to 9:16, its native audio is dropped, and if it must be slowed down
    the missing frames are blended (ffmpeg framerate filter) for smooth slow motion.
    """

    def __init__(self, path: Path, start: float, dur: float, fps: int, trim: float = 0.0):
        self.path, self.start, self.dur, self.fps, self.trim = path, start, dur, fps, trim
        self.src_dur = max(0.1, probe_duration(path) - trim)
        self.factor = dur / self.src_dur
        self.proc = None
        self.idx = -1
        self.last: Image.Image | None = None

    def _vf(self) -> str:
        return (f"setpts=({self.factor:.5f})*(PTS-STARTPTS),framerate=fps={self.fps},"
                f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H},format=rgb24")

    def _read(self) -> Image.Image | None:
        raw = self.proc.stdout.read(W * H * 3)
        if len(raw) < W * H * 3:
            return None
        return Image.frombytes("RGB", (W, H), raw)

    def frame(self, lt: float) -> Image.Image:
        want = max(0, int((lt - self.start) * self.fps + 1e-6))
        if self.proc is None or want < self.idx:
            self.close()
            self.proc = subprocess.Popen(
                ["ffmpeg", "-v", "error", "-ss", f"{self.trim:.3f}", "-i", str(self.path), "-an", "-vf", self._vf(),
                 "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
            self.idx = -1
        while self.idx < want:
            im = self._read()
            if im is None:
                break
            self.last, self.idx = im, self.idx + 1
        if self.last is None:  # random access fallback
            self.last = still_from_video(self.path, self.trim + (lt - self.start) / self.factor)
        return self.last

    def close(self):
        if self.proc:
            self.proc.stdout.close()
            self.proc.kill()
            self.proc.wait()
            self.proc = None


def probe_duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True).stdout.strip()
    return float(out)


def still_from_video(path: Path, t: float) -> Image.Image:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0.0, t):.3f}", "-i", str(path), "-frames:v", "1",
                          "-vf", f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},format=rgb24",
                          "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    return Image.frombytes("RGB", (W, H), raw[: W * H * 3])


def blurred_backdrop(im: Image.Image) -> Image.Image:
    small = im.resize((W // 4, H // 4), Image.Resampling.BILINEAR).filter(ImageFilter.GaussianBlur(9))
    return ImageEnhance.Brightness(small.resize((W, H), Image.Resampling.BILINEAR)).enhance(0.5)


def gradient_overlay() -> Image.Image:
    a = np.zeros((H, 1), dtype=np.float32)
    y = np.arange(H, dtype=np.float32)[:, None]
    a += np.clip(1 - y / 620, 0, 1) * 150                       # top shade for titles
    a += np.clip((y - 950) / (H - 950), 0, 1) ** 1.2 * 170       # bottom shade for captions
    alpha = np.repeat(np.clip(a, 0, 255).astype(np.uint8), W, axis=1)
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ov.putalpha(Image.fromarray(alpha, "L"))
    return ov


# --------------------------------------------------------------------------- text blocks
def boxed_lines(lines: list[str], size: int, fg=BLACK, bg=WHITE, pad=(28, 14), radius=22) -> Image.Image:
    """Reels-style title: each line on its own rounded highlight box, centred."""
    f = font(size)
    asc, desc = f.getmetrics()
    lh = asc + desc
    widths = [text_w(l, f) for l in lines]
    bw = max(widths) + 2 * pad[0]
    gap = 6
    total_h = len(lines) * (lh + 2 * pad[1]) + (len(lines) - 1) * gap
    img = Image.new("RGBA", (bw + 8, total_h + 8), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    y = 4
    for l, w in zip(lines, widths):
        x0 = (img.width - (w + 2 * pad[0])) // 2
        d.rounded_rectangle((x0, y, x0 + w + 2 * pad[0], y + lh + 2 * pad[1]), radius, fill=bg + (255,))
        d.text((x0 + pad[0], y + pad[1]), l, font=f, fill=fg)
        y += lh + 2 * pad[1] + gap
    return img


def badge(text: str, size: int = 46, bg=ACCENT) -> Image.Image:
    return boxed_lines([text], size, fg=WHITE, bg=bg, pad=(30, 10), radius=40)


def outlined_lines(lines: list[str], size: int, fill=WHITE, stroke=10) -> Image.Image:
    f = font(size)
    asc, desc = f.getmetrics()
    lh = asc + desc
    bw = max(text_w(l, f) for l in lines) + 2 * stroke + 10
    img = Image.new("RGBA", (bw, len(lines) * lh + 2 * stroke), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for i, l in enumerate(lines):
        d.text(((bw - text_w(l, f)) // 2, stroke + i * lh), l, font=f, fill=fill,
               stroke_width=stroke, stroke_fill=BLACK)
    return img


@lru_cache(maxsize=2048)
def caption_img(words: tuple[str, ...], active: int) -> Image.Image:
    size = 86
    while True:
        f = font(size)
        space = text_w(" ", f) + 6
        widths = [text_w(w, f) for w in words]
        total = sum(widths) + space * (len(words) - 1)
        if total <= W - 140 or size <= 52:
            break
        size -= 4
    stroke = 10
    asc, desc = f.getmetrics()
    img = Image.new("RGBA", (total + 2 * stroke + 8, asc + desc + 2 * stroke), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    x = stroke + 4
    for i, (w, ww) in enumerate(zip(words, widths)):
        d.text((x, stroke), w, font=f, fill=YELLOW if i == active else WHITE, stroke_width=stroke, stroke_fill=BLACK)
        x += ww + space
    return img


def paste_center(base: Image.Image, im: Image.Image, cx: int, top: int, scale: float = 1.0, alpha: float = 1.0):
    if scale != 1.0:
        im = im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))), Image.Resampling.BILINEAR)
    if alpha < 1.0:
        im = im.copy()
        im.putalpha(im.getchannel("A").point(lambda a: int(a * alpha)))
    base.alpha_composite(im, (int(cx - im.width / 2), int(top)))


# --------------------------------------------------------------------------- timeline
@dataclass
class Word:
    text: str
    start: float
    end: float


@dataclass
class Chunk:
    words: list[Word]
    start: float
    end: float


@dataclass
class Scene:
    spec: dict
    index: int
    start: float = 0.0
    dur: float = 0.0
    audio: np.ndarray = field(default_factory=lambda: np.zeros(0, np.float32))
    words: list[Word] = field(default_factory=list)
    chunks: list[Chunk] = field(default_factory=list)
    item_times: list[float] = field(default_factory=list)

    @property
    def type(self) -> str:
        return self.spec.get("type", "step")


SENT_SPLIT = re.compile(r"(?<=[.!?])\s+")
GAP = 0.09


def clean_word(w: str) -> str:
    return re.sub(r"[^a-z0-9']", "", w.lower())


def build_scene_audio(sc: Scene, voice_cfg: dict, speed: float) -> None:
    text = sc.spec.get("voice", "").strip()
    sentences = [s for s in SENT_SPLIT.split(text) if s.strip()]
    parts, words, t = [], [], 0.0
    for s in sentences:
        a = tts.synth(s, voice_cfg.get("engine", "auto"), voice_cfg.get("voice"), speed)
        d = len(a) / SR
        toks = s.split()
        weights = [len(re.sub(r"\W", "", w)) + 2 + (3 if re.search(r"[,;:—-]$", w) else 0) for w in toks]
        tot = sum(weights) or 1
        speak = d * 0.96
        acc = 0.0
        for w, wt in zip(toks, weights):
            st = t + 0.03 + speak * acc / tot
            acc += wt
            words.append(Word(w, st, t + 0.03 + speak * acc / tot))
        parts += [a, np.zeros(int(GAP * SR), np.float32)]
        t += d + GAP
    tail = 0.12 if sc.type == "hook" else 0.28
    parts.append(np.zeros(int(tail * SR), np.float32))
    sc.audio = np.concatenate(parts) if parts else np.zeros(int(1.5 * SR), np.float32)
    sc.dur = max(len(sc.audio) / SR, float(sc.spec.get("min_seconds", 1.2)))
    sc.words = words
    # caption chunks: <=3 words / <=18 chars, break after punctuation
    chunks, cur = [], []
    for w in words:
        cur.append(w)
        joined = " ".join(x.text for x in cur)
        if len(cur) >= 3 or len(joined) >= 18 or re.search(r"[.,!?;:]$", w.text):
            chunks.append(cur)
            cur = []
    if cur:
        chunks.append(cur)
    sc.chunks = []
    for i, c in enumerate(chunks):
        end = chunks[i + 1][0].start if i + 1 < len(chunks) else c[-1].end + 0.25
        sc.chunks.append(Chunk(c, c[0].start, end))
    # ingredient items appear when first spoken (fallback: evenly spaced)
    items = sc.spec.get("items", [])
    sc.item_times = []
    spoken = [clean_word(w.text) for w in words]
    pos = 0
    for k, it in enumerate(items):
        key = [clean_word(x) for x in it.split() if clean_word(x) and not clean_word(x).isdigit()
               and clean_word(x) not in UNIT_WORDS]
        hit = None
        for j in range(pos, len(spoken)):
            if any(spoken[j] == kw or (len(kw) > 3 and spoken[j].startswith(kw[:-1])) for kw in key):
                hit = j
                break
        fallback = 0.4 + (sc.dur * 0.8) * k / max(1, len(items))
        if hit is not None:
            pos = hit + 1
            sc.item_times.append(max(0.15, words[hit].start - 0.15))
        else:
            sc.item_times.append(fallback)
    for k in range(1, len(sc.item_times)):  # keep monotonic
        sc.item_times[k] = max(sc.item_times[k], sc.item_times[k - 1] + 0.12)


UNIT_WORDS = {"cup", "cups", "tbsp", "tsp", "tablespoon", "tablespoons", "teaspoon", "teaspoons", "oz", "ounce",
              "ounces", "lb", "lbs", "pound", "pounds", "g", "grams", "ml", "large", "small", "medium", "of",
              "a", "an", "the", "and", "fresh", "pinch", "cloves", "clove", "half", "whole", "to", "taste",
              "chopped", "minced", "diced", "sliced", "1/2", "1/4", "3/4"}


def build_timeline(spec: dict, max_s: float, min_s: float) -> tuple[list[Scene], float]:
    voice_cfg = spec.get("voice", {}) or {}
    speed = float(voice_cfg.get("speed", 1.05))
    scenes = [Scene(s, i) for i, s in enumerate(spec["scenes"])]
    for attempt in range(4):
        for sc in scenes:
            build_scene_audio(sc, voice_cfg, speed)
        total = sum(s.dur for s in scenes)
        print(f"[timeline] speed {speed:.3f} -> {total:.1f}s")
        if total <= max_s or speed >= 1.3:
            break
        speed = min(1.3, speed * total / (max_s - 0.6))
    if total > max_s:
        print(f"WARNING: {total:.1f}s is over {max_s}s even at max speed - shorten the script.", file=sys.stderr)
    if total < min_s:
        print(f"WARNING: {total:.1f}s is under {min_s}s - add a tip or more detail to the script.", file=sys.stderr)
    t = 0.0
    for sc in scenes:
        sc.start = t
        t += sc.dur
    return scenes, t


# --------------------------------------------------------------------------- audio
def whoosh(dur=0.32) -> np.ndarray:
    n = int(dur * SR)
    rng = np.random.default_rng(7)
    noise = rng.standard_normal(n).astype(np.float32)
    k = 40
    noise = np.convolve(noise, np.ones(k) / k, mode="same")  # soft low-pass
    env = np.sin(np.linspace(0, math.pi, n)) ** 2
    return (noise * env * 0.9).astype(np.float32)


def pop(dur=0.07, f=1150) -> np.ndarray:
    t = np.arange(int(dur * SR)) / SR
    return (np.sin(2 * math.pi * f * t * (1 - t * 4)) * np.exp(-t * 55)).astype(np.float32)


def load_music(path: Path, n: int) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"],
                         capture_output=True, check=True).stdout
    m = np.frombuffer(raw, np.float32)
    if len(m) == 0:
        return np.zeros(n, np.float32)
    m = np.tile(m, n // len(m) + 1)[:n].copy()
    fade = int(1.5 * SR)
    m[-fade:] *= np.linspace(1, 0, fade)
    return m / (np.abs(m).max() + 1e-6)


def mix_audio(scenes: list[Scene], total: float, spec: dict, base_dir: Path) -> np.ndarray:
    n = int(math.ceil(total * SR)) + SR // 2
    voice = np.zeros(n, np.float32)
    fx = np.zeros(n, np.float32)
    sfx_on = spec.get("sfx", True)
    for sc in scenes:
        i = int(sc.start * SR)
        voice[i:i + len(sc.audio)] += sc.audio[: n - i]
        if sfx_on and sc.index > 0:
            w = whoosh()
            j = max(0, i - len(w) // 2)
            fx[j:j + len(w)] += w[: n - j] * 0.10
        if sfx_on and sc.type == "ingredients":
            for it in sc.item_times:
                p = pop()
                j = int((sc.start + it) * SR)
                fx[j:j + len(p)] += p[: n - j] * 0.07
    peak = np.abs(voice).max() + 1e-6
    voice = voice / peak * 0.9
    out = voice + fx
    if spec.get("music"):
        mp = (base_dir / spec["music"]).resolve()
        if mp.exists():
            m = load_music(mp, n)
            # duck music under the voice
            env = np.convolve(np.abs(voice), np.ones(SR // 10) / (SR // 10), mode="same")
            duck = np.clip(1 - env * 6, 0.35, 1.0)
            out += m * float(spec.get("music_volume", 0.12)) * duck
        else:
            print(f"WARNING: music file {mp} not found - skipping", file=sys.stderr)
    return np.clip(out, -1, 1)


# --------------------------------------------------------------------------- renderer
MOTIONS = [  # zoom0, zoom1, fx0, fy0, fx1, fy1
    (1.05, 1.22, 0.50, 0.50, 0.50, 0.50),
    (1.28, 1.08, 0.50, 0.46, 0.50, 0.54),
    (1.20, 1.20, 0.38, 0.50, 0.62, 0.50),
    (1.20, 1.20, 0.62, 0.50, 0.38, 0.50),
    (1.10, 1.32, 0.50, 0.58, 0.50, 0.42),
    (1.30, 1.12, 0.42, 0.42, 0.55, 0.55),
]


class Renderer:
    def __init__(self, spec: dict, scenes: list[Scene], total: float, photos: list[Photo],
                 base_dir: Path = Path("."), fps: int = 30):
        self.spec, self.scenes, self.total, self.photos = spec, scenes, total, photos
        self.segments: dict[int, list[VideoSegment]] = {}
        for sc in scenes:
            vids = sc.spec.get("videos") or ([sc.spec["video"]] if sc.spec.get("video") else [])
            if vids:
                share = sc.dur / len(vids)
                trim = float(sc.spec.get("video_trim", 0.0))
                self.segments[sc.index] = [VideoSegment((base_dir / v).resolve(), k * share, share, fps, trim)
                                           for k, v in enumerate(vids)]
        self.grad = gradient_overlay()
        self.handle = spec.get("handle", "")
        n_steps = sum(1 for s in scenes if s.type == "step")
        self.step_no, k = {}, 0
        for s in scenes:
            if s.type == "step":
                k += 1
                self.step_no[s.index] = (k, n_steps)
        self.cache: dict = {}

    def photo_for(self, sc: Scene) -> Photo:
        if "image" in sc.spec and isinstance(sc.spec["image"], int):
            return self.photos[sc.spec["image"] % len(self.photos)]
        if sc.type in ("hook", "reveal", "cta") or len(self.photos) == 1:
            return self.photos[0]
        return self.photos[1 + (sc.index % (len(self.photos) - 1))]

    def scene_at(self, t: float) -> Scene:
        for sc in self.scenes:
            if t < sc.start + sc.dur:
                return sc
        return self.scenes[-1]

    def _cached(self, key, fn):
        if key not in self.cache:
            self.cache[key] = fn()
        return self.cache[key]

    # backgrounds ---------------------------------------------------------
    def kenburns(self, sc: Scene, lt: float) -> Image.Image:
        ph = self.photo_for(sc)
        p = lt / max(sc.dur, 0.01)
        if sc.type == "hook":
            z = 1.32 - 0.24 * ease_out(lt / 0.35) + 0.10 * p  # punch-in then slow push
            sh = max(0.0, 1 - lt / 0.3)
            dx, dy = math.sin(lt * 90) * 14 * sh, math.cos(lt * 70) * 14 * sh
            fx, fy = sc.spec.get("focus", [0.5, 0.5])
            return ph.frame(z, fx, fy, dx, dy)
        if sc.type == "reveal":
            fx, fy = sc.spec.get("focus", [0.5, 0.5])
            return ph.frame(1.35 - 0.3 * ease_in_out(p), fx, fy)
        z0, z1, fx0, fy0, fx1, fy1 = MOTIONS[sc.index % len(MOTIONS)]
        if "focus" in sc.spec:
            fx, fy = sc.spec["focus"]
            fx0, fy0, fx1, fy1 = fx - (0.5 - fx0) * 0.5, fy - (0.5 - fy0) * 0.5, fx - (0.5 - fx1) * 0.5, fy - (0.5 - fy1) * 0.5
        e = ease_in_out(p)
        return ph.frame(z0 + (z1 - z0) * e, fx0 + (fx1 - fx0) * e, fy0 + (fy1 - fy0) * e)

    def video_frame(self, sc: Scene, lt: float) -> Image.Image | None:
        segs = self.segments.get(sc.index)
        if not segs:
            return None
        for seg in segs:
            if lt < seg.start + seg.dur or seg is segs[-1]:
                for other in segs:  # free finished readers
                    if other is not seg and other.proc and other.start < seg.start:
                        other.close()
                return seg.frame(lt)
        return None

    def close(self):
        for segs in self.segments.values():
            for seg in segs:
                seg.close()

    # frame ---------------------------------------------------------------
    def frame(self, t: float) -> Image.Image:
        sc = self.scene_at(t)
        lt = t - sc.start
        ty = sc.type
        vid = self.video_frame(sc, lt)
        if ty == "ingredients":
            base = (blurred_backdrop(vid) if vid is not None else self.photo_for(sc).blur).convert("RGBA")
        elif ty == "cta" and vid is None:
            base = self.photo_for(sc).blur.convert("RGBA")
        else:
            base = (vid if vid is not None else self.kenburns(sc, lt)).convert("RGBA")
            base.alpha_composite(self.grad)
        pop_in = 1.0 if (sc.index == 0) else 0.86 + 0.14 * ease_out(lt / 0.18)

        if ty == "hook":
            self.draw_hook(base, sc)
        elif ty == "ingredients":
            self.draw_ingredients(base, sc, lt, pop_in)
        elif ty in ("step", "tip"):
            self.draw_step(base, sc, pop_in)
        elif ty == "reveal":
            title = sc.spec.get("title", "")
            if title:
                img = self._cached(("rev", sc.index), lambda: outlined_lines(wrap(title.upper(), font(118), W - 160), 118))
                paste_center(base, img, W // 2, TITLE_Y + 20, pop_in)
        elif ty == "cta":
            self.draw_cta(base, sc, lt, pop_in)

        if ty != "cta":
            self.draw_caption(base, sc, lt)
        # progress bar + handle
        d = ImageDraw.Draw(base)
        d.rectangle((0, 0, int(W * t / self.total), 10), fill=ACCENT + (255,))
        if self.handle:
            hi = self._cached("handle", lambda: outlined_lines([self.handle], 34, stroke=4))
            paste_center(base, hi, 60 + hi.width // 2, 34, alpha=0.85)
        # flash transition
        if sc.index > 0 and lt < 0.14:
            a = int(110 * (1 - lt / 0.14))
            base.alpha_composite(Image.new("RGBA", (W, H), (255, 255, 255, a)))
        return base.convert("RGB")

    def draw_hook(self, base, sc):
        title = sc.spec.get("title", "").upper()
        sub = sc.spec.get("subtitle", "").upper()
        y = TITLE_Y
        if title:
            img = self._cached(("hook_t", sc.index), lambda: boxed_lines(wrap(title, font(96), W - 180), 96,
                                                                          fg=BLACK, bg=YELLOW))
            paste_center(base, img, W // 2, y)
            y += img.height + 14
        if sub:
            img = self._cached(("hook_s", sc.index), lambda: boxed_lines(wrap(sub, font(60), W - 200), 60))
            paste_center(base, img, W // 2, y)

    def draw_step(self, base, sc, pop_in):
        if sc.type == "tip":
            b = self._cached(("badge", sc.index), lambda: badge("PRO TIP", bg=(46, 160, 67)))
        else:
            n, tot = self.step_no[sc.index]
            b = self._cached(("badge", sc.index), lambda: badge(f"STEP {n} OF {tot}"))
        paste_center(base, b, W // 2, TITLE_Y, pop_in)
        title = sc.spec.get("title", "")
        if title:
            img = self._cached(("st", sc.index), lambda: boxed_lines(wrap(title.upper(), font(70), W - 200), 70))
            paste_center(base, img, W // 2, TITLE_Y + b.height + 14, pop_in)

    def draw_ingredients(self, base, sc, lt, pop_in):
        items = sc.spec.get("items", [])
        title = sc.spec.get("title", "YOU'LL NEED").upper()
        top, bottom = TITLE_Y, 1130
        tb = self._cached(("ing_t", sc.index), lambda: boxed_lines([title], 78, fg=BLACK, bg=YELLOW))
        paste_center(base, tb, W // 2, top, pop_in)
        y0 = top + tb.height + 30
        n = max(1, len(items))
        two_col = n > 9
        rows = math.ceil(n / 2) if two_col else n
        size = int(min(66, (bottom - y0 - 50) / (rows * 1.42)))
        if two_col:
            size = min(size, 50)
        f = font(size)
        lh = int(size * 1.42)
        card = (60, y0, W - 60, y0 + rows * lh + 50)
        d = ImageDraw.Draw(base)
        d.rounded_rectangle(card, 36, fill=(0, 0, 0, 175))
        col_w = (card[2] - card[0] - 60) // (2 if two_col else 1)
        for k, it in enumerate(items):
            at = sc.item_times[k] if k < len(sc.item_times) else 0
            if lt < at:
                continue
            e = ease_out((lt - at) / 0.18)
            col, row = (k // rows, k % rows) if two_col else (0, k)
            x = card[0] + 40 + col * col_w + int((1 - e) * 50)
            y = card[1] + 25 + row * lh
            r = size // 4
            cy = y + int(size * 0.62)
            d.ellipse((x, cy - r, x + 2 * r, cy + r), fill=ACCENT + (int(255 * e),))
            label = it
            while text_w(label, f) > col_w - 3 * r - 20 and len(label) > 4:
                label = label[:-2]
            if label != it:
                label = label.rstrip() + "…"
            d.text((x + 3 * r, y), label, font=f, fill=(255, 255, 255, int(255 * e)))

    def draw_cta(self, base, sc, lt, pop_in):
        title = sc.spec.get("title", "FOLLOW FOR MORE").upper()
        sub = sc.spec.get("subtitle", "")
        ti = self._cached(("cta_t", sc.index), lambda: boxed_lines(wrap(title, font(84), W - 180), 84, fg=BLACK, bg=YELLOW))
        paste_center(base, ti, W // 2, TITLE_Y - 20, pop_in)
        if sc.index in self.segments:  # full-bleed video: title on top, subtitle under it
            if sub:
                si = self._cached(("cta_s", sc.index), lambda: boxed_lines(wrap(sub.upper(), font(56), W - 200), 56))
                paste_center(base, si, W // 2, TITLE_Y - 20 + ti.height + 14, pop_in)
            return
        card = self._cached(("cta_card", sc.index), lambda: rounded_card(self.photos[0].original, (720, 720), 40))
        bob = math.sin(lt * 2.2) * 8
        paste_center(base, card, W // 2, TITLE_Y + ti.height + 20 + bob, 0.94 + 0.06 * pop_in)
        if sub:
            si = self._cached(("cta_s", sc.index), lambda: boxed_lines(wrap(sub.upper(), font(56), W - 200), 56))
            paste_center(base, si, W // 2, TITLE_Y + ti.height + 20 + card.height + 30, pop_in)

    def draw_caption(self, base, sc, lt):
        for c in sc.chunks:
            if c.start <= lt < c.end:
                active = 0
                for i, w in enumerate(c.words):
                    if lt >= w.start:
                        active = i
                words = tuple(re.sub(r"[.,;:]+$", "", w.text).upper() for w in c.words)
                img = caption_img(words, active)
                s = 0.82 + 0.18 * ease_out((lt - c.start) / 0.09)
                paste_center(base, img, W // 2, CAPTION_Y - img.height * s / 2, s)
                return


# --------------------------------------------------------------------------- outputs
def srt_time(t: float) -> str:
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def write_srt(scenes: list[Scene], path: Path) -> None:
    cues = []
    for sc in scenes:
        # sentence-level subtitles (max 9 words) read better in the Facebook CC track
        sent: list[Word] = []
        for w in sc.words + [None]:
            if w is not None:
                sent.append(w)
            if sent and (w is None or re.search(r"[.!?]$", w.text) or len(sent) >= 9):
                cues.append([sc.start + sent[0].start, sc.start + sent[-1].end + 0.1, " ".join(x.text for x in sent)])
                sent = []
    for a, b in zip(cues, cues[1:]):
        a[1] = min(a[1], b[0] - 0.01)
    path.write_text("\n".join(f"{i}\n{srt_time(s)} --> {srt_time(e)}\n{t}\n" for i, (s, e, t) in enumerate(cues, 1)))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec")
    ap.add_argument("--out", default=None, help="output mp4 (default: <spec dir>/<slug>.mp4)")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--max-seconds", type=float, default=60.0)
    ap.add_argument("--min-seconds", type=float, default=50.0)
    ap.add_argument("--stills-only", action="store_true", help="only write cover + contact sheet (fast QA)")
    args = ap.parse_args()

    spec_path = Path(args.spec).resolve()
    spec = json.loads(spec_path.read_text())
    base_dir = spec_path.parent
    slug = re.sub(r"[^a-z0-9]+", "-", spec.get("dish", "reel").lower()).strip("-") or "reel"
    out = Path(args.out).resolve() if args.out else base_dir / f"{slug}.mp4"
    out.parent.mkdir(parents=True, exist_ok=True)

    imgs = spec.get("images") or ([spec["image"]] if "image" in spec else [])
    has_video = all(s.get("videos") or s.get("video") for s in spec["scenes"])
    if not imgs and not has_video:
        sys.exit("spec needs 'images': [\"dish.jpg\", ...] (or 'videos' on every scene)")
    photos = [Photo((base_dir / p).resolve()) for p in imgs]

    print(f"[tts] engine={tts.resolve_engine(spec.get('voice', {}).get('engine', 'auto'))} "
          f"voice={spec.get('voice', {}).get('voice') or 'default US female'}")
    scenes, total = build_timeline(spec, args.max_seconds, args.min_seconds)
    r = Renderer(spec, scenes, total, photos, base_dir, args.fps)

    # cover (frame 0 = hook) + contact sheet of every scene midpoint
    r.frame(0.0).save(out.with_name(out.stem + "_cover.jpg"), quality=92)
    thumbs = [r.frame(sc.start + sc.dur * 0.6).resize((270, 480)) for sc in scenes]
    r.close()
    r = Renderer(spec, scenes, total, photos, base_dir, args.fps)  # fresh sequential video readers
    cols = min(6, len(thumbs))
    sheet = Image.new("RGB", (cols * 270, math.ceil(len(thumbs) / cols) * 480), (20, 20, 20))
    for i, th in enumerate(thumbs):
        sheet.paste(th, ((i % cols) * 270, (i // cols) * 480))
    sheet.save(out.with_name(out.stem + "_contact.jpg"), quality=85)
    write_srt(scenes, out.with_suffix(".srt"))
    out.with_name(out.stem + "_timeline.json").write_text(json.dumps(
        {"total_seconds": round(total, 2),
         "scenes": [{"type": s.type, "start": round(s.start, 2), "dur": round(s.dur, 2),
                     "title": s.spec.get("title", ""), "voice": s.spec.get("voice", "")} for s in scenes]},
        indent=2))
    if args.stills_only:
        print(f"[stills] {out.with_name(out.stem + '_contact.jpg')}")
        return

    audio = mix_audio(scenes, total, spec, base_dir)
    with tempfile.TemporaryDirectory() as td:
        wav = Path(td) / "mix.wav"
        tts.write_wav(wav, audio)
        cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
               "-r", str(args.fps), "-i", "-", "-i", str(wav),
               "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
               "-profile:v", "high", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
               "-movflags", "+faststart", "-shortest", str(out)]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        nframes = int(math.ceil(total * args.fps))
        for i in range(nframes):
            proc.stdin.write(r.frame(i / args.fps).tobytes())
            if i % (args.fps * 5) == 0:
                print(f"[render] {i / args.fps:5.1f}s / {total:.1f}s", flush=True)
        proc.stdin.close()
        r.close()
        if proc.wait() != 0:
            sys.exit("ffmpeg failed")
    print(f"[done] {out}  ({total:.1f}s, {W}x{H}@{args.fps}fps)")


if __name__ == "__main__":
    main()
