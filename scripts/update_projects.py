#!/usr/bin/env python3
"""Auto-update the Featured Projects section in README.md with CommitCraft repo cards."""

import json
import os
import re
import sys
import urllib.request
from pathlib import Path

USERNAME = os.environ.get("GITHUB_USERNAME", "tejaskhare360-sketch")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
README_PATH = Path("README.md")
MAX_REPOS = int(os.environ.get("MAX_REPOS", "4"))

START_MARKER = "<!-- PROJECTS:START -->"
END_MARKER = "<!-- PROJECTS:END -->"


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


def fetch_top_repos() -> list[dict]:
    repos = api_get(f"https://api.github.com/users/{USERNAME}/repos?per_page=100&sort=updated")
    eligible = [
        r for r in repos
        if not r.get("fork")
        and not r.get("archived")
        and r.get("name", "").lower() != USERNAME.lower()
    ]
    # Rank by stars (desc), then most recently pushed (desc)
    eligible.sort(
        key=lambda r: (r.get("stargazers_count", 0), r.get("pushed_at", "")),
        reverse=True,
    )
    return eligible[:MAX_REPOS]


def build_block(repos: list[dict]) -> str:
    lines = [START_MARKER, '<p align="center">']
    for i, repo in enumerate(repos):
        name = repo["name"]
        owner = repo["owner"]["login"]
        html_url = repo["html_url"]
        card_url = f"https://commit-craft.wjz-p.workers.dev/api/repo/{owner}/{name}.svg"
        lines.append(
            f'  <a href="{html_url}"><img src="{card_url}" alt="{name}" width="48%"></a>'
        )
        if i % 2 == 0 and i < len(repos) - 1:
            lines.append("  &nbsp;")
        elif i % 2 == 1 and i < len(repos) - 1:
            lines.append("  <br><br>")
    lines.append("</p>")
    lines.append(END_MARKER)
    return "\n".join(lines)


def main() -> int:
    if not README_PATH.exists():
        print("README.md not found", file=sys.stderr)
        return 1

    repos = fetch_top_repos()
    print(f"Selected projects: {', '.join(r['name'] for r in repos)}")

    content = README_PATH.read_text(encoding="utf-8")
    pattern = re.compile(
        re.escape(START_MARKER) + r".*?" + re.escape(END_MARKER),
        re.DOTALL,
    )
    if not pattern.search(content):
        print("Projects markers not found in README.md", file=sys.stderr)
        return 1

    updated = pattern.sub(build_block(repos), content)
    if updated == content:
        print("README.md projects are already up to date.")
        return 0

    README_PATH.write_text(updated, encoding="utf-8")
    print("Updated README.md featured projects.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
