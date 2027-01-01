#!/usr/bin/env python3
"""Render GitHub's profile calendar and contribution history as voxel SVGs."""

from __future__ import annotations

import hashlib
import html
import json
import math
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
RADAR_PATH = Path("img/contribution-radar.svg")
STREAK_PATH = Path("img/contribution-streak.svg")
DAY_COUNT = 7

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
query ContributionMap($login: String!) {
  user(login: $login) {
    contributionsCollection {
      startedAt
      contributionYears
      restrictedContributionsCount
      totalCommitContributions
      totalIssueContributions
      totalPullRequestContributions
      totalPullRequestReviewContributions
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
    repositories(ownerAffiliations: [OWNER], first: 1) {
      totalCount
    }
  }
}
"""

MAP_SOURCE_PATTERN = re.compile(
    r'(?<=src=")\./img/contribution-map\.svg(?:\?rev=[0-9a-f]{12})?(?=")'
)
RADAR_SOURCE_PATTERN = re.compile(
    r'(?<=src=")\./img/contribution-radar\.svg(?:\?rev=[0-9a-f]{12})?(?=")'
)
STREAK_SOURCE_PATTERN = re.compile(
    r'(?<=src=")\./img/contribution-streak\.svg(?:\?rev=[0-9a-f]{12})?(?=")'
)
RADAR_METRICS = (
    ("COMMITS", "totalCommitContributions"),
    ("ISSUES", "totalIssueContributions"),
    ("PULL REQUESTS", "totalPullRequestContributions"),
    ("REVIEWS", "totalPullRequestReviewContributions"),
    ("REPOSITORIES", "ownedRepositoryCount"),
)

ORE_PALETTES = {
    "coal": ("#20262a", "#30373b", "#12181c"),
    "iron": ("#d2b59c", "#a98770", "#eee0cb"),
    "copper": ("#d17b48", "#a75538", "#efad70"),
    "gold": ("#f4cb4f", "#bd922d", "#ffe995"),
    "lapis": ("#416fc0", "#2b4b94", "#719be0"),
    "diamond": ("#54d6d2", "#289d9c", "#a2fff2"),
}


def request_graphql(query: str, variables: dict) -> dict:
    if not TOKEN:
        raise RuntimeError("CONTRIBUTIONS_TOKEN or GITHUB_TOKEN is required")

    payload = {"query": query, "variables": variables}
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


def calendar_days(calendar: dict) -> dict[date, int]:
    days = {}
    for week in calendar["weeks"]:
        for item in week["contributionDays"]:
            days[date.fromisoformat(item["date"])] = int(item["contributionCount"])
    return days


def sunday_on_or_before(day: date) -> date:
    return day - timedelta(days=(day.weekday() + 1) % DAY_COUNT)


def fetch_history(years: list[int], today: date) -> tuple[list[dict], int]:
    # Short ranges avoid GitHub's one-year limit and preserve partial weeks
    # at year boundaries. History is used for the lifetime total and streaks.
    ranges = []
    for year in sorted(set(years)):
        if not 2008 <= year <= today.year + 1:
            raise RuntimeError(f"Unexpected contribution year: {year}")
        # GitHub's profile timezone can enter January before the UTC runner.
        # Wait for the profile day to advance if it has no contributions yet.
        if year > today.year:
            continue
        for start, end in ((date(year, 1, 1), date(year, 6, 30)),
                           (date(year, 7, 1), date(year, 12, 31))):
            end = min(end, today)
            if start <= end:
                ranges.append((start, end))
    if not ranges:
        return [], 0

    fields = []
    for index, (start, end) in enumerate(ranges):
        fields.append(
            f'h{index}: contributionsCollection(from: "{start}T00:00:00Z", '
            f'to: "{end}T23:59:59Z") {{ contributionCalendar {{ totalContributions '
            'weeks { contributionDays { date contributionCount } } } }'
        )
    query = "query History($login: String!) { user(login: $login) { " + " ".join(fields) + " } }"
    history = request_graphql(query, {"login": USERNAME})["data"]["user"]
    days = {}
    total = 0
    for index, (start, end) in enumerate(ranges):
        calendar = history[f"h{index}"]["contributionCalendar"]
        total += int(calendar["totalContributions"])
        for day, count in calendar_days(calendar).items():
            if start <= day <= end and count > 0:
                days[day] = count
    if sum(days.values()) != total:
        raise RuntimeError("GitHub history days do not match the lifetime contribution total")
    return [{"date": day, "count": days[day]} for day in sorted(days)], total


def fetch_contributions(today: date) -> tuple:
    # The default collection matches the profile's "in the last year" total.
    response = request_graphql(GRAPHQL_QUERY, {"login": USERNAME})
    try:
        user_data = response["data"]["user"]
        collection = user_data["contributionsCollection"]
        calendar = collection["contributionCalendar"]
    except (KeyError, TypeError) as exc:
        raise RuntimeError("GitHub returned no contribution calendar for this user") from exc

    by_date = calendar_days(calendar)
    if not by_date:
        raise RuntimeError("GitHub returned an empty contribution calendar")
    # GitHub can already show tomorrow's profile date while the runner is
    # still on the previous UTC day (especially at New Year).
    today = max([today, *(day for day, count in by_date.items()
                          if count > 0 and today < day <= today + timedelta(days=1))])
    profile_start = datetime.fromisoformat(collection["startedAt"].replace("Z", "+00:00"))
    first_day = min(by_date)
    first_midnight = datetime.combine(first_day, datetime.min.time(), timezone.utc)
    # GitHub's default total can include days before the first returned week.
    # Fetch that leading fragment rather than silently dropping its activity.
    if profile_start < first_midnight:
        leading_query = """
        query Leading($login: String!, $from: DateTime!, $to: DateTime!) {
          user(login: $login) {
            contributionsCollection(from: $from, to: $to) {
              contributionCalendar { totalContributions weeks { contributionDays { date contributionCount } } }
            }
          }
        }"""
        leading = request_graphql(leading_query, {
            "login": USERNAME,
            "from": profile_start.isoformat(),
            "to": (first_midnight - timedelta(seconds=1)).isoformat(),
        })["data"]["user"]["contributionsCollection"]["contributionCalendar"]
        by_date.update({day: count for day, count in calendar_days(leading).items() if day < first_day})

    active = [day for day, count in by_date.items() if count > 0 and day <= today]
    start = sunday_on_or_before(min([first_day, *active]))
    end = today + timedelta(days=(5 - today.weekday()) % DAY_COUNT)

    rows = []
    for offset in range((end - start).days + 1):
        day = start + timedelta(days=offset)
        rows.append(
            {
                "date": day,
                "count": by_date.get(day, 0),
                "week": offset // DAY_COUNT,
                "weekday": offset % DAY_COUNT,
            }
        )
    # Activity axes cover the GitHub profile window; the repository axis is the
    # current owned-repository inventory, not repositories created this year.
    metrics = {
        label: (
            int(user_data["repositories"]["totalCount"])
            if field == "ownedRepositoryCount"
            else int(collection[field])
        )
        for label, field in RADAR_METRICS
    }
    total = int(calendar["totalContributions"])
    if sum(row["count"] for row in rows) != total:
        raise RuntimeError("GitHub profile calendar days do not match its contribution total")
    history_rows, lifetime_total = fetch_history(collection["contributionYears"], today)
    first_contribution = history_rows[0]["date"] if history_rows else None
    return rows, start, end, profile_start.date(), today, total, metrics, history_rows, lifetime_total, first_contribution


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


def legend_voxel_stack(cx: int, base_y: int, blocks: int) -> str:
    half_width = 7
    half_depth = 3
    block_height = 5
    top_y = base_y - blocks * block_height
    parts = ['<g stroke="#31532e" stroke-width="0.65" shape-rendering="crispEdges">']
    for layer in range(blocks):
        y = top_y + layer * block_height
        material = "grass-side" if layer == 0 else "dirt" if layer == 1 else "stone"
        left = [
            (cx - half_width, y),
            (cx, y + half_depth),
            (cx, y + half_depth + block_height),
            (cx - half_width, y + block_height),
        ]
        right = [
            (cx, y + half_depth),
            (cx + half_width, y),
            (cx + half_width, y + block_height),
            (cx, y + half_depth + block_height),
        ]
        parts.append(f'<polygon points="{polygon(left)}" fill="url(#{material})"/>')
        parts.append(f'<polygon points="{polygon(right)}" fill="url(#{material})"/>')
    cap = [
        (cx, top_y - half_depth),
        (cx + half_width, top_y),
        (cx, top_y + half_depth),
        (cx - half_width, top_y),
    ]
    parts.append(f'<polygon points="{polygon(cap)}" fill="url(#grass-top)"/>')
    parts.append('</g>')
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


def month_labels(start: date, week_count: int) -> str:
    parts = []
    previous = None
    for week in range(week_count):
        week_date = start + timedelta(days=week * DAY_COUNT)
        # The profile window can begin with only a few days of its first month.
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


def render_svg(rows: list[dict], start: date, end: date, profile_start: date, today: date, total: int) -> str:
    week_count = len(rows) // DAY_COUNT
    texture_names = (
        "grass-top", "grass-side", "dirt", "stone", "leaves", "wood", "wood-top",
        "ore-coal", "ore-iron", "ore-copper", "ore-gold", "ore-lapis", "ore-diamond",
    )
    patterns = "".join(pattern_markup(name) for name in texture_names)
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<svg xmlns="http://www.w3.org/2000/svg" width="1320" height="720" viewBox="0 0 1320 720" role="img" aria-labelledby="title description">',
        '<title id="title">Minecraft Overworld GitHub Contribution Map</title>',
        f'<desc id="description">A {week_count} week by 7 day isometric plains biome spanning {start.isoformat()} through {end.isoformat()}, with contribution data through {today.isoformat()}. GitHub reports {total} contributions for its profile window. Each voxel title contains its date and contribution count. Voxel height groups are 0, 1, 2 to 3, 4 to 7, 8 to 15, and 16 or more contributions per day. It uses original 16 by 16 pixel patterns and is not an official Minecraft product.</desc>',
        '<defs>',
        '<linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#79c9ef"/><stop offset="68%" stop-color="#c9edee"/><stop offset="100%" stop-color="#e9f5d1"/></linearGradient>',
        patterns,
        '</defs>',
        background_and_tree(),
        '<g font-family="monospace" shape-rendering="crispEdges">',
        '<text x="38" y="43" fill="#183b2c" font-size="24" font-weight="bold" letter-spacing="1">OVERWORLD</text>',
        f'<text x="40" y="65" fill="#315843" font-size="11" letter-spacing="1">{week_count} WEEKS · GITHUB PROFILE WINDOW</text>',
        f'<text x="1280" y="43" text-anchor="end" fill="#183b2c" font-size="16" font-weight="bold">{total:,} CONTRIBUTIONS</text>',
        f'<text x="1280" y="63" text-anchor="end" fill="#315843" font-size="10">{profile_start.isoformat()} — {today.isoformat()}</text>',
        month_labels(start, week_count),
        day_labels(),
        '</g>',
        '<g class="calendar" shape-rendering="crispEdges">',
    ]

    for row in sorted(rows, key=lambda item: (item["week"] + item["weekday"], item["week"])):
        parts.append(block_column(row))
    parts.append('</g>')

    legend_y = 704
    legend = ("0", "1", "2–3", "4–7", "8–15", "16+")
    parts.append('<g font-family="monospace" font-size="13" fill="#254b34">')
    parts.append(f'<text x="38" y="{legend_y}">BLOCK HEIGHT = CONTRIBUTIONS PER DAY</text>')
    for level, label in enumerate(legend, start=1):
        cursor = 350 + (level - 1) * 92
        parts.append(legend_voxel_stack(cursor, 696, level))
        parts.append(f'<text x="{cursor + 14}" y="{legend_y}">{label}</text>')
    parts.append(
        f'<text x="1280" y="{legend_y}" text-anchor="end">ONE COLUMN = ONE DAY · HOVER FOR DATE + COUNT</text>'
    )
    parts.append('</g></svg>')
    return "".join(parts)


def render_radar_svg(metrics: dict[str, int], start: date, today: date, total: int) -> str:
    width, height = 1120, 560
    center_x, center_y = 560, 300
    radius, label_radius = 148, 210
    max_value = max(metrics.values(), default=0)
    scale_power = max(2, math.ceil(math.log10(max(1, max_value))))
    log_max = math.log10(1 + (10 ** scale_power))
    angles = (-90, -18, 54, 126, 198)

    def point(angle: int, distance: float) -> tuple[float, float]:
        radians = math.radians(angle)
        return (center_x + math.cos(radians) * distance,
                center_y + math.sin(radians) * distance)

    def points_markup(points: list[tuple[float, float]]) -> str:
        return " ".join(f"{x:.1f},{y:.1f}" for x, y in points)

    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="radar-title radar-description">',
        '<title id="radar-title">GitHub activity and repository radar</title>',
        f'<desc id="radar-description">A five axis GitHub radar. Commits, issues, pull requests, and reviews are contribution counts for GitHub’s profile window from {start.isoformat()} through {today.isoformat()}. Repositories is the current count of repositories owned by the account. Exact values: ' + ", ".join(f"{label} {metrics[label]}" for label, _ in RADAR_METRICS) + f". Total profile contributions: {total}.</desc>",
        '<defs><linearGradient id="radar-sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#d7eff5"/><stop offset="100%" stop-color="#eef4d6"/></linearGradient></defs>',
        f'<rect width="{width}" height="{height}" rx="12" fill="url(#radar-sky)"/>',
        '<path d="M0 440 L140 410 L270 431 L420 397 L565 428 L730 400 L890 430 L1010 405 L1120 424 L1120 560 L0 560Z" fill="#8dcc70" opacity="0.34"/>',
        '<path d="M0 486 L175 456 L335 481 L493 450 L650 480 L830 454 L980 478 L1120 453 L1120 560 L0 560Z" fill="#5fa74d" opacity="0.26"/>',
        '<rect x="10" y="10" width="1100" height="540" rx="8" fill="none" stroke="#5b4431" stroke-width="5" shape-rendering="crispEdges"/>',
        '<rect x="17" y="17" width="1086" height="526" rx="5" fill="none" stroke="#f0d59b" stroke-width="2" shape-rendering="crispEdges"/>',
        '<g font-family="monospace" shape-rendering="crispEdges">',
        '<text x="40" y="48" fill="#183b2c" font-size="23" font-weight="bold" letter-spacing="1">PLAYER CONTRIBUTION RADAR</text>',
        '<text x="42" y="69" fill="#315843" font-size="11" letter-spacing="1">PROFILE YEAR ACTIVITY · OWNED REPOSITORIES · LOG SCALE</text>',
        f'<text x="1080" y="44" text-anchor="end" fill="#183b2c" font-size="13" font-weight="bold">{total:,} TOTAL CONTRIBUTIONS</text>',
        f'<text x="1080" y="64" text-anchor="end" fill="#315843" font-size="10">{start.isoformat()} — {today.isoformat()}</text>',
        '</g>',
    ]

    for exponent in range(1, scale_power + 1):
        tick = 10 ** exponent
        ring_radius = radius * math.log10(1 + tick) / log_max
        ring = [point(angle, ring_radius) for angle in angles]
        parts.append(
            f'<polygon points="{points_markup(ring)}" fill="none" stroke="#688365" '
            'stroke-width="1.5" stroke-dasharray="5 5" opacity="0.82"/>'
        )
        tick_label = f"{tick // 1000}K" if tick >= 1000 else str(tick)
        parts.append(
            f'<text x="{center_x + 10}" y="{center_y - ring_radius + 4:.1f}" '
            'font-family="monospace" font-size="10" fill="#486147">'
            f'{tick_label}</text>'
        )

    outer = [point(angle, radius) for angle in angles]
    for vertex in outer:
        parts.append(
            f'<line x1="{center_x}" y1="{center_y}" x2="{vertex[0]:.1f}" '
            f'y2="{vertex[1]:.1f}" stroke="#77916d" stroke-width="1.2" '
            'stroke-dasharray="4 5"/>'
        )

    data_points = []
    for (label, _), angle in zip(RADAR_METRICS, angles, strict=True):
        value = metrics[label]
        distance = radius * math.log10(1 + value) / log_max
        data_points.append(point(angle, distance))
    parts.append(
        f'<polygon points="{points_markup(data_points)}" fill="#62a84b" '
        'fill-opacity="0.48" stroke="#347c3f" stroke-width="5" '
        'stroke-linejoin="round"><title>Contribution values on a logarithmic scale</title></polygon>'
    )

    for (label, _), angle, (x, y) in zip(RADAR_METRICS, angles, outer, strict=True):
        value = metrics[label]
        label_x, label_y = point(angle, label_radius)
        cosine = math.cos(math.radians(angle))
        anchor = "middle" if abs(cosine) < 0.25 else "start" if cosine > 0 else "end"
        if angle == -90:
            label_y -= 6
        parts.append(
            f'<g font-family="monospace" text-anchor="{anchor}" fill="#183b2c">'
            f'<text x="{label_x:.1f}" y="{label_y - 4:.1f}" font-size="13" '
            f'font-weight="bold">{label}</text>'
            f'<text x="{label_x:.1f}" y="{label_y + 13:.1f}" font-size="12" '
            f'fill="#486147">{value:,}</text></g>'
        )
        if value > 0:
            parts.append(
                f'<rect x="{x - 5:.1f}" y="{y - 5:.1f}" width="10" height="10" '
                'fill="#f2cd5c" stroke="#285f34" stroke-width="2" '
                f'shape-rendering="crispEdges"><title>{label}: {value:,}</title></rect>'
            )

    parts.extend([
        '<text x="40" y="526" font-family="monospace" font-size="10" fill="#315843">REPOSITORIES = CURRENT OWNED COUNT · OTHER AXES = PROFILE YEAR ACTIVITY</text>',
        '</svg>',
    ])
    return "".join(parts)


def calculate_streaks(rows: list[dict], today: date) -> dict[str, date | int | None]:
    active_days = [
        row["date"] for row in rows
        if row["date"] <= today and row["count"] > 0
    ]

    current_count = 0
    current_start = None
    current_end = None
    if active_days and active_days[-1] >= today - timedelta(days=1):
        current_end = active_days[-1]
        current_start = current_end
        current_count = 1
        for day in reversed(active_days[:-1]):
            if day != current_start - timedelta(days=1):
                break
            current_start = day
            current_count += 1

    longest_count = 0
    longest_start = None
    longest_end = None
    run_start = None
    run_end = None
    run_count = 0
    for row in rows:
        day = row["date"]
        if day > today:
            break
        if row["count"] > 0:
            if run_end is not None and day == run_end + timedelta(days=1):
                run_end = day
                run_count += 1
            else:
                run_start = run_end = day
                run_count = 1
            if run_count >= longest_count:
                longest_count = run_count
                longest_start = run_start
                longest_end = run_end
        else:
            run_start = run_end = None
            run_count = 0

    return {
        "current_count": current_count,
        "current_start": current_start,
        "current_end": current_end,
        "longest_count": longest_count,
        "longest_start": longest_start,
        "longest_end": longest_end,
    }


def streak_date_label(start: date | None, end: date | None) -> str:
    if start is None or end is None:
        return "NO ACTIVE DAYS"

    def short(day: date) -> str:
        return f"{day.strftime('%b').upper()} {day.day}"

    if start == end:
        return f"{short(start)}, {start.year}"
    if start.year != end.year:
        return f"{short(start)} {start.year} — {short(end)} {end.year}"
    if start.month != end.month:
        return f"{short(start)} — {short(end)}, {end.year}"
    return f"{start.strftime('%b').upper()} {start.day} — {end.day}, {end.year}"


def render_streak_svg(rows: list[dict], first_date: date | None, today: date, total: int) -> str:
    streaks = calculate_streaks(rows, today)
    current_count = int(streaks["current_count"])
    longest_count = int(streaks["longest_count"])
    current_dates = streak_date_label(streaks["current_start"], streaks["current_end"])
    longest_dates = streak_date_label(streaks["longest_start"], streaks["longest_end"])
    window_dates = (f"{first_date.strftime('%b').upper()} {first_date.day}, {first_date.year} — PRESENT"
                    if first_date else "NO CONTRIBUTIONS YET")
    patterns = pattern_markup("grass-top") + pattern_markup("grass-side") + pattern_markup("dirt")

    panels = (
        (28, "TOTAL CONTRIBUTIONS", total, "CONTRIBUTIONS", window_dates, "#79b84b"),
        (394, "CURRENT STREAK", current_count, "CONSECUTIVE DAYS", current_dates, "#5acb4a"),
        (760, "LONGEST STREAK", longest_count, "CONSECUTIVE DAYS", longest_dates, "#f0ca51"),
    )
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<svg xmlns="http://www.w3.org/2000/svg" width="1120" height="380" viewBox="0 0 1120 380" role="img" aria-labelledby="streak-title streak-description">',
        '<title id="streak-title">Minecraft Overworld contribution streaks</title>',
        f'<desc id="streak-description">GitHub contribution history through {today.isoformat()}. All-time contributions: {total}. First contribution: {window_dates}. Current streak: {current_count} days, {current_dates}. Longest streak: {longest_count} days, {longest_dates}. The card uses an original Minecraft-inspired Overworld design.</desc>',
        '<defs>',
        '<linearGradient id="streak-sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#79c9ef"/><stop offset="68%" stop-color="#c9edee"/><stop offset="100%" stop-color="#e9f5d1"/></linearGradient>',
        patterns,
        '</defs>',
        '<rect width="1120" height="380" rx="12" fill="url(#streak-sky)"/>',
        '<path d="M0 270 L124 239 L245 266 L370 233 L514 263 L650 230 L784 264 L920 233 L1016 260 L1120 228 L1120 380 L0 380Z" fill="#8dcc70" opacity="0.46"/>',
        '<path d="M0 305 L145 275 L290 301 L440 271 L586 298 L735 270 L900 301 L1035 270 L1120 292 L1120 380 L0 380Z" fill="#5fa74d" opacity="0.35"/>',
        '<rect x="9" y="9" width="1102" height="362" rx="8" fill="none" stroke="#5b4431" stroke-width="7" shape-rendering="crispEdges"/>',
        '<rect x="17" y="17" width="1086" height="346" rx="5" fill="none" stroke="#f0d59b" stroke-width="2" shape-rendering="crispEdges"/>',
        '<g font-family="monospace" shape-rendering="crispEdges">',
        '<text x="40" y="51" fill="#183b2c" font-size="23" font-weight="bold" letter-spacing="1">OVERWORLD STREAK RECORD</text>',
        f'<text x="1080" y="49" text-anchor="end" fill="#315843" font-size="12" font-weight="bold">LIVE THROUGH {today.isoformat()}</text>',
        '<text x="42" y="70" fill="#315843" font-size="10" letter-spacing="1">ALL-TIME CONTRIBUTIONS &amp; STREAKS</text>',
        '</g>',
    ]

    for x, label, value, unit, dates, accent in panels:
        current_streak_detail = label == "CURRENT STREAK"
        ornament = (
            f'<circle cx="{x + 166}" cy="201" r="43" fill="none" stroke="#59cc4d" stroke-width="7"/>'
            f'<path d="M {x + 160} 156 L {x + 160} 148 L {x + 164} 151 L {x + 166} 143 '
            f'L {x + 172} 152 L {x + 172} 157 L {x + 168} 161 L {x + 162} 161 Z" '
            'fill="#ffd84a" stroke="#31532e" stroke-width="1.5" shape-rendering="crispEdges"/>'
            if current_streak_detail else
            f'<rect x="{x + 146}" y="150" width="40" height="6" fill="{accent}" shape-rendering="crispEdges"/>'
        )
        unit_y = 262 if current_streak_detail else 242
        dates_y = 288 if current_streak_detail else 280
        parts.extend([
            f'<g aria-label="{html.escape(label)}: {value:,}; {html.escape(dates)}">',
            f'<rect x="{x}" y="91" width="332" height="236" fill="#e9f3d7" fill-opacity="0.96" stroke="#5b4431" stroke-width="5" shape-rendering="crispEdges"/>',
            f'<rect x="{x + 5}" y="96" width="322" height="7" fill="url(#grass-top)" shape-rendering="crispEdges"/>',
            f'<rect x="{x + 5}" y="310" width="322" height="12" fill="url(#dirt)" shape-rendering="crispEdges"/>',
            f'<path d="M {x + 6} 112 H {x + 326}" stroke="#98bd77" stroke-width="2"/>',
            f'<text x="{x + 166}" y="135" text-anchor="middle" font-family="monospace" font-size="14" font-weight="bold" letter-spacing="1" fill="#28553a">{label}</text>',
            ornament,
            f'<text x="{x + 166}" y="216" text-anchor="middle" font-family="monospace" font-size="56" font-weight="bold" fill="#173d2d">{value:,}</text>',
            f'<text x="{x + 166}" y="{unit_y}" text-anchor="middle" font-family="monospace" font-size="11" font-weight="bold" letter-spacing="1" fill="#527349">{unit}</text>',
            f'<text x="{x + 166}" y="{dates_y}" text-anchor="middle" font-family="monospace" font-size="12" font-weight="bold" fill="#294d36">{dates}</text>',
            '</g>',
        ])

    parts.append('</svg>')
    return "".join(parts)


def update_readme_cache_keys(map_svg: str, radar_svg: str, streak_svg: str) -> tuple[str, str, str]:
    content = README_PATH.read_text(encoding="utf-8")
    map_digest = hashlib.sha256(map_svg.encode("utf-8")).hexdigest()[:12]
    radar_digest = hashlib.sha256(radar_svg.encode("utf-8")).hexdigest()[:12]
    streak_digest = hashlib.sha256(streak_svg.encode("utf-8")).hexdigest()[:12]
    updated, map_replacements = MAP_SOURCE_PATTERN.subn(
        f"./img/contribution-map.svg?rev={map_digest}", content, count=1
    )
    updated, radar_replacements = RADAR_SOURCE_PATTERN.subn(
        f"./img/contribution-radar.svg?rev={radar_digest}", updated, count=1
    )
    updated, streak_replacements = STREAK_SOURCE_PATTERN.subn(
        f"./img/contribution-streak.svg?rev={streak_digest}", updated, count=1
    )
    if map_replacements != 1 or radar_replacements != 1 or streak_replacements != 1:
        raise RuntimeError("Could not find the existing map, radar, or streak image source in README.md")
    README_PATH.write_text(updated, encoding="utf-8")
    return map_digest, radar_digest, streak_digest


def main() -> int:
    today = datetime.now(timezone.utc).date()
    rows, start, end, profile_start, today, total, metrics, history, lifetime_total, first_date = fetch_contributions(today)
    svg = render_svg(rows, start, end, profile_start, today, total)
    radar_svg = render_radar_svg(metrics, profile_start, today, total)
    streak_svg = render_streak_svg(history, first_date, today, lifetime_total)
    SVG_PATH.parent.mkdir(parents=True, exist_ok=True)
    SVG_PATH.write_text(svg, encoding="utf-8")
    RADAR_PATH.write_text(radar_svg, encoding="utf-8")
    STREAK_PATH.write_text(streak_svg, encoding="utf-8")
    map_digest, radar_digest, streak_digest = update_readme_cache_keys(svg, radar_svg, streak_svg)
    print(
        f"Generated {SVG_PATH} for {USERNAME}: {total} contributions, "
        f"{start.isoformat()} through {end.isoformat()}, data through {today.isoformat()}, cache key {map_digest}."
    )
    print(f"Generated {RADAR_PATH} with contribution metrics {metrics}, cache key {radar_digest}.")
    streaks = calculate_streaks(history, today)
    current_dates = streak_date_label(streaks["current_start"], streaks["current_end"])
    longest_dates = streak_date_label(streaks["longest_start"], streaks["longest_end"])
    print(
        f"Generated {STREAK_PATH}: current streak {streaks['current_count']} days ({current_dates}), "
        f"longest streak {streaks['longest_count']} days ({longest_dates}), cache key {streak_digest}."
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Contribution visuals generation failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
