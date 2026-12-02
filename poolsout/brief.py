"""Daily brief (Markdown) and dashboard (static HTML) generators.

Both are deterministic functions of the screened pools: same input, same
output. Every verdict shown cites the data behind it via the rule reasons.
When decision-log history is supplied, pools that were screened in an
earlier run carry a short "screened before" note (first seen / latest prior
verdict) in both outputs.
"""

from __future__ import annotations

import html
from datetime import datetime
from typing import Optional

from .config import Settings
from .history import PriorScreening, history_note
from .models import ScreenedPool
from .rules import fmt_usd

ATTRIBUTION = "Data by CoinGecko API"


def _age_str(screened: ScreenedPool, now: datetime) -> str:
    age = screened.pool.age_hours(now)
    return "n/a" if age is None else f"{age:.1f}h"


def _passes(screened: list[ScreenedPool]) -> list[ScreenedPool]:
    return sorted(
        (s for s in screened if s.verdict == "PASS"),
        key=lambda s: s.pool.reserve_in_usd or 0,
        reverse=True,
    )


def _flagged(screened: list[ScreenedPool]) -> list[ScreenedPool]:
    return sorted(
        (s for s in screened if s.verdict == "FLAG"),
        key=lambda s: (len(s.reasons), s.pool.reserve_in_usd or 0),
        reverse=True,
    )


def _seen_short(prior: PriorScreening) -> str:
    """Compact 'seen before' marker for table cells."""
    last = prior.last_seen.strftime("%Y-%m-%d %H:%M UTC")
    return f"↻ seen before (last verdict {prior.last_verdict}, {last})"


# ---------------------------------------------------------------------------
# Markdown brief
# ---------------------------------------------------------------------------

def render_brief(screened: list[ScreenedPool], generated_at: datetime,
                 settings: Optional[Settings] = None,
                 network: str = "solana",
                 history: Optional[dict[str, PriorScreening]] = None) -> str:
    settings = settings or Settings()
    history = history or {}
    passes, flagged = _passes(screened), _flagged(screened)
    date = generated_at.strftime("%Y-%m-%d")

    lines = [
        f"# PoolScout daily brief — {date}",
        "",
        f"Screened **{len(screened)}** new {network.capitalize()} pools: "
        f"**{len(passes)} passed**, **{len(flagged)} flagged**. {ATTRIBUTION}.",
        "",
        "## Passed screening",
        "",
    ]
    if passes:
        lines += [
            "| Pool | Liquidity | Age | 24h txns | 24h volume |",
            "|---|---|---|---|---|",
        ]
        for s in passes:
            p = s.pool
            name = p.name
            prior = history.get(p.address)
            if prior is not None:
                name = f"{name} ({_seen_short(prior)})"
            lines.append(
                f"| {name} | {fmt_usd(p.reserve_in_usd)} | {_age_str(s, generated_at)} "
                f"| {p.txns_h24_total} | {fmt_usd(p.volume_usd_h24)} |"
            )
    else:
        lines.append("_No pool passed every rule in this run._")
    lines += ["", "## Flagged", ""]
    if flagged:
        for s in flagged:
            p = s.pool
            reasons = " ".join(r.message for r in s.reasons)
            entry = (
                f"- **{p.name}** ({p.address}) — liquidity {fmt_usd(p.reserve_in_usd)}, "
                f"age {_age_str(s, generated_at)}: {reasons}"
            )
            prior = history.get(p.address)
            if prior is not None:
                entry += f" {history_note(prior)}"
            lines.append(entry)
    else:
        lines.append("_Nothing flagged in this run._")
    lines += [
        "",
        "---",
        f"Rules applied: liquidity ≥ {fmt_usd(settings.min_liquidity_usd)} · "
        f"pool age ≥ {settings.min_pool_age_hours:.0f}h · "
        f"top-10 holders ≤ {settings.max_top10_holder_pct:.0f}% · "
        f"24h txns ≥ {settings.min_txns_h24} · 24h buyers ≥ {settings.min_buyers_h24} · "
        "mint & freeze authority must be revoked · no honeypot flag.",
        f"{ATTRIBUTION}. Screening only — not financial advice. PoolScout never trades.",
        "",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# HTML dashboard
# ---------------------------------------------------------------------------

def render_dashboard(screened: list[ScreenedPool], generated_at: datetime,
                     network: str = "solana",
                     history: Optional[dict[str, PriorScreening]] = None) -> str:
    history = history or {}
    passes, flagged = _passes(screened), _flagged(screened)
    rows = []
    for s in passes + flagged:
        p = s.pool
        badge = ('<span class="badge pass">PASS</span>' if s.verdict == "PASS"
                 else '<span class="badge flag">FLAG</span>')
        reasons = ("<ul>" + "".join(f"<li>{html.escape(r.message)}</li>"
                                    for r in s.reasons) + "</ul>") if s.reasons else "—"
        prior = history.get(p.address)
        seen = (f'<br><span class="seen">{html.escape(_seen_short(prior))}</span>'
                if prior is not None else "")
        dex = f" · {html.escape(p.dex_id)}" if p.dex_id else ""
        rows.append(
            "<tr>"
            f"<td>{badge}</td>"
            f"<td><strong>{html.escape(p.name)}</strong>{dex}<br>"
            f"<small>{html.escape(p.address)}</small>{seen}</td>"
            f"<td class='num'>{fmt_usd(p.reserve_in_usd)}</td>"
            f"<td class='num'>{_age_str(s, generated_at)}</td>"
            f"<td class='num'>{p.txns_h24_total}</td>"
            f"<td class='num'>{fmt_usd(p.volume_usd_h24)}</td>"
            f"<td>{reasons}</td>"
            "</tr>"
        )
    stamp = generated_at.strftime("%Y-%m-%d %H:%M UTC")
    repeats = sum(1 for s in screened if s.pool.address in history)
    repeat_note = (f" · {repeats} pool{'s' if repeats != 1 else ''} screened before "
                   f"(see ↻ notes)") if repeats else ""
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>PoolScout — {network.capitalize()} new-pool screening</title>
<style>
  :root {{ color-scheme: light; }}
  * {{ box-sizing: border-box; }}
  body {{ font-family: system-ui, -apple-system, "Segoe UI", sans-serif;
          margin: 0; background: #f6f7f9; color: #1c2333; }}
  .wrap {{ margin: 0 auto; max-width: 1120px; padding: 1.5rem 1rem 2.5rem; }}
  header {{ display: flex; flex-wrap: wrap; align-items: baseline; gap: .5rem 1rem;
            border-bottom: 3px solid #1c2333; padding-bottom: .6rem; }}
  h1 {{ font-size: 1.45rem; margin: 0; }}
  .stamp {{ color: #5b6478; font-size: .9rem; }}
  .stats {{ display: flex; gap: .6rem; flex-wrap: wrap; margin: 1rem 0; }}
  .stat {{ background: #fff; border: 1px solid #dfe3ea; border-radius: .6rem;
           padding: .55rem .9rem; min-width: 8.5rem; }}
  .stat .n {{ font-size: 1.35rem; font-weight: 700; line-height: 1.1; }}
  .stat .l {{ color: #5b6478; font-size: .8rem; text-transform: uppercase;
              letter-spacing: .04em; }}
  .stat.pass .n {{ color: #1a7f37; }} .stat.flag .n {{ color: #b42318; }}
  table {{ border-collapse: collapse; width: 100%; background: #fff;
           border: 1px solid #dfe3ea; border-radius: .6rem; overflow: hidden; }}
  th {{ background: #eef1f6; text-align: left; font-size: .82rem;
        text-transform: uppercase; letter-spacing: .03em; color: #39415a; }}
  th, td {{ padding: .55rem .6rem; border-bottom: 1px solid #e6e9ef; vertical-align: top; }}
  tbody tr:nth-child(even) {{ background: #fafbfc; }}
  td.num {{ text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }}
  th.num {{ text-align: right; }}
  .badge {{ display: inline-block; padding: .18rem .55rem; border-radius: 999px;
            color: #fff; font-weight: 700; font-size: .8rem; letter-spacing: .02em; }}
  .badge.pass {{ background: #1a7f37; }} .badge.flag {{ background: #b42318; }}
  small {{ color: #5b6478; word-break: break-all; }}
  .seen {{ color: #7a4b00; font-size: .82rem; }}
  ul {{ margin: 0; padding-left: 1.05rem; }}
  li {{ margin: .12rem 0; }}
  footer {{ margin-top: 1.4rem; color: #5b6478; font-size: .88rem; }}
</style>
</head>
<body>
<div class="wrap">
<header>
  <h1>PoolScout — {network.capitalize()} new-pool screening</h1>
  <span class="stamp">Generated {stamp}</span>
</header>
<div class="stats">
  <div class="stat"><div class="n">{len(screened)}</div><div class="l">Pools screened</div></div>
  <div class="stat pass"><div class="n">{len(passes)}</div><div class="l">Passed</div></div>
  <div class="stat flag"><div class="n">{len(flagged)}</div><div class="l">Flagged</div></div>
</div>
<p>Every verdict cites the data behind it.{repeat_note}</p>
<table>
<thead><tr><th>Verdict</th><th>Pool</th><th class="num">Liquidity</th><th class="num">Age</th><th class="num">24h txns</th><th class="num">24h volume</th><th>Reasons</th></tr></thead>
<tbody>
{''.join(rows)}
</tbody>
</table>
<footer>{ATTRIBUTION}. Screening only — not financial advice. PoolScout never trades.</footer>
</div>
</body>
</html>
"""
