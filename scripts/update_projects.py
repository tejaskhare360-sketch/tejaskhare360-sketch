#!/usr/bin/env python3
"""Refresh the featured repositories and render local Overworld SVG cards."""

from __future__ import annotations

import hashlib
import html
import json
import os
import re
import sys
import textwrap
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

USERNAME = os.environ.get("GITHUB_USERNAME", "tejaskhare360-sketch")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
README_PATH = Path("README.md")
CARD_DIR = Path("img/projects")
LATEST_QUEST_PATH = Path("img/latest-quest.svg")
MAX_REPOS = int(os.environ.get("MAX_REPOS", "4"))

START_MARKER = "<!-- PROJECTS:START -->"
END_MARKER = "<!-- PROJECTS:END -->"
QUEST_START_MARKER = "<!-- LATEST-QUEST:START -->"
QUEST_END_MARKER = "<!-- LATEST-QUEST:END -->"

LANGUAGE_COLORS = {
    "Bash": "#89e051",
    "C": "#555555",
    "C++": "#f34b7d",
    "CSS": "#563d7c",
    "HTML": "#e34c26",
    "JavaScript": "#f1e05a",
    "Kotlin": "#a97bff",
    "Python": "#3572a5",
    "Rust": "#dea584",
    "TypeScript": "#3178c6",
}


def api_get(url: str):
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "readme-projects-updater",
    }
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_eligible_repos() -> list[dict]:
    repos = api_get(f"https://api.github.com/users/{USERNAME}/repos?per_page=100&sort=updated")
    return [
        repo for repo in repos
        if not repo.get("fork")
        and not repo.get("archived")
        and repo.get("name", "").lower() != USERNAME.lower()
    ]


def fetch_top_repos(eligible: list[dict]) -> list[dict]:
    eligible.sort(
        key=lambda repo: (repo.get("stargazers_count", 0), repo.get("pushed_at", "")),
        reverse=True,
    )
    return eligible[:MAX_REPOS]


def latest_pushed_repo(repos: list[dict]) -> dict:
    pushed = [repo for repo in repos if repo.get("pushed_at")]
    if not pushed:
        raise RuntimeError("No public, non-fork repository has a push timestamp")
    return max(pushed, key=lambda repo: repo["pushed_at"])


def safe_slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def format_size(size_kb: int) -> str:
    if size_kb >= 1024:
        return f"{size_kb / 1024:.1f} MB"
    return f"{size_kb:,} KB"


def description_lines(description: str | None) -> list[str]:
    value = (description or "No description provided.").strip()
    wrapped = textwrap.wrap(value, width=80, break_long_words=True, break_on_hyphens=False)
    if not wrapped:
        return ["No description provided."]
    if len(wrapped) > 2:
        wrapped = wrapped[:2]
        if len(wrapped[-1]) > 3:
            wrapped[-1] = wrapped[-1][:-3].rstrip() + "..."
    return wrapped


def card_svg(repo: dict) -> str:
    owner = repo.get("owner", {}).get("login", USERNAME)
    name = repo["name"]
    description = description_lines(repo.get("description"))
    language = repo.get("language") or "Unspecified"
    language_color = LANGUAGE_COLORS.get(language, "#8dcc70")
    stars = int(repo.get("stargazers_count", 0))
    forks = int(repo.get("forks_count", 0))
    issues = int(repo.get("open_issues_count", 0))
    size = format_size(int(repo.get("size", 0)))
    star_word = "star" if stars == 1 else "stars"
    title = html.escape(f"{owner} / {name}")
    safe_description = [html.escape(line) for line in description]

    description_markup = "".join(
        f'<text x="26" y="{92 + index * 24}" font-family="monospace" font-size="14" font-weight="bold" fill="#315843">{line}</text>'
        for index, line in enumerate(safe_description)
    )

    return """<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="760" height="250" viewBox="0 0 760 250" role="img" aria-labelledby="project-title project-description">
  <title id="project-title">Minecraft Overworld project: {{TITLE}}</title>
  <desc id="project-description">{{DESCRIPTION}} · Primary language: {{LANGUAGE}} · {{STARS}} {{STAR_WORD}}, {{FORKS}} forks, {{ISSUES}} open issues · Repository size {{SIZE}}.</desc>
  <defs>
    <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#79c9ef"/><stop offset="68%" stop-color="#c9edee"/><stop offset="100%" stop-color="#e9f5d1"/></linearGradient>
    <pattern id="grass-top" patternUnits="userSpaceOnUse" width="16" height="16" shape-rendering="crispEdges">
      <rect width="16" height="16" fill="#6eae3e"/><rect x="1" y="2" width="4" height="3" fill="#84c94a"/><rect x="9" y="1" width="3" height="4" fill="#579334"/><rect x="6" y="9" width="3" height="3" fill="#477f2d"/><rect x="12" y="11" width="3" height="4" fill="#a0df5d"/>
    </pattern>
    <pattern id="dirt" patternUnits="userSpaceOnUse" width="16" height="16" shape-rendering="crispEdges">
      <rect width="16" height="16" fill="#8b5732"/><rect x="2" y="3" width="3" height="2" fill="#a56a37"/><rect x="10" y="1" width="4" height="3" fill="#71472c"/><rect x="7" y="9" width="3" height="3" fill="#bd8044"/><rect x="12" y="12" width="2" height="3" fill="#57382a"/>
    </pattern>
    <pattern id="stone" patternUnits="userSpaceOnUse" width="16" height="16" shape-rendering="crispEdges">
      <rect width="16" height="16" fill="#858d8d"/><rect x="2" y="3" width="4" height="2" fill="#9da2a0"/><rect x="10" y="1" width="3" height="3" fill="#70797a"/><rect x="7" y="10" width="4" height="3" fill="#b1b5ae"/>
    </pattern>
  </defs>
  <rect width="760" height="250" fill="url(#sky)"/>
  <g fill="#f4fcff" opacity="0.8" shape-rendering="crispEdges"><rect x="520" y="30" width="68" height="8"/><rect x="534" y="22" width="34" height="8"/><rect x="78" y="126" width="54" height="7"/><rect x="88" y="119" width="29" height="7"/></g>
  <path d="M0 159 L95 132 L185 155 L290 124 L384 151 L482 126 L576 151 L666 125 L760 146 L760 250 L0 250Z" fill="#8dcc70" opacity="0.48"/>
  <path d="M0 188 L110 162 L214 184 L320 154 L425 184 L532 157 L640 184 L706 164 L760 176 L760 250 L0 250Z" fill="#5fa74d" opacity="0.35"/>
  <rect x="8" y="8" width="744" height="234" fill="#e9f3d7" fill-opacity="0.88" stroke="#5b4431" stroke-width="8" shape-rendering="crispEdges"/>
  <rect x="16" y="16" width="728" height="218" fill="none" stroke="#f0d59b" stroke-width="2" shape-rendering="crispEdges"/>
  <g shape-rendering="crispEdges">
    <polygon points="26,38 44,29 62,38 44,47" fill="url(#grass-top)" stroke="#31532e" stroke-width="1.5"/>
    <polygon points="26,38 44,47 44,66 26,57" fill="url(#grass-top)" stroke="#30482d" stroke-width="1.5"/>
    <polygon points="44,47 62,38 62,57 44,66" fill="url(#dirt)" stroke="#263b2a" stroke-width="1.5"/>
  </g>
  <text x="76" y="49" font-family="monospace" font-size="19" font-weight="bold" fill="#183b2c">{{TITLE}}</text>
  <rect x="654" y="25" width="72" height="27" fill="#d8edc2" stroke="#31532e" stroke-width="3" shape-rendering="crispEdges"/>
  <text x="690" y="44" text-anchor="middle" font-family="monospace" font-size="12" font-weight="bold" fill="#28553a">PUBLIC</text>
  {{DESCRIPTION_MARKUP}}
  <path d="M22 145 H738" stroke="#7dac61" stroke-width="2" opacity="0.7"/>
  <rect x="20" y="166" width="720" height="62" fill="#17241e" stroke="#5b4431" stroke-width="4" shape-rendering="crispEdges"/>
  <rect x="24" y="170" width="712" height="6" fill="url(#grass-top)" shape-rendering="crispEdges"/>
  <rect x="24" y="222" width="712" height="4" fill="url(#dirt)" shape-rendering="crispEdges"/>
  <circle cx="39" cy="201" r="6" fill="{{LANGUAGE_COLOR}}" stroke="#152018" stroke-width="2"/>
  <text x="54" y="207" font-family="monospace" font-size="15" font-weight="bold" fill="#e9f3d7">{{LANGUAGE}}</text>
  <polygon points="243,189 247,197 256,198 249,204 251,213 243,208 235,213 237,204 230,198 239,197" fill="#f2cd5c" stroke="#a87c28" stroke-width="1.5" shape-rendering="crispEdges"/>
  <g fill="none" stroke="#8dcc70" stroke-width="3" shape-rendering="crispEdges"><path d="M367 193 V208 M367 199 L378 191 M367 201 L378 211"/><circle cx="367" cy="191" r="3" fill="#8dcc70"/><circle cx="367" cy="211" r="3" fill="#8dcc70"/><circle cx="379" cy="190" r="3" fill="#8dcc70"/><circle cx="379" cy="212" r="3" fill="#8dcc70"/></g>
  <path d="M495 191 h14 v18 h-14 z M492 195 h3 M509 195 h3 M492 205 h3 M509 205 h3" fill="#d85a56" stroke="#8d3432" stroke-width="1.5" shape-rendering="crispEdges"/>
  <polygon points="624,191 635,201 624,211 613,201" fill="#f2cd5c" stroke="#bd922d" stroke-width="1.5" shape-rendering="crispEdges"/>
  <polygon points="624,195 629,201 624,207 619,201" fill="#fff2a6" shape-rendering="crispEdges"/>
  <g font-family="monospace" fill="#f5f6df" font-weight="bold" font-size="16">
    <text x="263" y="207">{{STARS_VALUE}}</text><text x="390" y="207">{{FORKS_VALUE}}</text><text x="520" y="207">{{ISSUES_VALUE}}</text><text x="645" y="207">{{SIZE_VALUE}}</text>
  </g>
</svg>
""".replace("{{TITLE}}", title).replace(
        "{{DESCRIPTION}}", html.escape(repo.get("description") or "No description provided.")
    ).replace("{{LANGUAGE}}", html.escape(language)).replace(
        "{{DESCRIPTION_MARKUP}}", description_markup
    ).replace("{{LANGUAGE_COLOR}}", language_color).replace(
        "{{STARS}}", f"{stars:,}"
    ).replace("{{STAR_WORD}}", star_word).replace(
        "{{FORKS}}", f"{forks:,}"
    ).replace(
        "{{ISSUES}}", f"{issues:,}"
    ).replace("{{SIZE}}", html.escape(size)).replace(
        "{{STARS_VALUE}}", f"{stars:,}"
    ).replace("{{FORKS_VALUE}}", f"{forks:,}").replace(
        "{{ISSUES_VALUE}}", f"{issues:,}"
    ).replace("{{SIZE_VALUE}}", html.escape(size))


def render_cards(repos: list[dict]) -> dict[str, str]:
    CARD_DIR.mkdir(parents=True, exist_ok=True)
    digests = {}
    for repo in repos:
        slug = safe_slug(repo["name"])
        svg = card_svg(repo)
        (CARD_DIR / f"{slug}.svg").write_text(svg, encoding="utf-8")
        digests[slug] = hashlib.sha256(svg.encode("utf-8")).hexdigest()[:12]
    return digests


def latest_quest_svg(repo: dict) -> str:
    owner = repo.get("owner", {}).get("login", USERNAME)
    full_name = f"{owner} / {repo['name']}"
    display_name = textwrap.shorten(full_name, width=62, placeholder="…")
    description = description_lines(repo.get("description"))
    safe_description = "".join(
        f'<text x="42" y="{126 + index * 24}" font-family="monospace" font-size="15" fill="#315843">{html.escape(line)}</text>'
        for index, line in enumerate(description)
    )
    language = repo.get("language") or "Unspecified"
    language_color = LANGUAGE_COLORS.get(language, "#8dcc70")
    pushed_at = repo.get("pushed_at", "")
    pushed_date = "RECENT PUSH"
    if pushed_at:
        try:
            pushed_date = datetime.fromisoformat(pushed_at.replace("Z", "+00:00")).astimezone(timezone.utc).strftime("%Y-%m-%d")
        except ValueError:
            pass
    stars = int(repo.get("stargazers_count", 0))
    forks = int(repo.get("forks_count", 0))
    issues = int(repo.get("open_issues_count", 0))
    title = html.escape(full_name)
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="1120" height="270" viewBox="0 0 1120 270" role="img" aria-labelledby="quest-title quest-description">
  <title id="quest-title">Latest GitHub quest: {title}</title>
  <desc id="quest-description">The most recently pushed public repository is {title}. Primary language: {html.escape(language)}. Last pushed {pushed_date}. {stars} stars, {forks} forks, and {issues} open issues.</desc>
  <defs>
    <linearGradient id="quest-sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#79c9ef"/><stop offset="70%" stop-color="#c9edee"/><stop offset="100%" stop-color="#e9f5d1"/></linearGradient>
    <pattern id="quest-grass" patternUnits="userSpaceOnUse" width="16" height="16" shape-rendering="crispEdges"><rect width="16" height="16" fill="#6eae3e"/><rect x="1" y="2" width="4" height="3" fill="#84c94a"/><rect x="9" y="1" width="3" height="4" fill="#579334"/><rect x="6" y="9" width="3" height="3" fill="#477f2d"/><rect x="12" y="11" width="3" height="4" fill="#a0df5d"/></pattern>
    <pattern id="quest-dirt" patternUnits="userSpaceOnUse" width="16" height="16" shape-rendering="crispEdges"><rect width="16" height="16" fill="#8b5732"/><rect x="2" y="3" width="3" height="2" fill="#a56a37"/><rect x="10" y="1" width="4" height="3" fill="#71472c"/><rect x="7" y="9" width="3" height="3" fill="#bd8044"/></pattern>
  </defs>
  <rect width="1120" height="270" rx="10" fill="url(#quest-sky)"/>
  <path d="M0 185 L130 160 L260 182 L390 148 L520 180 L650 151 L790 183 L920 149 L1040 177 L1120 155 L1120 270 L0 270Z" fill="#8dcc70" opacity="0.42"/>
  <rect x="8" y="8" width="1104" height="254" rx="7" fill="#e9f3d7" fill-opacity="0.94" stroke="#5b4431" stroke-width="7" shape-rendering="crispEdges"/>
  <rect x="17" y="17" width="1086" height="236" rx="4" fill="none" stroke="#f0d59b" stroke-width="2" shape-rendering="crispEdges"/>
  <rect x="18" y="18" width="1084" height="9" fill="url(#quest-grass)" shape-rendering="crispEdges"/>
  <g shape-rendering="crispEdges"><polygon points="44,55 58,48 72,55 58,62" fill="url(#quest-grass)" stroke="#31532e"/><polygon points="44,55 58,62 58,78 44,71" fill="url(#quest-grass)" stroke="#30482d"/><polygon points="58,62 72,55 72,71 58,78" fill="url(#quest-dirt)" stroke="#263b2a"/></g>
  <g font-family="monospace" fill="#183b2c"><text x="88" y="66" font-size="20" font-weight="bold" letter-spacing="1">LATEST QUEST</text><text x="1075" y="64" text-anchor="end" font-size="13" font-weight="bold" fill="#315843">MOST RECENT PUSH · {pushed_date}</text></g>
  <text x="42" y="106" font-family="monospace" font-size="22" font-weight="bold" fill="#183b2c"><title>{title}</title>{html.escape(display_name)}</text>
  {safe_description}
  <rect x="28" y="176" width="1064" height="66" fill="#17241e" stroke="#5b4431" stroke-width="4" shape-rendering="crispEdges"/>
  <rect x="32" y="180" width="1056" height="6" fill="url(#quest-grass)" shape-rendering="crispEdges"/>
  <rect x="32" y="234" width="1056" height="4" fill="url(#quest-dirt)" shape-rendering="crispEdges"/>
  <circle cx="53" cy="211" r="7" fill="{language_color}" stroke="#e9f3d7" stroke-width="2"/>
  <g font-family="monospace" font-size="17" font-weight="bold" fill="#e9f3d7"><text x="72" y="217">{html.escape(language)}</text><text x="392" y="217">STARS {stars:,}</text><text x="605" y="217">FORKS {forks:,}</text><text x="820" y="217">OPEN ISSUES {issues:,}</text></g>
</svg>
'''


def render_latest_quest(repo: dict) -> str:
    svg = latest_quest_svg(repo)
    LATEST_QUEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    LATEST_QUEST_PATH.write_text(svg, encoding="utf-8")
    return hashlib.sha256(svg.encode("utf-8")).hexdigest()[:12]


def build_block(repos: list[dict], digests: dict[str, str]) -> str:
    lines = [START_MARKER, '<p align="center">']
    for index, repo in enumerate(repos):
        name = repo["name"]
        slug = safe_slug(name)
        owner = repo["owner"]["login"]
        html_url = repo["html_url"]
        card_url = f"./img/projects/{slug}.svg?rev={digests[slug]}"
        alt = html.escape(
            f"Minecraft Overworld project card for {name}: "
            f"{repo.get('language') or 'Unspecified'}; {repo.get('stargazers_count', 0)} stars; "
            f"{repo.get('forks_count', 0)} forks; {repo.get('open_issues_count', 0)} open issues."
        )
        lines.append(
            f'  <a href="{html.escape(html_url, quote=True)}"><img src="{card_url}" alt="{alt}" width="48%"></a>'
        )
        if index % 2 == 0 and index < len(repos) - 1:
            lines.append("  &nbsp;")
        elif index % 2 == 1 and index < len(repos) - 1:
            lines.append("  <br><br>")
    lines.append("</p>")
    lines.append(END_MARKER)
    return "\n".join(lines)


def build_latest_quest_block(repo: dict, digest: str) -> str:
    alt = html.escape(
        f"Latest quest, most recently pushed public repository: {repo['name']}; "
        f"{repo.get('language') or 'Unspecified'}; {repo.get('stargazers_count', 0)} stars; "
        f"{repo.get('forks_count', 0)} forks; {repo.get('open_issues_count', 0)} open issues."
    )
    return "\n".join([
        QUEST_START_MARKER,
        '<p align="center">',
        f'  <a href="{html.escape(repo["html_url"], quote=True)}"><img src="./img/latest-quest.svg?rev={digest}" alt="{alt}" width="100%"></a>',
        '</p>',
        QUEST_END_MARKER,
    ])


def main() -> int:
    if not README_PATH.exists():
        print("README.md not found", file=sys.stderr)
        return 1

    eligible = fetch_eligible_repos()
    if not eligible:
        print("No eligible public repositories were found", file=sys.stderr)
        return 1
    latest_repo = latest_pushed_repo(eligible)
    repos = fetch_top_repos(eligible.copy())
    print(f"Selected projects: {', '.join(repo['name'] for repo in repos)}")
    digests = render_cards(repos)
    quest_digest = render_latest_quest(latest_repo)

    content = README_PATH.read_text(encoding="utf-8")
    projects_pattern = re.compile(
        re.escape(START_MARKER) + r".*?" + re.escape(END_MARKER),
        re.DOTALL,
    )
    quest_pattern = re.compile(
        re.escape(QUEST_START_MARKER) + r".*?" + re.escape(QUEST_END_MARKER),
        re.DOTALL,
    )
    if not projects_pattern.search(content) or not quest_pattern.search(content):
        print("Projects markers not found in README.md", file=sys.stderr)
        return 1

    updated = projects_pattern.sub(build_block(repos, digests), content)
    updated = quest_pattern.sub(build_latest_quest_block(latest_repo, quest_digest), updated)
    if updated == content:
        print("README.md project cards are already current.")
        return 0

    README_PATH.write_text(updated, encoding="utf-8")
    print(f"Updated Overworld project cards and latest quest: {latest_repo['name']}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
