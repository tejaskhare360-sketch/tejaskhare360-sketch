#!/usr/bin/env python3
"""Render a 52-week GitHub contribution calendar as an original voxel Overworld SVG."""

from __future__ import annotations

import hashlib
import html
import json
import os
import re
import sys
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

USERNAME = os.environ.get("GITHUB_USERNAME", "tejaskhare360-sketch")
TOKEN = os.environ.get("CONTRIBUTIONS_TOKEN") or os.environ.get("GITHUB_TOKEN", "")
README_PATH = Path("README.md")
SVG_PATH = Path("img/contribution-map.svg")
WEEK_COUNT = 52
DAY_COUNT = 7
CELL_COUNT = WEEK_COUNT * DAY_COUNT

HALF_WIDTH = 16
HALF_DEPTH = 8
BLOCK_HEIGHT = 16
STEP_X = 16
STEP_Y = 8
GRID_X = 280
GRID_Y = 165
BASE_DEPTH = 3
SVG_WIDTH = 1320
SVG_HEIGHT = 720

GRAPHQL_QUERY = """
query ContributionMap($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
          }
        }
      }
    }
  }
}
"""

MAP_SOURCE_PATTERN = re.compile(
    r'(?<=src=")\./img/contribution-map\.svg(?:\?rev=[0-9a-f]{12})?(?=")'
)

ORE_PALETTES = {
    "coal": ("#20262a", "#30373b", "#12181c"),
    "iron": ("#d2b59c", "#a98770", "#eee0cb"),
    "copper": ("#d17b48", "#a75538", "#efad70"),
    "gold": ("#f4cb4f", "#bd922d", "#ffe995"),
    "lapis": ("#416fc0", "#2b4b94", "#719be0"),
    "diamond": ("#54d6d2", "#289d9c", "#a2fff2"),
}


def request_graphql(start: date, end: date) -> dict:
    if not TOKEN:
        raise RuntimeError("CONTRIBUTIONS_TOKEN or GITHUB_TOKEN is required")

    payload = {
        "query": GRAPHQL_QUERY,
        "variables": {
            "login": USERNAME,
            "from": f"{start.isoformat()}T00:00:00Z",
            "to": f"{end.isoformat()}T23:59:59Z",
        },
    }
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": "minecraft-contribution-map",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        body = json.loads(response.read().decode("utf-8"))

    if body.get("errors"):
        messages = "; ".join(error.get("message", "GraphQL error") for error in body["errors"])
        raise RuntimeError(f"GitHub GraphQL request failed: {messages}")
    return body


def calendar_range(today: date) -> tuple[date, date]:
    # Sunday through Saturday, exactly 52 complete weeks. Future days in the
    # current week are retained as zeroes so the calendar remains 52 × 7.
    end = today + timedelta(days=(5 - today.weekday()) % 7)
    return end - timedelta(days=CELL_COUNT - 1), end


def fetch_contributions(today: date) -> tuple[list[dict], date, date, int]:
    start, end = calendar_range(today)
    response = request_graphql(start, today)
    try:
        collection = response["data"]["user"]["contributionsCollection"]
        calendar = collection["contributionCalendar"]
    except (KeyError, TypeError) as exc:
        raise RuntimeError("GitHub returned no contribution calendar for this user") from exc

    by_date: dict[date, int] = {}
    for week in calendar.get("weeks", []):
        for item in week.get("contributionDays", []):
            try:
                day = date.fromisoformat(item["date"])
                by_date[day] = int(item["contributionCount"])
            except (KeyError, TypeError, ValueError):
                continue

    rows = []
    for offset in range(CELL_COUNT):
        day = start + timedelta(days=offset)
        rows.append(
            {
                "date": day,
                "count": by_date.get(day, 0),
                "week": offset // DAY_COUNT,
                "weekday": offset % DAY_COUNT,
            }
        )
    return rows, start, end, sum(row["count"] for row in rows)


def noise(x: int, y: int, seed: int = 0) -> int:
    return (x * 37 + y * 53 + x * y * 11 + seed * 19 + (x ^ (y * 3)) * 7) % 101


def grass_color(value: int) -> str:
    if value < 13:
        return "#477f2d"
    if value < 34:
        return "#579334"
    if value < 73:
        return "#6eae3e"
    if value < 91:
        return "#84c94a"
    return "#a0df5d"


def dirt_color(value: int) -> str:
    if value < 15:
        return "#57382a"
    if value < 39:
        return "#71472c"
    if value < 77:
        return "#8b5732"
    if value < 94:
        return "#a56a37"
    return "#bd8044"


def stone_color(value: int) -> str:
    if value < 15:
        return "#5e6668"
    if value < 39:
        return "#70797a"
    if value < 76:
        return "#858d8d"
    if value < 93:
        return "#9da2a0"
    return "#b1b5ae"


def texture_grid(name: str) -> list[list[str]]:
    grid: list[list[str]] = []
    seed = sum((index + 1) * ord(char) for index, char in enumerate(name))
    for y in range(16):
        row = []
        for x in range(16):
            # Group neighboring pixels into small flecks so each 16×16 texture
            # still reads as pixel art when the complete SVG is scaled in GitHub.
            texture_scale = 3 if name in {"grass-top", "grass-side", "leaves"} else 2
            value = noise(x // texture_scale, y // texture_scale, seed)
            if name == "grass-top":
                color = grass_color(value)
            elif name == "grass-side":
                if y < 3 or (y == 3 and value < 72):
                    color = grass_color(value)
                else:
                    color = dirt_color(noise(x, y, seed + 5))
            elif name == "dirt":
                color = dirt_color(value)
            elif name == "stone" or name.startswith("ore-"):
                color = stone_color(value)
            elif name == "leaves":
                color = ("#28693a", "#357f3f", "#45944a", "#56a653", "#6bb75b")[value // 21]
            elif name == "wood":
                stripe = (x + (y // 5) * 2) % 7
                color = "#69432b" if stripe == 0 else "#8a5833" if stripe < 3 else "#a96d3d"
                if (x, y) in {(4, 5), (5, 5), (4, 6), (11, 11), (12, 11), (11, 12)}:
                    color = "#503622"
            elif name == "wood-top":
                radius = ((x - 7.5) ** 2 + (y - 7.5) ** 2) ** 0.5
                color = "#a66b3b" if int(radius) % 3 else "#6d482e"
            else:
                color = "#777"
            row.append(color)
        grid.append(row)

    if name.startswith("ore-"):
        palette = ORE_PALETTES[name.removeprefix("ore-")]
        colors = (palette[0], palette[1], palette[2])
        shapes = (
            ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1), (1, 1)),
            ((0, 0), (1, 0), (0, 1), (-1, 1), (1, -1)),
        )
        for cluster in range(2):
            cx = (seed * (cluster + 3) + cluster * 7 + 3) % 16
            cy = (seed * (cluster + 5) + cluster * 11 + 5) % 16
            for index, (dx, dy) in enumerate(shapes[cluster]):
                x = (cx + dx) % 16
                y = (cy + dy) % 16
                grid[y][x] = colors[(index + cluster) % len(colors)]
    return grid


def pattern_markup(name: str) -> str:
    grid = texture_grid(name)
    elements = [
        f'<pattern id="{name}" patternUnits="userSpaceOnUse" width="16" height="16" '
        'shape-rendering="crispEdges">'
    ]
    for y, row in enumerate(grid):
        x = 0
        while x < 16:
            color = row[x]
            end = x + 1
            while end < 16 and row[end] == color:
                end += 1
            elements.append(
                f'<rect x="{x}" y="{y}" width="{end - x}" height="1" fill="{color}"/>'
            )
            x = end
    elements.append("</pattern>")
    return "".join(elements)


def polygon(points: list[tuple[int, int]]) -> str:
    return " ".join(f"{x},{y}" for x, y in points)


def top_face(cx: int, cy: int) -> list[tuple[int, int]]:
    return [
        (cx, cy - HALF_DEPTH),
        (cx + HALF_WIDTH, cy),
        (cx, cy + HALF_DEPTH),
        (cx - HALF_WIDTH, cy),
    ]


def contribution_level(count: int) -> int:
    if count <= 0:
        return 0
    if count == 1:
        return 1
    if count <= 3:
        return 2
    if count <= 7:
        return 3
    if count <= 15:
        return 4
    return 5


def deep_texture(week: int, weekday: int, layer: int) -> str:
    value = (week * 37 + weekday * 19 + layer * 29 + week * weekday * 3) % 101
    if value < 7:
        return "ore-coal"
    if value < 12:
        return "ore-iron"
    if value < 16:
        return "ore-copper"
    if value < 18:
        return "ore-lapis"
    if value < 20:
        return "ore-gold"
    if value < 21:
        return "ore-diamond"
    return "stone"


def block_column(row: dict) -> str:
    week = row["week"]
    weekday = row["weekday"]
    count = row["count"]
    elevation = contribution_level(count)
    block_count = BASE_DEPTH + elevation
    cx = GRID_X + week * STEP_X - weekday * STEP_X
    surface_y = GRID_Y + week * STEP_Y + weekday * STEP_Y
    top_y = surface_y - elevation * BLOCK_HEIGHT
    bottom_y = top_y + (block_count - 1) * BLOCK_HEIGHT
    date_label = row["date"].isoformat()
    title = html.escape(f"{date_label}: {count} contribution{'s' if count != 1 else ''}")

    parts = [f'<g class="day" data-date="{date_label}" data-count="{count}"><title>{title}</title>']
    shadow = [(cx, bottom_y + HALF_DEPTH + 4), (cx + HALF_WIDTH, bottom_y + 4),
              (cx, bottom_y - HALF_DEPTH + 4), (cx - HALF_WIDTH, bottom_y + 4)]
    parts.append(
        f'<polygon points="{polygon(shadow)}" fill="#15382c" opacity="0.12"/>'
    )

    for layer in range(block_count):
        layer_y = top_y + layer * BLOCK_HEIGHT
        if layer == 0:
            material = "grass-side"
        elif layer == 1:
            material = "dirt"
        else:
            material = deep_texture(week, weekday, layer)
        left = [
            (cx - HALF_WIDTH, layer_y),
            (cx, layer_y + HALF_DEPTH),
            (cx, layer_y + HALF_DEPTH + BLOCK_HEIGHT),
            (cx - HALF_WIDTH, layer_y + BLOCK_HEIGHT),
        ]
        right = [
            (cx, layer_y + HALF_DEPTH),
            (cx + HALF_WIDTH, layer_y),
            (cx + HALF_WIDTH, layer_y + BLOCK_HEIGHT),
            (cx, layer_y + HALF_DEPTH + BLOCK_HEIGHT),
        ]
        parts.append(
            f'<polygon points="{polygon(left)}" fill="url(#{material})" '
            'stroke="#30482d" stroke-width="0.8" stroke-linejoin="miter"/>'
        )
        parts.append(
            f'<polygon points="{polygon(right)}" fill="url(#{material})" '
            'stroke="#263b2a" stroke-width="0.8" stroke-linejoin="miter"/>'
        )
        parts.append(f'<polygon points="{polygon(right)}" fill="#101b19" opacity="0.13"/>')

    cap = top_face(cx, top_y)
    parts.append(
        f'<polygon points="{polygon(cap)}" fill="url(#grass-top)" '
        'stroke="#31532e" stroke-width="0.9" stroke-linejoin="miter"/>'
    )
    parts.append(
        f'<path d="M {cx - HALF_WIDTH},{top_y} L {cx},{top_y + HALF_DEPTH} '
        f'L {cx + HALF_WIDTH},{top_y}" fill="none" stroke="#c3e77c" '
        'stroke-opacity="0.43" stroke-width="0.8"/>'
    )

    if count == 0 and (week * 19 + weekday * 31) % 19 == 0:
        fx, fy = cx + 4, top_y - 5
        flower = ("#f4e68b", "#e98eae", "#bd9be8")[(week + weekday) % 3]
        parts.extend(
            [
                f'<rect x="{fx}" y="{fy}" width="2" height="7" fill="#477d39"/>',
                f'<rect x="{fx - 2}" y="{fy - 2}" width="2" height="2" fill="{flower}"/>',
                f'<rect x="{fx + 2}" y="{fy - 2}" width="2" height="2" fill="{flower}"/>',
                f'<rect x="{fx}" y="{fy - 4}" width="2" height="2" fill="{flower}"/>',
                f'<rect x="{fx}" y="{fy}" width="2" height="2" fill="#f7d85c"/>',
            ]
        )
    parts.append("</g>")
    return "".join(parts)


def static_column(cx: int, top_y: int, blocks: int, side: str, top: str) -> str:
    parts = []
    for layer in range(blocks):
        cy = top_y + layer * BLOCK_HEIGHT
        left = [
            (cx - HALF_WIDTH, cy),
            (cx, cy + HALF_DEPTH),
            (cx, cy + HALF_DEPTH + BLOCK_HEIGHT),
            (cx - HALF_WIDTH, cy + BLOCK_HEIGHT),
        ]
        right = [
            (cx, cy + HALF_DEPTH),
            (cx + HALF_WIDTH, cy),
            (cx + HALF_WIDTH, cy + BLOCK_HEIGHT),
            (cx, cy + HALF_DEPTH + BLOCK_HEIGHT),
        ]
        parts.append(
            f'<polygon points="{polygon(left)}" fill="url(#{side})" '
            'stroke="#30482d" stroke-width="0.8"/>'
        )
        parts.append(
            f'<polygon points="{polygon(right)}" fill="url(#{side})" '
            'stroke="#263b2a" stroke-width="0.8"/>'
        )
        parts.append(f'<polygon points="{polygon(right)}" fill="#101b19" opacity="0.14"/>')
    cap = top_face(cx, top_y)
    parts.append(
        f'<polygon points="{polygon(cap)}" fill="url(#{top})" '
        'stroke="#30482d" stroke-width="0.8"/>'
    )
    return "".join(parts)


def month_labels(start: date) -> str:
    parts = []
    previous = None
    for week in range(WEEK_COUNT):
        week_date = start + timedelta(days=week * DAY_COUNT)
        # A 52-week window can begin with only a few days of its first month.
        # Skip that short label so it cannot collide with the next month.
        if week == 0 and week_date.day >= 22:
            continue
        key = (week_date.year, week_date.month)
        if key == previous:
            continue
        previous = key
        x = GRID_X + week * STEP_X - 12
        y = GRID_Y + week * STEP_Y - 20
        parts.append(
            f'<text x="{x}" y="{y}" class="month">{week_date.strftime("%b").upper()}</text>'
        )
    return "".join(parts)


def day_labels() -> str:
    labels = ("SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT")
    parts = []
    for weekday, label in enumerate(labels):
        x = GRID_X - weekday * STEP_X - HALF_WIDTH - 8
        y = GRID_Y + weekday * STEP_Y + 3
        parts.append(f'<text x="{x}" y="{y}" class="weekday">{label}</text>')
    return "".join(parts)


def background_and_tree() -> str:
    parts = [
        '<rect width="1320" height="720" rx="12" fill="url(#sky)"/>',
        '<path d="M0 333 L155 300 L280 326 L430 281 L562 320 L700 272 L848 318 L1014 277 L1164 314 L1320 276 L1320 720 L0 720Z" fill="#98d57b" opacity="0.42"/>',
        '<path d="M0 390 L160 350 L305 378 L475 336 L636 374 L794 332 L974 377 L1146 337 L1320 368 L1320 720 L0 720Z" fill="#6cb45c" opacity="0.3"/>',
        '<g fill="#f4fcff" opacity="0.84" shape-rendering="crispEdges">',
        '<rect x="784" y="68" width="112" height="13"/><rect x="804" y="55" width="52" height="13"/><rect x="863" y="61" width="34" height="11"/>',
        '<rect x="1018" y="121" width="76" height="11"/><rect x="1036" y="109" width="40" height="12"/>',
        '<rect x="72" y="111" width="74" height="10"/><rect x="87" y="100" width="39" height="11"/>',
        '</g>',
    ]

    # Original voxel tree decoration on a grass plinth outside the calendar.
    tree_x = 1190
    ground_y = 590
    trunk_y = 510
    parts.append(static_column(tree_x, ground_y, 2, "grass-side", "grass-top"))
    parts.append(static_column(tree_x, trunk_y, 5, "wood", "wood-top"))
    leaf_cubes = [
        (-32, -48), (-16, -62), (0, -68), (16, -62), (32, -48),
        (-48, -32), (-32, -30), (-16, -34), (0, -38), (16, -34),
        (32, -30), (48, -32), (-32, -12), (-16, -14), (0, -18),
        (16, -14), (32, -12),
    ]
    for dx, dy in leaf_cubes:
        parts.append(static_column(tree_x + dx, trunk_y + dy, 1, "leaves", "leaves"))

    return "".join(parts)


def render_svg(rows: list[dict], start: date, end: date, today: date, total: int) -> str:
    texture_names = (
        "grass-top", "grass-side", "dirt", "stone", "leaves", "wood", "wood-top",
        "ore-coal", "ore-iron", "ore-copper", "ore-gold", "ore-lapis", "ore-diamond",
    )
    patterns = "".join(pattern_markup(name) for name in texture_names)
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<svg xmlns="http://www.w3.org/2000/svg" width="1320" height="720" viewBox="0 0 1320 720" role="img" aria-labelledby="title description">',
        '<title id="title">Minecraft Overworld GitHub Contribution Map</title>',
        f'<desc id="description">A 52 week by 7 day isometric plains biome spanning {start.isoformat()} through {end.isoformat()}, with contribution data through {today.isoformat()}. The map contains {total} contributions. Each voxel title contains its exact date and contribution count. It uses original 16 by 16 pixel patterns and is not an official Minecraft product.</desc>',
        '<defs>',
        '<linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#79c9ef"/><stop offset="68%" stop-color="#c9edee"/><stop offset="100%" stop-color="#e9f5d1"/></linearGradient>',
        patterns,
        '</defs>',
        background_and_tree(),
        '<g font-family="monospace" shape-rendering="crispEdges">',
        '<text x="38" y="43" fill="#183b2c" font-size="24" font-weight="bold" letter-spacing="1">OVERWORLD</text>',
        '<text x="40" y="65" fill="#315843" font-size="11" letter-spacing="1">52 WEEKS · 364 DAYS · SUNDAY—SATURDAY</text>',
        f'<text x="1280" y="43" text-anchor="end" fill="#183b2c" font-size="16" font-weight="bold">{total:,} CONTRIBUTIONS</text>',
        f'<text x="1280" y="63" text-anchor="end" fill="#315843" font-size="10">{start.isoformat()} — {today.isoformat()}</text>',
        month_labels(start),
        day_labels(),
        '</g>',
        '<g class="calendar" shape-rendering="crispEdges">',
    ]

    for row in sorted(rows, key=lambda item: (item["week"] + item["weekday"], item["week"])):
        parts.append(block_column(row))
    parts.append('</g>')

    legend_y = 690
    legend_x = 38
    legend = (("0", "#6ba944"), ("1", "#77b94a"), ("2–3", "#84c552"),
              ("4–7", "#92d35b"), ("8–15", "#a4df68"), ("16+", "#b6e775"))
    parts.append('<g font-family="monospace" font-size="10" fill="#254b34">')
    parts.append(f'<text x="{legend_x}" y="{legend_y}">HEIGHT BY CONTRIBUTIONS</text>')
    cursor = 252
    for label, color in legend:
        diamond = [(cursor, legend_y - 7), (cursor + 9, legend_y - 2),
                   (cursor, legend_y + 3), (cursor - 9, legend_y - 2)]
        parts.append(
            f'<polygon points="{polygon(diamond)}" fill="{color}" stroke="#31532e" stroke-width="0.7"/>'
        )
        parts.append(f'<text x="{cursor + 14}" y="{legend_y + 1}">{label}</text>')
        cursor += 72
    parts.append('<text x="1280" y="691" text-anchor="end">HOVER A BLOCK FOR DATE + COUNT</text>')
    parts.append('</g></svg>')
    return "".join(parts)


def update_readme_cache_key(svg: str) -> str:
    content = README_PATH.read_text(encoding="utf-8")
    digest = hashlib.sha256(svg.encode("utf-8")).hexdigest()[:12]
    updated, replacements = MAP_SOURCE_PATTERN.subn(
        f"./img/contribution-map.svg?rev={digest}", content, count=1
    )
    if replacements != 1:
        raise RuntimeError("Could not find the existing contribution map image source in README.md")
    README_PATH.write_text(updated, encoding="utf-8")
    return digest


def main() -> int:
    today = datetime.now(timezone.utc).date()
    rows, start, end, total = fetch_contributions(today)
    svg = render_svg(rows, start, end, today, total)
    SVG_PATH.parent.mkdir(parents=True, exist_ok=True)
    SVG_PATH.write_text(svg, encoding="utf-8")
    digest = update_readme_cache_key(svg)
    print(
        f"Generated {SVG_PATH} for {USERNAME}: {total} contributions, "
        f"{start.isoformat()} through {end.isoformat()}, data through {today.isoformat()}, cache key {digest}."
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Contribution map generation failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
