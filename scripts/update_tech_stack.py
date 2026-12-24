#!/usr/bin/env python3
"""Build an evidence-based Overworld tech inventory from GitHub repositories."""

from __future__ import annotations

import hashlib
import html
import json
import os
import re
import sys
import tomllib
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from urllib.parse import quote

USERNAME = os.environ.get("GITHUB_USERNAME", "tejaskhare360-sketch")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
README_PATH = Path("README.md")
SVG_PATH = Path("img/tech-stack.svg")

START_MARKER = "<!-- TECH-STACK:START -->"
END_MARKER = "<!-- TECH-STACK:END -->"

LANG_TO_ICON = {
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

# These entries are matched to declared package names, not searched as loose
# text. This keeps README labels tied to dependencies actually present in a repo.
DEPENDENCY_TO_ICON = {
    "@angular/core": "angular",
    "angular": "angular",
    "react": "react",
    "react-dom": "react",
    "react-native": "react",
    "@vitejs/plugin-react": "vite",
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
    "@firebase/app": "firebase",
    "prisma": "prisma",
    "@prisma/client": "prisma",
    "mongoose": "mongodb",
    "mongodb": "mongodb",
    "pg": "postgres",
    "postgres": "postgres",
    "psycopg2": "postgres",
    "psycopg2-binary": "postgres",
    "asyncpg": "postgres",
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
    "opencv-python-headless": "opencv",
    "actix-web": "actix",
    "bevy": "bevy",
    "spring-boot-starter": "spring",
    "spring-boot-starter-web": "spring",
    "org.springframework.boot": "spring",
    "rails": "rails",
    "laravel/framework": "laravel",
    "symfony/framework-bundle": "symfony",
    "flutter": "flutter",
    "com.google.firebase:firebase-bom": "firebase",
    "com.google.gms:google-services": "firebase",
    "com.android.application": "android",
    "com.android.tools.build:gradle": "android",
}

DISPLAY_NAMES = {
    "py": "Python", "js": "JavaScript", "ts": "TypeScript", "kotlin": "Kotlin",
    "java": "Java", "c": "C", "cpp": "C++", "cs": "C#", "go": "Go",
    "rust": "Rust", "html": "HTML", "css": "CSS", "sass": "Sass",
    "dart": "Dart", "swift": "Swift", "php": "PHP", "ruby": "Ruby",
    "bash": "Shell", "powershell": "PowerShell", "docker": "Docker",
    "vue": "Vue", "svelte": "Svelte", "r": "R", "lua": "Lua",
    "cmake": "CMake", "solidity": "Solidity", "elixir": "Elixir",
    "haskell": "Haskell", "scala": "Scala", "matlab": "MATLAB",
    "clojure": "Clojure", "perl": "Perl", "fortran": "Fortran", "nix": "Nix",
    "zig": "Zig", "dotnet": ".NET", "angular": "Angular", "react": "React",
    "nextjs": "Next.js", "nuxtjs": "Nuxt", "astro": "Astro", "express": "Express",
    "nestjs": "NestJS", "tailwind": "Tailwind CSS", "vite": "Vite",
    "firebase": "Firebase", "prisma": "Prisma", "mongodb": "MongoDB",
    "postgres": "PostgreSQL", "mysql": "MySQL", "sequelize": "Sequelize",
    "bootstrap": "Bootstrap", "graphql": "GraphQL", "apollo": "Apollo",
    "redux": "Redux", "jest": "Jest", "vitest": "Vitest", "electron": "Electron",
    "tauri": "Tauri", "threejs": "Three.js", "p5js": "p5.js", "django": "Django",
    "flask": "Flask", "fastapi": "FastAPI", "pytorch": "PyTorch",
    "tensorflow": "TensorFlow", "sklearn": "scikit-learn", "opencv": "OpenCV",
    "actix": "Actix", "bevy": "Bevy", "spring": "Spring", "rails": "Rails",
    "laravel": "Laravel", "symfony": "Symfony", "flutter": "Flutter",
    "android": "Android", "nodejs": "Node.js", "arduino": "Arduino",
}

MANIFEST_NAMES = {
    "package.json", "requirements.txt", "pyproject.toml", "pipfile",
    "cargo.toml", "go.mod", "pom.xml", "build.gradle", "build.gradle.kts",
    "composer.json", "gemfile", "pubspec.yaml", "dockerfile",
    "docker-compose.yml", "docker-compose.yaml", "compose.yaml",
}

DEPENDENCY_TABLES = {
    "dependencies", "dev-dependencies", "dev_dependencies", "devdependencies",
    "optional-dependencies", "optional_dependencies", "optionaldependencies",
    "peer-dependencies", "peer_dependencies", "peerdependencies",
    "build-dependencies", "build_dependencies", "builddependencies",
    "require", "require-dev", "require_dev", "packages", "dev-packages",
}

BLOCK_COLORS = (
    "#54d6d2", "#6eae3e", "#416fc0", "#f4cb4f", "#d75b5b", "#c48be8",
    "#d17b48", "#a2fff2", "#a98770", "#89bd53",
)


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


def package_name(value: str) -> str | None:
    match = re.match(r"\s*([A-Za-z0-9_.@/-]+)", value)
    return match.group(1).strip().lower() if match else None


def add_dependency_icon(name: str, icons: set[str]) -> None:
    normalized = name.strip().lower().replace("_", "-")
    if not normalized or normalized == "python":
        return
    icon = DEPENDENCY_TO_ICON.get(normalized)
    if icon:
        icons.add(icon)
        return
    if ":" in normalized:
        for candidate in (normalized.rsplit(":", 1)[-1], normalized.split(":", 1)[0]):
            icon = DEPENDENCY_TO_ICON.get(candidate)
            if icon:
                icons.add(icon)


def collect_toml_dependencies(value, icons: set[str]) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            if key.lower() in DEPENDENCY_TABLES:
                if isinstance(child, dict):
                    for dependency in child:
                        add_dependency_icon(dependency, icons)
                elif isinstance(child, list):
                    for item in child:
                        if isinstance(item, str):
                            name = package_name(item)
                            if name:
                                add_dependency_icon(name, icons)
            collect_toml_dependencies(child, icons)
    elif isinstance(value, list):
        for item in value:
            collect_toml_dependencies(item, icons)


def manifest_icons(path: str, content: str) -> set[str]:
    name = path.rsplit("/", 1)[-1].lower()
    icons: set[str] = set()
    if name == "package.json":
        try:
            data = json.loads(content)
        except json.JSONDecodeError:
            return icons
        for section in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
            for dependency in data.get(section, {}):
                add_dependency_icon(dependency, icons)
        if data.get("dependencies") or data.get("devDependencies"):
            icons.add("nodejs")
        return icons

    if name == "composer.json":
        try:
            data = json.loads(content)
        except json.JSONDecodeError:
            return icons
        for section in ("require", "require-dev"):
            for dependency in data.get(section, {}):
                add_dependency_icon(dependency, icons)
        return icons

    if name == "requirements.txt" or (name.startswith("requirements") and name.endswith(".txt")):
        for line in content.splitlines():
            stripped = line.split("#", 1)[0].strip()
            if stripped and not stripped.startswith(("-", ".")):
                dep = package_name(stripped)
                if dep:
                    add_dependency_icon(dep, icons)
        return icons

    if name in {"pyproject.toml", "pipfile", "cargo.toml"}:
        try:
            data = tomllib.loads(content)
        except tomllib.TOMLDecodeError:
            return icons
        collect_toml_dependencies(data, icons)
        return icons

    if name == "pom.xml":
        try:
            root = ET.fromstring(content)
        except ET.ParseError:
            return icons
        for dependency in root.iter():
            if dependency.tag.rsplit("}", 1)[-1] == "dependency":
                fields = {
                    node.tag.rsplit("}", 1)[-1]: (node.text or "").strip()
                    for node in dependency
                }
                if fields.get("groupId") and fields.get("artifactId"):
                    add_dependency_icon(f"{fields['groupId']}:{fields['artifactId']}", icons)
        return icons

    if name in {"build.gradle", "build.gradle.kts"}:
        for coordinate in re.findall(r"['\"]([A-Za-z0-9_.-]+:[A-Za-z0-9_.-]+(?::[^'\"]+)?)['\"]", content):
            add_dependency_icon(coordinate, icons)
        return icons

    if name == "go.mod":
        for module in re.findall(r"^\s*([A-Za-z0-9./_-]+)\s+v[0-9][^\s]*", content, re.MULTILINE):
            add_dependency_icon(module, icons)
        return icons

    if name == "gemfile":
        for dependency in re.findall(r"^\s*gem\s+['\"]([^'\"]+)", content, re.MULTILINE):
            add_dependency_icon(dependency, icons)
        return icons

    if name == "pubspec.yaml":
        in_dependencies = False
        for line in content.splitlines():
            if not line[:1].isspace():
                in_dependencies = line.strip().rstrip(":") in {"dependencies", "dev_dependencies"}
                continue
            if in_dependencies:
                match = re.match(r"\s{2,}([A-Za-z0-9_-]+)\s*:", line)
                if match:
                    add_dependency_icon(match.group(1), icons)
        return icons

    if name.startswith("dockerfile") or name.startswith("docker-compose") or name == "compose.yaml":
        icons.add("docker")
    return icons


def fetch_manifest_icons(repo: dict) -> set[str]:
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

    paths = []
    icons = set()
    for entry in tree.get("tree", []):
        path = entry.get("path", "")
        name = path.rsplit("/", 1)[-1].lower()
        parts = path.lower().split("/")
        if any(part in {".git", "node_modules", "vendor", "target", "dist", "build"} for part in parts):
            continue
        if name.endswith(".ino"):
            icons.add("arduino")
        is_requirements = name.startswith("requirements") and name.endswith(".txt")
        is_dockerfile = name.startswith("dockerfile")
        if entry.get("type") == "blob" and (
            name in MANIFEST_NAMES or is_requirements or is_dockerfile
        ) and int(entry.get("size", 0)) <= 250_000:
            paths.append(path)
        if len(paths) >= 20:
            break

    branch = quote(default_branch, safe="/")
    for path in paths:
        raw_path = quote(path, safe="/")
        url = f"https://raw.githubusercontent.com/{full_name}/{branch}/{raw_path}"
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "readme-tech-stack-updater"})
            with urllib.request.urlopen(request, timeout=20) as response:
                content = response.read(250_001).decode("utf-8", errors="replace")
        except Exception as exc:
            print(f"Warning: skipping {full_name}/{path}: {exc}", file=sys.stderr)
            continue
        icons.update(manifest_icons(path, content))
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
    evidence: Counter[str] = Counter()
    for repo in iter_repositories():
        if repo.get("fork"):
            continue

        evidence.update(fetch_manifest_icons(repo))
        languages_url = repo.get("languages_url")
        if languages_url:
            try:
                languages = api_get(languages_url)
            except Exception as exc:
                print(f"Warning: skipping language data for {repo.get('name')}: {exc}", file=sys.stderr)
                languages = {}
            if isinstance(languages, dict):
                for language, byte_count in languages.items():
                    icon = LANG_TO_ICON.get(language)
                    if icon:
                        evidence[icon] += int(byte_count)

    return [icon for icon, _ in sorted(evidence.items(), key=lambda item: (-item[1], DISPLAY_NAMES.get(item[0], item[0]).lower()))]


def tech_svg(icons: list[str]) -> str:
    columns = 8
    rows = (len(icons) + columns - 1) // columns
    width = 1320
    height = 114 + rows * 64
    grid_x = 32
    grid_y = 79
    cell_width = 150
    cell_height = 54
    gap_x = 8
    gap_y = 10
    labels = [DISPLAY_NAMES.get(icon, icon.replace("-", " ").title()) for icon in icons]
    accessible = ", ".join(labels)
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="tech-title tech-description">',
        '<title id="tech-title">Minecraft Overworld technology inventory</title>',
        f'<desc id="tech-description">Technologies detected from the languages reported by GitHub and dependencies declared in the owner’s non-fork repositories: {html.escape(accessible)}.</desc>',
        '<defs>',
        '<linearGradient id="tech-sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#79c9ef"/><stop offset="68%" stop-color="#c9edee"/><stop offset="100%" stop-color="#e9f5d1"/></linearGradient>',
        '<pattern id="grass-top" patternUnits="userSpaceOnUse" width="16" height="16" shape-rendering="crispEdges"><rect width="16" height="16" fill="#6eae3e"/><rect x="1" y="2" width="4" height="3" fill="#84c94a"/><rect x="9" y="1" width="3" height="4" fill="#579334"/><rect x="6" y="9" width="3" height="3" fill="#477f2d"/><rect x="12" y="11" width="3" height="4" fill="#a0df5d"/></pattern>',
        '<pattern id="dirt" patternUnits="userSpaceOnUse" width="16" height="16" shape-rendering="crispEdges"><rect width="16" height="16" fill="#8b5732"/><rect x="2" y="3" width="3" height="2" fill="#a56a37"/><rect x="10" y="1" width="4" height="3" fill="#71472c"/><rect x="7" y="9" width="3" height="3" fill="#bd8044"/><rect x="12" y="12" width="2" height="3" fill="#57382a"/></pattern>',
        '<pattern id="stone" patternUnits="userSpaceOnUse" width="16" height="16" shape-rendering="crispEdges"><rect width="16" height="16" fill="#858d8d"/><rect x="2" y="3" width="4" height="2" fill="#9da2a0"/><rect x="10" y="1" width="3" height="3" fill="#70797a"/><rect x="7" y="10" width="4" height="3" fill="#b1b5ae"/></pattern>',
        '</defs>',
        f'<rect width="{width}" height="{height}" rx="12" fill="url(#tech-sky)"/>',
        f'<path d="M0 {height - 104} L142 {height - 132} L275 {height - 106} L410 {height - 139} L550 {height - 109} L680 {height - 136} L830 {height - 104} L978 {height - 137} L1127 {height - 107} L1320 {height - 140} L1320 {height} L0 {height}Z" fill="#8dcc70" opacity="0.44"/>',
        f'<path d="M0 {height - 68} L162 {height - 96} L326 {height - 69} L477 {height - 100} L642 {height - 68} L810 {height - 96} L971 {height - 70} L1130 {height - 99} L1320 {height - 72} L1320 {height} L0 {height}Z" fill="#5fa74d" opacity="0.3"/>',
        f'<rect x="8" y="8" width="1304" height="{height - 16}" rx="8" fill="none" stroke="#5b4431" stroke-width="7" shape-rendering="crispEdges"/>',
        f'<rect x="16" y="16" width="1288" height="{height - 32}" rx="5" fill="none" stroke="#f0d59b" stroke-width="2" shape-rendering="crispEdges"/>',
        '<text x="36" y="47" font-family="monospace" font-size="23" font-weight="bold" letter-spacing="1" fill="#183b2c">CRAFTED FROM REPOSITORY CODE</text>',
        '<text x="38" y="66" font-family="monospace" font-size="10" font-weight="bold" letter-spacing="1" fill="#315843">DETECTED FROM REPOSITORY LANGUAGES + MANIFESTS</text>',
        '<text x="1280" y="45" text-anchor="end" font-family="monospace" font-size="12" font-weight="bold" fill="#315843">AUTO-UPDATED</text>',
    ]

    for index, (icon, label) in enumerate(zip(icons, labels, strict=True)):
        column = index % columns
        row = index // columns
        x = grid_x + column * (cell_width + gap_x)
        y = grid_y + row * (cell_height + gap_y)
        accent = BLOCK_COLORS[index % len(BLOCK_COLORS)]
        font_size = 12 if len(label) > 12 else 14
        cube_x = x + 11
        cube_y = y + 12
        parts.extend([
            f'<g aria-label="{html.escape(label)}"><title>{html.escape(label)}</title>',
            f'<rect x="{x}" y="{y}" width="{cell_width}" height="{cell_height}" fill="#e9f3d7" fill-opacity="0.96" stroke="#5b4431" stroke-width="3" shape-rendering="crispEdges"/>',
            f'<rect x="{x + 3}" y="{y + 3}" width="{cell_width - 6}" height="4" fill="url(#grass-top)" shape-rendering="crispEdges"/>',
            f'<polygon points="{cube_x + 12},{cube_y} {cube_x + 24},{cube_y + 6} {cube_x + 12},{cube_y + 12} {cube_x},{cube_y + 6}" fill="{accent}" stroke="#31532e" stroke-width="1" shape-rendering="crispEdges"/>',
            f'<polygon points="{cube_x},{cube_y + 6} {cube_x + 12},{cube_y + 12} {cube_x + 12},{cube_y + 26} {cube_x},{cube_y + 20}" fill="url(#dirt)" stroke="#30482d" stroke-width="1" shape-rendering="crispEdges"/>',
            f'<polygon points="{cube_x + 12},{cube_y + 12} {cube_x + 24},{cube_y + 6} {cube_x + 24},{cube_y + 20} {cube_x + 12},{cube_y + 26}" fill="url(#stone)" stroke="#263b2a" stroke-width="1" shape-rendering="crispEdges"/>',
            f'<text x="{x + 43}" y="{y + 34}" font-family="monospace" font-size="{font_size}" font-weight="bold" fill="#183b2c">{html.escape(label)}</text>',
            '</g>',
        ])

    parts.append('</svg>')
    return "".join(parts)


def build_block(icons: list[str], digest: str) -> str:
    labels = [DISPLAY_NAMES.get(icon, icon.replace("-", " ").title()) for icon in icons]
    alt = html.escape("Tech Stack: " + ", ".join(labels), quote=True)
    return (
        f"{START_MARKER}\n"
        '<p align="left">\n'
        f'  <img src="./img/tech-stack.svg?rev={digest}" alt="{alt}" width="100%">\n'
        "</p>\n"
        f"{END_MARKER}"
    )


def main() -> int:
    if not README_PATH.exists():
        print("README.md not found", file=sys.stderr)
        return 1

    icons = fetch_sorted_icons()
    if not icons:
        raise RuntimeError("No languages or declared dependencies were detected; keeping the existing tech stack")
    print(f"Detected technologies: {', '.join(DISPLAY_NAMES.get(icon, icon) for icon in icons)}")

    svg = tech_svg(icons)
    digest = hashlib.sha256(svg.encode("utf-8")).hexdigest()[:12]
    SVG_PATH.parent.mkdir(parents=True, exist_ok=True)
    SVG_PATH.write_text(svg, encoding="utf-8")

    content = README_PATH.read_text(encoding="utf-8")
    pattern = re.compile(
        re.escape(START_MARKER) + r".*?" + re.escape(END_MARKER),
        re.DOTALL,
    )
    if not pattern.search(content):
        print("Tech stack markers not found in README.md", file=sys.stderr)
        return 1

    updated = pattern.sub(build_block(icons, digest), content)
    if updated == content:
        print("README.md tech stack is already current.")
        return 0

    README_PATH.write_text(updated, encoding="utf-8")
    print(f"Updated README.md tech inventory with {len(icons)} detected technologies.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
