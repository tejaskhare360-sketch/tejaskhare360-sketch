#!/usr/bin/env python3
"""Generate a Minecraft mining-scene SVG from a GitHub contribution calendar."""

import json
import os
import random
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

WIDTH = 880
HEIGHT = 184
CELL = 16
GRID_X = 16
GRID_Y = 38

# Contributions are mined as progressively rarer ores in the stone wall.
ORE_COLORS = {
    "FIRST_QUARTILE": {"name": "COAL", "shadow": "#282b2c", "body": "#454849", "spark": "#a6aaa5"},
    "SECOND_QUARTILE": {"name": "IRON", "shadow": "#594b3d", "body": "#c4a783", "spark": "#f0d5ae"},
    "THIRD_QUARTILE": {"name": "GOLD", "shadow": "#6b5224", "body": "#efc33c", "spark": "#fff19a"},
    "FOURTH_QUARTILE": {"name": "DIAMOND", "shadow": "#14505a", "body": "#40c7d2", "spark": "#b8ffff"},
}
STONE_COLORS = ("#737775", "#797d7a", "#7f827f", "#858885")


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


def stone_block_svg(x: int, y: int, level: str, count: int, day: str) -> str:
    label = f"{count} contributions on {day}"
    seed = sum((index + 1) * ord(char) for index, char in enumerate(day))
    rng = random.Random(seed)
    stone = rng.choice(STONE_COLORS)
    chunks = [
        f'<g aria-label="{escape(label)}"><title>{escape(label)}</title>',
        f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" fill="{stone}" stroke="#4c514e" stroke-width=".8"/>',
        f'<path d="M{x + 1} {y + 1}H{x + CELL - 1}" stroke="#aeb2ac" stroke-opacity=".22"/>',
        f'<path d="M{x + 1} {y + CELL - 1}H{x + CELL - 1}M{x + CELL - 1} {y + 1}V{y + CELL - 1}" stroke="#343a38" stroke-opacity=".55"/>',
    ]

    # Deterministic stone flecks keep the wall textured and the SVG stable.
    for _ in range(4):
        px = x + rng.randint(2, 13)
        py = y + rng.randint(2, 13)
        size = rng.choice((1, 2))
        fleck = rng.choice(("#555a58", "#9a9d98", "#686d6a"))
        chunks.append(f'<rect x="{px}" y="{py}" width="{size}" height="{size}" fill="{fleck}"/>')

    ore = ORE_COLORS.get(level)
    if ore:
        cluster_positions = ((3, 3), (10, 9), (3, 11), (10, 3))
        cluster_count = min(4, 1 + (count >= 4) + (count >= 10) + (count >= 20))
        for ox, oy in cluster_positions[:cluster_count]:
            chunks.extend([
                f'<rect x="{x + ox}" y="{y + oy}" width="4" height="4" fill="{ore["shadow"]}"/>',
                f'<rect x="{x + ox + 1}" y="{y + oy + 1}" width="2" height="2" fill="{ore["body"]}"/>',
                f'<rect x="{x + ox + 1}" y="{y + oy + 1}" width="1" height="1" fill="{ore["spark"]}"/>',
            ])

    chunks.append("</g>")
    return "".join(chunks)


def ore_legend_item(x: int, y: int, level: str) -> str:
    ore = ORE_COLORS[level]
    return (
        f'<g transform="translate({x} {y})" shape-rendering="crispEdges">'
        f'<rect width="9" height="9" fill="#777b78" stroke="#343a38"/>'
        f'<rect x="3" y="3" width="4" height="4" fill="{ore["shadow"]}"/>'
        f'<rect x="4" y="4" width="2" height="2" fill="{ore["body"]}"/>'
        f'<rect x="4" y="4" width="1" height="1" fill="{ore["spark"]}"/>'
        f'</g>{svg_text(x + 13, y + 8, ore["name"], size=7, fill="#e2d7bf", weight=700)}'
    )


def build_svg(calendar: dict, start: date, end: date) -> str:
    total = int(calendar.get("totalContributions", 0))
    weeks = calendar.get("weeks", [])
    chunks = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-labelledby="title description">',
        '<title id="title">Minecraft underground contribution mine</title>',
        f'<desc id="description">{total} GitHub contributions from {start.isoformat()} through {end.isoformat()}, mined as coal, iron, gold, and diamond ore in a Minecraft stone wall.</desc>',
        '<defs>',
        '<linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#38515a"/><stop offset="1" stop-color="#253834"/></linearGradient>',
        '</defs>',
        '<rect width="880" height="184" fill="#513826"/>',
        '<rect width="880" height="20" fill="url(#sky)"/>',
        # A pixel sky, tiny torch, and grass tufts set the scene above ground.
        '<g fill="#8ca19a" opacity=".48" shape-rendering="crispEdges"><rect x="195" y="5" width="24" height="3"/><rect x="201" y="2" width="13" height="3"/><rect x="540" y="7" width="31" height="3"/><rect x="548" y="4" width="16" height="3"/></g>',
        '<g shape-rendering="crispEdges"><rect x="82" y="9" width="3" height="9" fill="#87542f"/><rect x="80" y="6" width="7" height="4" fill="#ffb52e"/><rect x="82" y="4" width="3" height="3" fill="#fff39a"/></g>',
        '<g fill="#78b94b" shape-rendering="crispEdges"><rect x="135" y="14" width="2" height="4"/><rect x="132" y="12" width="2" height="5"/><rect x="139" y="11" width="2" height="6"/><rect x="308" y="14" width="2" height="4"/><rect x="305" y="11" width="2" height="6"/><rect x="312" y="12" width="2" height="5"/><rect x="455" y="14" width="2" height="4"/><rect x="452" y="11" width="2" height="6"/><rect x="459" y="12" width="2" height="5"/><rect x="650" y="14" width="2" height="4"/><rect x="647" y="11" width="2" height="6"/><rect x="654" y="12" width="2" height="5"/><rect x="775" y="14" width="2" height="4"/><rect x="772" y="11" width="2" height="6"/><rect x="779" y="12" width="2" height="5"/></g>',
        svg_text(12, 13, "OVERWORLD", size=7, fill="#d5e4c9", weight=700, extra='letter-spacing=".7"'),
        svg_text(868, 13, "LAST 365 DAYS", size=7, fill="#d5e4c9", weight=700, extra='text-anchor="end" letter-spacing=".7"'),
        '<rect y="18" width="880" height="3" fill="#8acb4c"/><rect y="21" width="880" height="3" fill="#4d8d39"/><rect y="24" width="880" height="14" fill="#80502f"/>',
        '<g fill="#a86d3d" opacity=".72" shape-rendering="crispEdges"><rect x="18" y="27" width="8" height="3"/><rect x="63" y="32" width="5" height="2"/><rect x="117" y="26" width="6" height="3"/><rect x="179" y="33" width="9" height="2"/><rect x="245" y="28" width="5" height="3"/><rect x="301" y="34" width="7" height="2"/><rect x="369" y="27" width="9" height="3"/><rect x="423" y="32" width="5" height="2"/><rect x="488" y="27" width="7" height="3"/><rect x="552" y="33" width="9" height="2"/><rect x="615" y="28" width="5" height="3"/><rect x="681" y="34" width="8" height="2"/><rect x="741" y="27" width="7" height="3"/><rect x="814" y="32" width="9" height="2"/></g>',
        '<rect x="0" y="37" width="880" height="114" fill="#777b78"/>',
    ]

    for week_index, week in enumerate(weeks):
        for item in week.get("contributionDays", []):
            weekday = int(item["weekday"])
            x = GRID_X + week_index * CELL
            y = GRID_Y + weekday * CELL
            count = int(item.get("contributionCount", 0))
            level = item.get("contributionLevel", "NONE")
            chunks.append(stone_block_svg(x, y, level, count, item["date"]))

    chunks.extend([
        # Dirt border and compact ore key echo the reference image's HUD.
        '<rect y="150" width="880" height="34" fill="#80502f"/>',
        '<rect y="150" width="880" height="3" fill="#4d8d39"/>',
        '<g fill="#a86d3d" opacity=".65" shape-rendering="crispEdges"><rect x="12" y="160" width="12" height="3"/><rect x="91" y="171" width="7" height="2"/><rect x="182" y="159" width="10" height="3"/><rect x="270" y="171" width="12" height="2"/><rect x="586" y="160" width="9" height="3"/><rect x="702" y="171" width="11" height="2"/><rect x="823" y="159" width="12" height="3"/></g>',
        svg_text(12, 174, f"{total:,} CONTRIBUTIONS", size=9, fill="#fff0d0", weight=700, extra='letter-spacing=".5"'),
        ore_legend_item(284, 161, "FIRST_QUARTILE"),
        ore_legend_item(375, 161, "SECOND_QUARTILE"),
        ore_legend_item(462, 161, "THIRD_QUARTILE"),
        ore_legend_item(551, 161, "FOURTH_QUARTILE"),
        svg_text(868, 174, f"{start.year} — {end.year}  /  OVERWORLD", size=7, fill="#e2d7bf", weight=700, extra='text-anchor="end"'),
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
