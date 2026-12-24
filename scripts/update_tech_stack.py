#!/usr/bin/env python3
"""Auto-update stack icons from languages and dependencies in public GitHub repos."""

import json
import os
import re
import sys
import urllib.request
from collections import Counter
from pathlib import Path
from urllib.parse import quote

USERNAME = os.environ.get("GITHUB_USERNAME", "tejaskhare360-sketch")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
README_PATH = Path("README.md")

START_MARKER = "<!-- TECH-STACK:START -->"
END_MARKER = "<!-- TECH-STACK:END -->"

# Map GitHub language names -> valid skillicons.dev IDs
LANG_TO_SKILLICON = {
    "Python": "py",
    "Jupyter Notebook": "py",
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
    "PowerShell": "powershell",
    "Dockerfile": "docker",
    "Vue": "vue",
    "Svelte": "svelte",
    "R": "r",
    "Lua": "lua",
    "Arduino": "arduino",
    "CMake": "cmake",
    "Solidity": "solidity",
    "Elixir": "elixir",
    "Haskell": "haskell",
    "Scala": "scala",
    "MATLAB": "matlab",
    "Clojure": "clojure",
    "Perl": "perl",
    "Fortran": "fortran",
    "Nix": "nix",
    "Zig": "zig",
    "F#": "dotnet",
    "Visual Basic": "dotnet",
}

# Keep the existing profile stack while adding languages found in new repositories.
BASELINE_ICONS = [
    "ts", "py", "js", "css", "cpp", "kotlin", "html", "c", "bash",
    "git", "github", "arduino", "vscode",
]

MANIFEST_NAMES = {
    "package.json", "requirements.txt", "pyproject.toml", "pipfile",
    "cargo.toml", "go.mod", "pom.xml", "build.gradle", "build.gradle.kts",
    "composer.json", "gemfile", "pubspec.yaml", "dockerfile",
    "docker-compose.yml", "docker-compose.yaml", "compose.yaml",
}

# Common dependencies/frameworks that can be inferred from tracked manifests.
DEPENDENCY_TO_ICON = {
    "@angular/core": "angular",
    "angular": "angular",
    "react": "react",
    "react-dom": "react",
    "react-native": "react",
    "next": "nextjs",
    "vue": "vue",
    "nuxt": "nuxtjs",
    "svelte": "svelte",
    "@sveltejs/kit": "svelte",
    "astro": "astro",
    "express": "express",
    "@nestjs/core": "nestjs",
    "tailwindcss": "tailwind",
    "vite": "vite",
    "firebase": "firebase",
    "firebase-admin": "firebase",
    "prisma": "prisma",
    "@prisma/client": "prisma",
    "mongoose": "mongodb",
    "mongodb": "mongodb",
    "pg": "postgres",
    "postgres": "postgres",
    "mysql": "mysql",
    "mysql2": "mysql",
    "sequelize": "sequelize",
    "bootstrap": "bootstrap",
    "sass": "sass",
    "graphql": "graphql",
    "@apollo/client": "apollo",
    "apollo-server": "apollo",
    "redux": "redux",
    "@reduxjs/toolkit": "redux",
    "jest": "jest",
    "vitest": "vitest",
    "electron": "electron",
    "tauri": "tauri",
    "three": "threejs",
    "p5": "p5js",
    "django": "django",
    "flask": "flask",
    "fastapi": "fastapi",
    "torch": "pytorch",
    "tensorflow": "tensorflow",
    "scikit-learn": "sklearn",
    "opencv-python": "opencv",
    "actix-web": "actix",
    "bevy": "bevy",
    "spring-boot-starter": "spring",
    "org.springframework.boot": "spring",
    "rails": "rails",
    "laravel/framework": "laravel",
    "symfony/framework-bundle": "symfony",
    "flutter": "flutter",
}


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


def fetch_manifest_icons(repo: dict) -> set[str]:
    """Infer common frameworks and tools from a few tracked project manifests."""
    full_name = repo.get("full_name")
    default_branch = repo.get("default_branch")
    if not full_name or not default_branch:
        return set()

    tree_url = (
        f"https://api.github.com/repos/{full_name}/git/trees/"
        f"{quote(default_branch, safe='/')}?recursive=1"
    )
    try:
        tree = api_get(tree_url)
    except Exception as exc:
        print(f"Warning: skipping manifests for {full_name}: {exc}", file=sys.stderr)
        return set()

    if not isinstance(tree, dict):
        return set()

    files = []
    for entry in tree.get("tree", []):
        path = entry.get("path", "")
        name = path.rsplit("/", 1)[-1].lower()
        parts = path.lower().split("/")
        if any(
            part in {".git", "node_modules", "vendor", "target", "dist", "build"}
            for part in parts
        ):
            continue
        is_requirements = name.startswith("requirements") and name.endswith(".txt")
        is_dockerfile = name.startswith("dockerfile")
        if entry.get("type") == "blob" and (
            name in MANIFEST_NAMES or is_requirements or is_dockerfile
        ):
            if int(entry.get("size", 0)) <= 250_000:
                files.append(path)
        if len(files) >= 8:
            break

    icons = set()
    branch = quote(default_branch, safe="/")
    for path in files:
        name = path.rsplit("/", 1)[-1].lower()
        raw_path = quote(path, safe="/")
        url = f"https://raw.githubusercontent.com/{full_name}/{branch}/{raw_path}"
        try:
            request = urllib.request.Request(
                url, headers={"User-Agent": "readme-tech-stack-updater"}
            )
            with urllib.request.urlopen(request, timeout=20) as response:
                content = response.read(250_001).decode("utf-8", errors="replace")
        except Exception as exc:
            print(f"Warning: skipping {full_name}/{path}: {exc}", file=sys.stderr)
            continue

        lowered = content.lower()
        for dependency, icon in DEPENDENCY_TO_ICON.items():
            if re.search(rf"(?<![a-z0-9]){re.escape(dependency)}(?![a-z0-9])", lowered):
                icons.add(icon)
        if name == "package.json":
            icons.add("nodejs")
        if name.startswith("dockerfile") or name.startswith("docker-compose") or name == "compose.yaml":
            icons.add("docker")

    return icons


def iter_repositories():
    page = 1
    while True:
        repos = api_get(
            f"https://api.github.com/users/{USERNAME}/repos"
            f"?per_page=100&sort=updated&page={page}"
        )
        if not isinstance(repos, list):
            raise ValueError("GitHub returned an unexpected repositories response")
        yield from repos
        if len(repos) < 100:
            break
        page += 1


def fetch_sorted_icons() -> list[str]:
    byte_totals: Counter[str] = Counter()

    for repo in iter_repositories():
        if repo.get("fork"):
            continue
        for icon in fetch_manifest_icons(repo):
            byte_totals[icon] += 1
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

    detected = [icon for icon, _ in byte_totals.most_common()]
    return list(dict.fromkeys([*detected, *BASELINE_ICONS]))


def build_block(icons: list[str]) -> str:
    joined = ",".join(icons)
    alt = ", ".join(icon.upper() if len(icon) <= 2 else icon.capitalize() for icon in icons)
    return (
        f"{START_MARKER}\n"
        f'<p align="left">\n'
        f'  <img src="https://skillicons.dev/icons?i={joined}&amp;theme=light" alt="Tech Stack: {alt}">\n'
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
