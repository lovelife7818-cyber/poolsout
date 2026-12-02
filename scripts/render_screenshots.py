"""Render submission screenshots from real PoolScout run artifacts.

This VM has no HTML renderer (no chromium / wkhtmltoimage / weasyprint), so
the dashboard HTML cannot be screenshotted directly. These PNGs are PIL
renders of the actual run outputs — the live brief text, one flagged pool's
verdict detail, and a run-overview chart — drawn from the run's JSON dump.
They are generated graphics of real data, not mock-ups.

Usage:
  python scripts/render_screenshots.py \
      --brief runs/brief-2026-12-02.md \
      --screened runs/screened-2026-12-02.json \
      --out screenshots/
"""

from __future__ import annotations

import argparse
import json
import textwrap
from collections import Counter
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONT_DIR = Path("/usr/share/fonts/truetype/dejavu")
INK = (28, 35, 51)
MUTED = (91, 100, 120)
GREEN = (26, 127, 55)
RED = (180, 35, 24)
BG = (255, 255, 255)
PANEL = (246, 247, 249)
RULE = (200, 206, 216)


def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT_DIR / name), size)


F_TITLE = font("DejaVuSans-Bold.ttf", 30)
F_H2 = font("DejaVuSans-Bold.ttf", 21)
F_BODY = font("DejaVuSans.ttf", 16)
F_BODY_B = font("DejaVuSans-Bold.ttf", 16)
F_MONO = font("DejaVuSansMono.ttf", 13)
F_SMALL = font("DejaVuSans.ttf", 13)


def wrap(draw: ImageDraw.ImageDraw, text: str, fnt, max_width: int) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = f"{cur} {w}".strip()
        if draw.textlength(trial, font=fnt) <= max_width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def measure_brief(lines: list[str], width: int) -> int:
    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    total = 96  # top+bottom padding
    for raw in lines:
        line = raw.rstrip()
        if line.startswith("# "):
            total += 48
        elif line.startswith("## "):
            total += 40
        elif line.startswith("| "):
            total += 22
        elif line.startswith("- "):
            total += 24 * len(wrap(probe, line[2:].replace("**", ""), F_BODY, width - 130)) + 8
        elif line in ("", "---"):
            total += 16
        else:
            total += 24 * len(wrap(probe, line.replace("**", ""), F_BODY, width - 96)) + 4
    return total


def render_brief(md_text: str, out_path: Path) -> None:
    width = 1160
    lines = md_text.splitlines()
    height = measure_brief(lines, width)
    img = Image.new("RGB", (width, height), BG)
    d = ImageDraw.Draw(img)
    y = 44
    for raw in lines:
        line = raw.rstrip()
        if line.startswith("# "):
            d.text((48, y), line[2:], font=F_TITLE, fill=INK)
            y += 48
        elif line.startswith("## "):
            y += 8
            d.text((48, y), line[3:], font=F_H2, fill=INK)
            y += 32
        elif line.startswith("| "):
            d.text((48, y), line.replace("**", ""), font=F_MONO, fill=MUTED)
            y += 22
        elif line.startswith("- "):
            text = line[2:].replace("**", "")
            wrapped = wrap(d, text, F_BODY, width - 130)
            d.text((48, y), "•", font=F_BODY_B, fill=RED)
            for i, wl in enumerate(wrapped):
                d.text((72, y), wl, font=F_BODY, fill=INK)
                y += 24
            y += 8
        elif line == "---":
            d.line([(48, y + 4), (width - 48, y + 4)], fill=RULE, width=1)
            y += 16
        elif line == "":
            y += 10
        else:
            for wl in wrap(d, line.replace("**", ""), F_BODY, width - 96):
                d.text((48, y), wl, font=F_BODY, fill=INK)
                y += 24
            y += 4
    img.save(out_path)


def render_detail(screened: dict, out_path: Path) -> None:
    pools = screened["pools"]
    flagged = [p for p in pools if p["verdict"] == "FLAG"]
    top = sorted(flagged, key=lambda p: (len(p["reasons"]), p["liquidity_usd"] or 0),
                 reverse=True)[0]
    width = 1160
    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    wrapped = [wrap(probe, r["message"], F_BODY, width - 170) for r in top["reasons"]]
    content_bottom = 208 + sum(24 * len(w) + 30 for w in wrapped)
    height = content_bottom + 88
    img = Image.new("RGB", (width, height), BG)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([32, 32, width - 32, height - 32], radius=14, fill=PANEL,
                        outline=RULE, width=1)
    d.rounded_rectangle([56, 56, 176, 96], radius=20, fill=RED)
    d.text((84, 66), "FLAG", font=F_BODY_B, fill=(255, 255, 255))
    d.text((196, 58), top["name"], font=F_TITLE, fill=INK)
    d.text((196, 94), top["pool_address"], font=F_MONO, fill=MUTED)
    liq = top["liquidity_usd"]
    age = top["age_hours"]
    meta = (f"Liquidity: {'n/a' if liq is None else f'${liq:,.0f}'}   ·   "
            f"Age: {'n/a' if age is None else f'{age:.1f}h'}   ·   "
            f"24h txns: {top['txns_h24']}   ·   24h buyers: {top['buyers_h24']}   ·   "
            f"DEX: {top['dex_id'] or 'n/a'}")
    d.text((56, 122), meta, font=F_BODY, fill=INK)
    y = 168
    d.text((56, y), "Why it was flagged", font=F_H2, fill=INK)
    y += 40
    for r, wrapped_lines in zip(top["reasons"], wrapped):
        for i, wl in enumerate(wrapped_lines):
            if i == 0:
                d.text((56, y), "•", font=F_BODY_B, fill=RED)
            d.text((80, y), wl, font=F_BODY, fill=INK)
            y += 24
        d.text((80, y), f"rule: {r['rule_id']}", font=F_SMALL, fill=MUTED)
        y += 30
    d.text((56, height - 76),
           "Data by CoinGecko API. Screening only — not financial advice.",
           font=F_SMALL, fill=MUTED)
    img.save(out_path)


def render_overview(screened: dict, out_path: Path, note: str | None = None) -> None:
    pools = screened["pools"]
    counts = Counter(p["verdict"] for p in pools)
    reasons = Counter(r["rule_id"] for p in pools for r in p["reasons"])
    width, height = 1160, 430 + 44 * len(reasons)
    img = Image.new("RGB", (width, height), BG)
    d = ImageDraw.Draw(img)
    d.text((48, 40), "PoolScout — live run overview", font=F_TITLE, fill=INK)
    d.text((48, 84), f"Run at {screened['generated_at']} · network: {screened['network']}",
           font=F_BODY, fill=MUTED)
    y = 140
    for label, n, colour in (("Pools screened", len(pools), INK),
                             ("Passed", counts.get("PASS", 0), GREEN),
                             ("Flagged", counts.get("FLAG", 0), RED)):
        d.text((48, y), label, font=F_BODY, fill=MUTED)
        d.text((300, y - 6), str(n), font=F_TITLE, fill=colour)
        y += 52
    y += 12
    d.text((48, y), "Flag reasons (a pool can carry several)", font=F_H2, fill=INK)
    y += 44
    max_n = max(reasons.values()) if reasons else 1
    for rule_id, n in reasons.most_common():
        d.text((48, y), rule_id, font=F_MONO, fill=INK)
        bar_w = int(560 * n / max_n)
        d.rounded_rectangle([380, y + 2, 380 + bar_w, y + 20], radius=4, fill=RED)
        d.text((396 + bar_w, y), str(n), font=F_BODY_B, fill=INK)
        y += 44
    d.text((48, height - 52),
           note or ("Keyless run: token info is key-gated, so token_info_unavailable "
                    "fires for every pool. Data by CoinGecko API."),
           font=F_SMALL, fill=MUTED)
    img.save(out_path)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--brief", required=True)
    ap.add_argument("--screened", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--note", default=None,
                    help="footer note for the overview image (default: keyless-run note)")
    args = ap.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    date = Path(args.brief).stem.replace("brief-", "")
    screened = json.loads(Path(args.screened).read_text(encoding="utf-8"))

    p1 = out_dir / f"01-brief-{date}.png"
    p2 = out_dir / f"02-flagged-pool-detail-{date}.png"
    p3 = out_dir / f"03-run-overview-{date}.png"
    render_brief(Path(args.brief).read_text(encoding="utf-8"), p1)
    render_detail(screened, p2)
    render_overview(screened, p3, note=args.note)
    for p in (p1, p2, p3):
        print(p, p.stat().st_size, "bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
