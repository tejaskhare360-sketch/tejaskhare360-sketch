#!/usr/bin/env python3
"""Auto-update the Tech Stack icon strip in README.md from GitHub repo languages."""

import json
import os
import re
import sys
import urllib.request
from collections import Counter
from pathlib import Path

USERNAME = os.environ.get("GITHUB_USERNAME", "tejaskhare360-sketch")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
README_PATH = Path("README.md")

START_MARKER = "<!-- TECH-STACK:START -->"
END_MARKER = "<!-- TECH-STACK:END -->"

# Map GitHub language names -> valid skillicons.dev IDs
LANG_TO_SKILLICON = {
    "Python": "python",
    "Jupyter Notebook": "python",
    "JavaScript": "js",
    "TypeScript": "ts",
    "Kotlin": "kotlin",
    "Java": "java",
    "C": "c",
    "C++": "cpp",
    "C#": "cs",
    "Go": "go",
    "Rust": "rust",
    "HTML": "html",
    "CSS": "css",
    "SCSS": "sass",
    "Sass": "sass",
    "Dart": "dart",
    "Swift": "swift",
    "PHP": "php",
    "Ruby": "ruby",
    "Shell": "bash",
    "Dockerfile": "docker",
    "Vue": "vue",
    "Svelte": "svelte",
    "R": "r",
    "Lua": "lua",
    "Arduino": "arduino",
    "SQL": "mysql",
    "CMake": "cmake",
    "Solidity": "solidity",
    "Elixir": "elixir",
    "Haskell": "haskell",
    "Scala": "scala",
    "MATLAB": "matlab",
}

# Core tools not detected via GitHub repo language bytes
ALWAYS_INCLUDE_TOOLS = ["git", "github", "arduino", "vscode"]


def api_get(url: str):
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "readme-tech-stack-updater",
    }
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_sorted_icons() -> list[str]:
    repos = api_get(f"https://api.github.com/users/{USERNAME}/repos?per_page=100&sort=updated")
    byte_totals: Counter[str] = Counter()

    for repo in repos:
        if repo.get("fork"):
            continue
        langs_url = repo.get("languages_url")
        if langs_url:
            try:
                langs = api_get(langs_url)
                for lang, count in langs.items():
                    icon = LANG_TO_SKILLICON.get(lang)
                    if icon:
                        byte_totals[icon] += int(count)
            except Exception as exc:
                print(f"Warning: skipping languages for {repo.get('name')}: {exc}", file=sys.stderr)
        elif repo.get("language"):
            icon = LANG_TO_SKILLICON.get(repo["language"])
            if icon:
                byte_totals[icon] += 1

    icons = [icon for icon, _ in byte_totals.most_common()]
    for tool in ALWAYS_INCLUDE_TOOLS:
        if tool not in icons:
            icons.append(tool)
    return icons


def build_block(icons: list[str]) -> str:
    joined = ",".join(icons)
    alt = ", ".join(icon.upper() if len(icon) <= 2 else icon.capitalize() for icon in icons)
    return (
        f"{START_MARKER}\n"
        f'<p align="left">\n'
        f"  <picture>\n"
        f'    <source media="(prefers-color-scheme: dark)" srcset="https://skillicons.dev/icons?i={joined}&theme=dark">\n'
        f'    <source media="(prefers-color-scheme: light)" srcset="https://skillicons.dev/icons?i={joined}&theme=light">\n'
        f'    <img src="https://skillicons.dev/icons?i={joined}&theme=light" alt="Tech Stack: {alt}">\n'
        f"  </picture>\n"
        f"</p>\n"
        f"{END_MARKER}"
    )


def main() -> int:
    if not README_PATH.exists():
        print("README.md not found", file=sys.stderr)
        return 1

    icons = fetch_sorted_icons()
    print(f"Detected icons: {', '.join(icons)}")

    content = README_PATH.read_text(encoding="utf-8")
    pattern = re.compile(
        re.escape(START_MARKER) + r".*?" + re.escape(END_MARKER),
        re.DOTALL,
    )
    if not pattern.search(content):
        print("Tech stack markers not found in README.md", file=sys.stderr)
        return 1

    updated = pattern.sub(build_block(icons), content)
    if updated == content:
        print("README.md is already up to date.")
        return 0

    README_PATH.write_text(updated, encoding="utf-8")
    print("Updated README.md tech stack.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
