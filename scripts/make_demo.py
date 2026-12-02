"""Render the PoolScout demo video (<=3 min, no narration).

NightDesk-style: title/end cards, a dark terminal with typing + streamed
output, captioned stills, and one drawn detail card — all content comes
from REAL keyed-run artifacts (runs/brief-keyed-megafilter-*.md and its
JSON dump, the screenshots rendered from that run, and the recorded
fixtures/keyed PASS). Nothing is mocked up: the commands shown are the
commands that produced the files, and every number on screen is from a
recorded run.

Usage: python scripts/make_demo.py
Output: demo/poolsout-demo.mp4 (frames in demo/frames/, gitignored).
"""

from __future__ import annotations

import glob
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PIL import Image, ImageDraw, ImageFont

from poolsout.client import FixtureClient
from poolsout.rules import screen_pools

W, H = 1920, 1080
FPS = 10
BG = (13, 17, 23)
FG = (201, 209, 217)
DIM = (139, 148, 158)
GREEN = (63, 185, 80)
RED = (199, 55, 43)
WHITE = (240, 246, 252)
BAND = (22, 27, 34)
ACCENT = (88, 166, 255)
CARD = (246, 247, 249)
INK = (28, 35, 51)
MUTED = (91, 100, 120)

MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
MONO_B = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
SANS_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

f_term = ImageFont.truetype(MONO, 23)
f_term_b = ImageFont.truetype(MONO_B, 23)
f_cap = ImageFont.truetype(SANS, 27)
f_title = ImageFont.truetype(SANS_B, 92)
f_sub = ImageFont.truetype(SANS, 34)
f_small = ImageFont.truetype(SANS, 26)
f_head = ImageFont.truetype(MONO, 20)
f_card_t = ImageFont.truetype(SANS_B, 40)
f_card = ImageFont.truetype(SANS, 25)
f_card_b = ImageFont.truetype(SANS_B, 25)
f_card_s = ImageFont.truetype(MONO, 19)

LINE_H = 34
ROWS = 24
MARGIN_X = 48
TERM_TOP = 64
MAXCH = 118

# ---------------------------------------------------------------------------
# source data — the latest keyed megafilter run + recorded keyed fixtures
# ---------------------------------------------------------------------------
brief_path = sorted(glob.glob(str(ROOT / "runs" / "brief-keyed-megafilter-*.md")))[-1]
stem = Path(brief_path).name.replace("brief-", "").replace(".md", "")
brief_lines = [l.replace("**", "") for l in
               Path(brief_path).read_text(encoding="utf-8").splitlines() if l.strip()]
screened = json.loads(
    (ROOT / "runs" / f"screened-{stem}.json").read_text(encoding="utf-8"))

newpools_path = sorted(glob.glob(str(ROOT / "runs" / "brief-keyed-newpools-*.md")))[-1]
np_lines = [l.replace("**", "") for l in
            Path(newpools_path).read_text(encoding="utf-8").splitlines() if l.strip()]

keyed_dir = ROOT / "fixtures" / "keyed"
meta = json.loads((keyed_dir / "meta.json").read_text(encoding="utf-8"))
fetched_at = datetime.fromisoformat(meta["fetched_at"])
_fc = FixtureClient(keyed_dir)
_pools = _fc.get_new_pools("solana")
_infos = {p.base_token_address: _fc.get_token_info("solana", p.base_token_address)
          for p in _pools}
_replayed = screen_pools(_pools, _infos, now=fetched_at)
PASS_POOL = next(s for s in _replayed if s.verdict == "PASS")

CMD1 = "python -m poolsout.cli --live --vault --feed megafilter --min-reserve 10000"
CMD2 = "python -m poolsout.cli --live --vault --feed new_pools"

# terminal lines for scene 1: title, summary, passed table (10 lines)
term1 = brief_lines[:2] + brief_lines[2:12]
# scene 2 terminal: new-pool run summary + first flagged bullets
term2 = np_lines[:2] + [l for l in np_lines if l.startswith("- ")][:3]

# ---------------------------------------------------------------------------
# timeline
# ---------------------------------------------------------------------------
events = []  # (t, kind, data): card, img, passcard, cmd, line
cap_intervals = []  # (start, end, text) — containment-checked, never overlap
now = 0.0


def card(dur, title, sub, small):
    global now
    events.append((now, "card", (now + dur, title, sub, small)))
    now += dur


def caption(text):
    """Caption for the scene built since the last caption() call."""
    global _scene_start
    cap_intervals.append((_scene_start, now, text))
    _scene_start = now


def type_cmd(text, cps=26):
    global now
    events.append((now, "cmd", text))
    now += len(text) / cps + 0.35


def out(lines, per=0.30):
    global now
    for ln in lines:
        events.append((now, "line", ln))
        now += per


def hold(dur):
    global now
    now += dur


def still(dur, image_name, label):
    global now
    events.append((now, "img", (now + dur, image_name, label)))
    now += dur


def passcard(dur):
    global now
    events.append((now, "passcard", (now + dur,)))
    now += dur


card(4.5, "PoolScout", "A Solana new-pool screening agent",
     "Long Tail Hackathon · AI Agents track")
_scene_start = now

type_cmd(CMD1)
out(term1, 0.30)
hold(2.5)
caption("PoolScout scans Solana pools through CoinGecko's onchain API — then enriches every token.")

still(10.0, "02-flagged-pool-detail-keyed-megafilter-20261202-0420.png",
      "Flagged pool — verdict detail (real keyed run, 2026-12-02 04:20 UTC)")
caption("One flagged pool, with its reason — every verdict cites the data behind it.")

passcard(10.0)
caption("And a pool that passes every check — authorities revoked, holders dispersed, real liquidity.")

type_cmd(CMD2)
out(term2, 0.30)
hold(2.5)
caption("On the raw new-pool feed everything is minutes old — PoolScout flags it all, and says why.")

still(9.0, "03-run-overview-keyed-megafilter-20261202-0420.png",
      "Run overview — keyed megafilter run (8 pools: 6 passed, 2 flagged)")
caption("Every run lands in a brief, a dashboard, and a decision log — so verdicts can be re-checked later.")

card(6.5, "PoolScout", "github.com/lovelife7818-cyber/poolsout",
     "Transparent rules · Every verdict cites its data · Read-only — never trades · Data by CoinGecko API")

TOTAL = now
print(f"timeline: {TOTAL:.1f}s")
assert TOTAL <= 175, "demo must stay under 3 minutes"

# ---------------------------------------------------------------------------
# rendering
# ---------------------------------------------------------------------------
events.sort(key=lambda e: e[0])
cards = [(t, d) for (t, k, d) in events if k == "card"]
imgs = [(t, d) for (t, k, d) in events if k == "img"]
passcards = [(t, d) for (t, k, d) in events if k == "passcard"]
cmds = [(t, d) for (t, k, d) in events if k == "cmd"]
lines_ev = [(t, d) for (t, k, d) in events if k == "line"]

frames_dir = ROOT / "demo" / "frames"
frames_dir.mkdir(parents=True, exist_ok=True)
n_frames = int(TOTAL * FPS) + 1


def trunc(s):
    return s if len(s) <= MAXCH else s[: MAXCH - 1] + "…"


def caption_band(dr, t):
    cap_text = None
    for (start, end, text) in cap_intervals:
        if start <= t < end:
            cap_text = text
    if cap_text:
        dr.rectangle([(0, H - 108), (W, H)], fill=BAND)
        dr.line([(0, H - 108), (W, H - 108)], fill=ACCENT)
        cw = dr.textlength(cap_text, font=f_cap)
        dr.text(((W - cw) / 2, H - 72), cap_text, font=f_cap, fill=WHITE)


def draw_card(dr, title, sub, small):
    tw = dr.textlength(title, font=f_title)
    dr.text(((W - tw) / 2, 400), title, font=f_title, fill=WHITE)
    sw = dr.textlength(sub, font=f_sub)
    dr.text(((W - sw) / 2, 540), sub, font=f_sub, fill=FG)
    mw = dr.textlength(small, font=f_small)
    dr.text(((W - mw) / 2, 620), small, font=f_small, fill=DIM)


def draw_still(img, path, label):
    dr = ImageDraw.Draw(img)
    dr.text((MARGIN_X, 18), label, font=f_head, fill=DIM)
    dr.line([(0, 52), (W, 52)], fill=(33, 38, 45))
    shot = Image.open(path)
    max_w, max_h = W - 160, H - 240
    scale = min(max_w / shot.width, max_h / shot.height)
    shot = shot.resize((int(shot.width * scale), int(shot.height * scale)))
    x = (W - shot.width) // 2
    y = 70 + (max_h - shot.height) // 2
    img.paste(shot, (x, y))


def draw_passcard(img):
    dr = ImageDraw.Draw(img)
    dr.text((MARGIN_X, 18), "Passed pool — verified checks (recorded keyed fixture)",
            font=f_head, fill=DIM)
    dr.line([(0, 52), (W, 52)], fill=(33, 38, 45))
    s = PASS_POOL
    p, info = s.pool, s.token_info
    x0, y0, x1, y1 = 240, 150, W - 240, 880
    dr.rounded_rectangle([x0, y0, x1, y1], radius=18, fill=CARD)
    dr.rounded_rectangle([x0 + 36, y0 + 36, x0 + 196, y0 + 84], radius=24,
                         fill=(26, 127, 55))
    dr.text((x0 + 76, y0 + 47), "PASS", font=f_card_b, fill=(255, 255, 255))
    dr.text((x0 + 224, y0 + 34), p.name, font=f_card_t, fill=INK)
    dr.text((x0 + 224, y0 + 88), p.address, font=f_card_s, fill=MUTED)
    age = p.age_hours(fetched_at)
    rows = [
        ("Liquidity", f"${p.reserve_in_usd:,.0f}"),
        ("Pool age", f"{age:,.1f}h"),
        ("24h transactions", f"{p.txns_h24_total:,}"),
        ("24h unique buyers", f"{p.buyers_h24:,}"),
        ("Mint authority", "revoked (CoinGecko: “no”)"),
        ("Freeze authority", "revoked (CoinGecko: “no”)"),
        ("Top-10 holders", f"{info.top10_pct:.1f}% of supply (limit 50%)"),
        ("Holder count", f"{info.holder_count:,}"),
        ("Honeypot flag", "not flagged"),
    ]
    y = y0 + 160
    for label, value in rows:
        dr.text((x0 + 60, y), label, font=f_card, fill=MUTED)
        dr.text((x0 + 460, y), value, font=f_card_b, fill=INK)
        y += 52
    dr.text((x0 + 60, y1 - 64),
            "Data by CoinGecko API. Screening only — not financial advice.",
            font=f_card_s, fill=MUTED)


for fi in range(n_frames):
    t = fi / FPS
    img = Image.new("RGB", (W, H), BG)
    dr = ImageDraw.Draw(img)

    card_now = None
    for (ct, (cend, title, sub, small)) in cards:
        if ct <= t < cend:
            card_now = (title, sub, small)
    img_now = None
    for (ct, (cend, name, label)) in imgs:
        if ct <= t < cend:
            img_now = (name, label)
    pass_now = any(ct <= t < cend for (ct, (cend,)) in passcards)

    if card_now:
        draw_card(dr, *card_now)
    elif img_now:
        draw_still(img, ROOT / "screenshots" / img_now[0], img_now[1])
    elif pass_now:
        draw_passcard(img)
    else:
        dr.text((MARGIN_X, 18), "● ● ●   poolsout — live keyed run (CoinGecko Analyst key)",
                font=f_head, fill=DIM)
        dr.line([(0, 52), (W, 52)], fill=(33, 38, 45))
        merged = []
        for (ct, text) in cmds:
            if ct <= t:
                typed = int((t - ct) * 26)
                shown = text if typed >= len(text) else text[:typed] + "▌"
                merged.append((ct, "$ " + shown, "cmd"))
        for (lt, text) in lines_ev:
            if lt <= t:
                merged.append((lt, text, "out"))
        merged.sort(key=lambda x: x[0])
        y = TERM_TOP
        for (_, text, style) in merged[-ROWS:]:
            if style == "cmd":
                dr.text((MARGIN_X, y), "$", font=f_term_b, fill=GREEN)
                dr.text((MARGIN_X + 30, y), trunc(text[2:]), font=f_term, fill=WHITE)
            else:
                dr.text((MARGIN_X, y), trunc(text), font=f_term, fill=FG)
            y += LINE_H

    caption_band(dr, t)
    img.save(frames_dir / f"{fi:04d}.png")
    if fi % 200 == 0:
        print(f"frame {fi}/{n_frames}", flush=True)

out_mp4 = ROOT / "demo" / "poolsout-demo.mp4"
subprocess.run(
    ["ffmpeg", "-y", "-framerate", str(FPS), "-i", str(frames_dir / "%04d.png"),
     "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "30",
     "-movflags", "+faststart", str(out_mp4)],
    check=True, capture_output=True, text=True)
print("wrote", out_mp4, os.path.getsize(out_mp4), "bytes,", f"{TOTAL:.1f}s")
