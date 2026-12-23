#!/usr/bin/env python3
"""Generate a Minecraft grass-block SVG from a GitHub contribution calendar."""

import json
import os
import sys
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from xml.sax.saxutils import escape

USERNAME = os.environ.get("GITHUB_USERNAME", "tejaskhare360-sketch")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
OUTPUT_PATH = Path(os.environ.get("OUTPUT_PATH", "output/contributions.svg"))

GRAPHQL_URL = "https://api.github.com/graphql"
QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            contributionCount
            contributionLevel
            date
            weekday
          }
        }
      }
    }
  }
}
"""

WIDTH = 960
HEIGHT = 246
CELL = 11
STEP = 14
GRID_X = 155
GRID_Y = 94
GRID_WEEKDAY_LABELS = {1: "M", 3: "W", 5: "F"}

# Zero activity is rendered as stone. Active levels use brighter grass and
# retain a small dirt edge so each square reads as a Minecraft block.
BLOCK_COLORS = {
    "NONE": {"body": "#3a454d", "top": "#68747a", "side": "#252d33"},
    "FIRST_QUARTILE": {"body": "#2c7a3f", "top": "#72bd4b", "side": "#1a4e31"},
    "SECOND_QUARTILE": {"body": "#3e9c45", "top": "#91d657", "side": "#226338"},
    "THIRD_QUARTILE": {"body": "#68bb45", "top": "#b5e65c", "side": "#347a39"},
    "FOURTH_QUARTILE": {"body": "#9bd94a", "top": "#d6f878", "side": "#4c963d"},
}


def api_get_calendar(start: date, end: date) -> dict:
    if not TOKEN:
        raise RuntimeError("GITHUB_TOKEN is required to query the contribution calendar")

    payload = {
        "query": QUERY,
        "variables": {
            "login": USERNAME,
            "from": f"{start.isoformat()}T00:00:00Z",
            "to": f"{end.isoformat()}T23:59:59Z",
        },
    }
    request = urllib.request.Request(
        GRAPHQL_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": "minecraft-contributions-svg",
        },
        method="POST",
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        result = json.loads(response.read().decode("utf-8"))

    if result.get("errors"):
        messages = "; ".join(error.get("message", "GraphQL request failed") for error in result["errors"])
        raise RuntimeError(messages)

    user = result.get("data", {}).get("user")
    if not user:
        raise RuntimeError(f"GitHub user not found: {USERNAME}")

    return user["contributionsCollection"]["contributionCalendar"]


def svg_text(x: int, y: int, value: str, *, size: int = 12, fill: str = "#d8e8d2", weight: int = 700, extra: str = "") -> str:
    return (
        f'<text x="{x}" y="{y}" fill="{fill}" font-family="monospace" '
        f'font-size="{size}" font-weight="{weight}" {extra}>{escape(value)}</text>'
    )


def block_svg(x: int, y: int, level: str, count: int, day: str) -> str:
    colors = BLOCK_COLORS.get(level, BLOCK_COLORS["NONE"])
    safe_day = escape(day)
    label = f"{count} contributions on {safe_day}"
    dirt = "#80502f" if level != "NONE" else colors["side"]
    dirt_highlight = "#bc7a43" if level != "NONE" else "#505b62"
    return (
        f'<g aria-label="{escape(label)}">'
        f'<title>{escape(label)}</title>'
        f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="1" fill="{colors["body"]}" stroke="#18231e" stroke-width="1"/>'
        f'<path d="M{x + 1} {y + 1}H{x + CELL - 1}V{y + 3}H{x + 1}Z" fill="{colors["top"]}"/>'
        f'<path d="M{x + 1} {y + 4}H{x + CELL - 1}V{y + CELL - 3}H{x + 1}Z" fill="{colors["body"]}"/>'
        f'<path d="M{x + 1} {y + CELL - 3}H{x + CELL - 1}V{y + CELL - 1}H{x + 1}Z" fill="{dirt}"/>'
        f'<path d="M{x + 1} {y + CELL - 3}H{x + CELL - 1}" stroke="{dirt_highlight}" stroke-width="1"/>'
        f'<path d="M{x + 1} {y + 1}V{y + CELL - 1}" stroke="#ffffff" stroke-opacity=".13" stroke-width="1"/>'
        f'</g>'
    )


def build_svg(calendar: dict, start: date, end: date) -> str:
    total = int(calendar.get("totalContributions", 0))
    weeks = calendar.get("weeks", [])
    grid_width = max(0, len(weeks) * STEP - (STEP - CELL))
    grid_height = 7 * STEP - (STEP - CELL)

    chunks = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-labelledby="title description">',
        '<title id="title">Minecraft grass block contribution calendar</title>',
        f'<desc id="description">{total} GitHub contributions from {start.isoformat()} through {end.isoformat()}, shown as Minecraft grass and stone blocks.</desc>',
        '<defs>',
        '<linearGradient id="sky" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#1b2b2b"/><stop offset="1" stop-color="#111b20"/></linearGradient>',
        '<linearGradient id="grass-edge" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#8bd34c"/><stop offset=".38" stop-color="#4d9b42"/><stop offset=".39" stop-color="#83512f"/><stop offset="1" stop-color="#543321"/></linearGradient>',
        '</defs>',
        '<rect width="960" height="246" rx="4" fill="#10171b"/>',
        '<rect x="5" y="5" width="950" height="236" rx="2" fill="url(#sky)" stroke="#52624b" stroke-width="2"/>',
        '<rect x="7" y="7" width="946" height="5" fill="url(#grass-edge)"/>',
        '<path d="M18 17h7v2h-5v5h-2zm924 0h-7v2h5v5h2zM18 229h7v-2h-5v-5h-2zm924 0h-7v-2h5v-5h2z" fill="#7a9c63"/>',
        # Pixel grass block emblem.
        '<g transform="translate(28 26)" shape-rendering="crispEdges"><rect width="30" height="30" fill="#80502f" stroke="#121c19" stroke-width="2"/><rect width="30" height="10" fill="#58a844"/><rect y="2" width="30" height="3" fill="#a5df62"/><rect x="4" y="13" width="5" height="4" fill="#a86c3d"/><rect x="17" y="20" width="8" height="4" fill="#603a27"/><rect x="11" y="10" width="3" height="4" fill="#76bb4d"/></g>',
        svg_text(70, 42, "CONTRIBUTION BIOME", size=19, fill="#d9f2b1", extra='letter-spacing="1.5"'),
        svg_text(71, 60, f"{start.strftime('%b %d, %Y')} — {end.strftime('%b %d, %Y')}", size=10, fill="#8ca592", weight=500),
        svg_text(925, 35, f"{total:,}", size=20, fill="#b9eb6d", extra='text-anchor="end"'),
        svg_text(925, 52, "CONTRIBUTIONS", size=9, fill="#8ca592", weight=700, extra='text-anchor="end" letter-spacing="1"'),
        svg_text(925, 69, "LAST 365 DAYS", size=8, fill="#5f796b", weight=600, extra='text-anchor="end" letter-spacing="1"'),
        '<path d="M28 76H932" stroke="#35463d" stroke-width="1"/>',
    ]

    first_month = None
    for week_index, week in enumerate(weeks):
        days = week.get("contributionDays", [])
        for item in days:
            day = date.fromisoformat(item["date"])
            weekday = int(item["weekday"])
            x = GRID_X + week_index * STEP
            y = GRID_Y + weekday * STEP
            count = int(item.get("contributionCount", 0))
            level = item.get("contributionLevel", "NONE")
            chunks.append(block_svg(x, y, level, count, item["date"]))

            month_key = (day.year, day.month)
            if day.day == 1 and month_key != first_month:
                chunks.append(svg_text(x, GRID_Y - 10, day.strftime("%b").upper(), size=9, fill="#90aa96", weight=700))
                first_month = month_key

    # Sparse weekday labels keep the calendar easy to scan at profile width.
    for weekday, label in GRID_WEEKDAY_LABELS.items():
        y = GRID_Y + weekday * STEP + 8
        chunks.append(svg_text(122, y, label, size=8, fill="#71877a", weight=700, extra='text-anchor="end"'))

    chunks.extend([
        f'<rect x="{GRID_X - 9}" y="{GRID_Y - 5}" width="{grid_width + 18}" height="{grid_height + 10}" fill="none" stroke="#2a3a33" stroke-width="1"/>',
        '<path d="M28 202H932" stroke="#35463d" stroke-width="1"/>',
        svg_text(30, 222, "A BLOCK FOR EVERY DAY IN YOUR WORLD", size=9, fill="#769080", weight=700, extra='letter-spacing=".7"'),
        svg_text(654, 222, "LESS", size=8, fill="#8ca592", weight=700, extra='text-anchor="end"'),
    ])

    legend_x = 666
    for index, level in enumerate(("NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE")):
        chunks.append(block_svg(legend_x + index * 17, 212, level, 0, "legend"))
    chunks.append(svg_text(762, 222, "MORE", size=8, fill="#8ca592", weight=700))
    chunks.extend([
        '<rect x="29" y="229" width="902" height="1" fill="#27362f"/>',
        '</svg>',
    ])
    return "\n".join(chunks)


def main() -> int:
    try:
        today = datetime.now(timezone.utc).date()
        start = today - timedelta(days=364)
        calendar = api_get_calendar(start, today)
        svg = build_svg(calendar, start, today)
        OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT_PATH.write_text(svg, encoding="utf-8")
        print(f"Generated {OUTPUT_PATH} for {USERNAME} ({calendar.get('totalContributions', 0)} contributions).")
    except Exception as exc:
        print(f"Unable to generate contribution graph: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
