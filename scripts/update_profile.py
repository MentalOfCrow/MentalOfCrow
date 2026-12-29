"""Refresh the profile numbers: counters, language chart and README table.

GITHUB_TOKEN reads the public numbers. The private repository count needs
PROFILE_TOKEN; without it, the last value stored in assets/stats.json is kept.
"""

import json
import os
import re
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
USER = "MentalOfCrow"

SANS = "font-family=\"Inter, ui-sans-serif, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif\""
MONO = 'font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace"'
COLORS = {
    "TypeScript": "#3178c6", "Python": "#f7c948", "Go": "#00add8", "JavaScript": "#f1e05a",
    "Rust": "#ce6b45", "Ruby": "#cc342d", "Java": "#b07219", "Kotlin": "#a97bff", "PHP": "#7a86b8",
    "C#": "#2ea043", "C++": "#f34b7d", "C": "#8b949e", "Shell": "#89e051", "Dart": "#00b4ab",
    "HTML": "#e34c26", "CSS": "#663399", "Vue": "#41b883",
}


def graphql(query, token, **variables):
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        body = json.load(response)
    if body.get("errors"):
        raise RuntimeError(body["errors"])
    return body["data"]


def fetch_stats(token, profile_token, previous):
    repos = graphql(
        """query($user: String!) { user(login: $user) {
          all: repositories(ownerAffiliations: OWNER, privacy: PUBLIC) { totalCount }
          forks: repositories(ownerAffiliations: OWNER, privacy: PUBLIC, isFork: true) { totalCount }
        } }""",
        token, user=USER,
    )["user"]
    private = previous["private"]
    if profile_token:
        private = graphql(
            "{ viewer { repositories(ownerAffiliations: OWNER, privacy: PRIVATE) { totalCount } } }",
            profile_token,
        )["viewer"]["repositories"]["totalCount"]

    languages, projects, cursor = Counter(), set(), None
    while True:
        found = graphql(
            """query($q: String!, $after: String) {
              search(type: ISSUE, query: $q, first: 100, after: $after) {
                pageInfo { hasNextPage endCursor }
                nodes { ... on PullRequest { repository { nameWithOwner primaryLanguage { name } } } }
              } }""",
            token, q=f"author:{USER} is:pr is:merged is:public -user:{USER}", after=cursor,
        )["search"]
        for node in found["nodes"]:
            repo = node["repository"]
            projects.add(repo["nameWithOwner"])
            languages[(repo["primaryLanguage"] or {"name": "Other"})["name"]] += 1
        if not found["pageInfo"]["hasNextPage"]:
            break
        cursor = found["pageInfo"]["endCursor"]

    merged = sum(languages.values())
    if not merged:
        raise RuntimeError("The search returned no pull request, keeping the current numbers")
    return {
        "public": repos["all"]["totalCount"],
        "forks": repos["forks"]["totalCount"],
        "private": private,
        "merged": merged,
        "projects": len(projects),
        "languages": dict(sorted(languages.items(), key=lambda item: (-item[1], item[0]))),
    }


def svg(width, height, title, style, body, defs=""):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="t">
  <title id="t">{title}</title>
  <style>{style}
    @media (prefers-reduced-motion: reduce) {{ * {{ animation: none !important; }} }}
  </style>
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#050b16"/><stop offset="0.55" stop-color="#0b1730"/><stop offset="1" stop-color="#101a36"/></linearGradient>
    <linearGradient id="ac" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#38bdf8"/><stop offset="1" stop-color="#818cf8"/></linearGradient>
    <pattern id="grid" width="32" height="32" patternUnits="userSpaceOnUse"><path d="M32 0H0V32" fill="none" stroke="#93c5fd" stroke-opacity="0.055"/></pattern>{defs}
  </defs>
  <rect width="{width}" height="{height}" rx="24" fill="url(#bg)"/>
  <rect width="{width}" height="{height}" rx="24" fill="url(#grid)"/>
{body}</svg>
"""


def counter_svg(value, label):
    """One tile. Every digit is a strip that rolls down to its value."""
    row, col, digits = 64, 38, str(value)
    style, strips = "", ""
    for k, digit in enumerate(digits):
        stop = 10 + int(digit)
        style += (
            f"\n    .d{k} {{ transform: translateY(-{stop * row}px); animation: r{k} {1.4 + 0.25 * k:.2f}s cubic-bezier(.2,.8,.2,1) both; }}"
            f"\n    @keyframes r{k} {{ from {{ transform: translateY(0); }} }}"
        )
        strips += f'    <g class="d{k}">' + "".join(
            f'<text x="{col * k + col // 2}" y="{j * row + 53}">{j % 10}</text>' for j in range(stop + 1)
        ) + "</g>\n"
    body = (
        f'  <g transform="translate({125 - col * len(digits) / 2:g} 46)"><g clip-path="url(#win)" {MONO} font-size="60" font-weight="700" fill="#f8fafc" text-anchor="middle">\n'
        f"{strips}  </g></g>\n"
        '  <rect x="103" y="122" width="44" height="3" rx="1.5" fill="url(#ac)"/>\n'
        f'  <text x="125" y="154" {SANS} font-size="17" font-weight="600" letter-spacing="1.2" fill="#7dd3fc" text-anchor="middle">{label.upper()}</text>\n'
    )
    clip = f'\n    <clipPath id="win"><rect width="{col * len(digits)}" height="{row}"/></clipPath>'
    return svg(250, 196, f"{value} {label}", style, body, clip)


def chart_rows(languages):
    top = [(name, count) for name, count in languages.items() if name != "Other"][:5]
    rest = sum(languages.values()) - sum(count for _, count in top)
    return top + ([("Others", rest)] if rest else [])


def languages_svg(rows):
    style = (
        "\n    .b { transform-box: fill-box; transform-origin: left; animation: grow 1.2s cubic-bezier(.2,.8,.2,1) both; }"
        "\n    @keyframes grow { from { transform: scaleX(0); } }"
    )
    body = f'  <text x="48" y="56" {SANS} font-size="24" font-weight="700" fill="#f8fafc">Merged pull requests by project language</text>\n'
    biggest = max(count for _, count in rows)
    for i, (name, count) in enumerate(rows):
        y = 100 + i * 42
        body += (
            f'  <text x="48" y="{y + 6}" {SANS} font-size="19" font-weight="600" fill="#cbd5e1">{name}</text>\n'
            f'  <rect x="300" y="{y - 9}" width="820" height="18" rx="9" fill="#1e293b"/>\n'
            f'  <rect class="b" style="animation-delay:{0.12 * i:.2f}s" x="300" y="{y - 9}" width="{count / biggest * 820:.0f}" height="18" rx="9" fill="{COLORS.get(name, "#a78bfa")}"/>\n'
            f'  <text x="1232" y="{y + 7}" {MONO} font-size="20" font-weight="700" fill="#f8fafc" text-anchor="end">{count}</text>\n'
        )
    return svg(1280, 98 + 42 * len(rows), "Merged pull requests by project language", style, body)


def fill(readme, name, content):
    pattern = rf"(<!-- {name}:start -->\n).*?(\n<!-- {name}:end -->)"
    readme, count = re.subn(pattern, lambda m: m[1] + content + m[2], readme, flags=re.S)
    if count != 1:
        raise RuntimeError(f"Section {name} not found in README.md")
    return readme


def render(stats):
    total = stats["public"] + stats["private"]
    profile = f"https://github.com/{USER}"
    tiles = [
        ("repositories", total, "Repositories", f"{profile}?tab=repositories"),
        ("public", stats["public"], "Public", f"{profile}?tab=repositories&amp;type=public"),
        ("private", stats["private"], "Private", "#projects"),
        ("merged", stats["merged"], "PRs merged", None),
        ("projects", stats["projects"], "Projects helped", "#open-source"),
    ]
    cells = []
    for name, value, label, link in tiles:
        (ASSETS / f"counter-{name}.svg").write_text(counter_svg(value, label), encoding="utf-8")
        image = f'<img src="./assets/counter-{name}.svg" alt="{value} {label}" width="19%" />'
        # GitHub links bare images to their file; <picture> keeps this one unclickable.
        cells.append(f'<a href="{link}">{image}</a>' if link else f"<picture>{image}</picture>")

    rows = chart_rows(stats["languages"])
    (ASSETS / "languages.svg").write_text(languages_svg(rows), encoding="utf-8")
    alt = ", ".join(f"{name} {count}" for name, count in rows)

    path = ROOT / "README.md"
    readme = path.read_text(encoding="utf-8")
    readme = fill(readme, "counters", '<p align="center">\n  ' + "\n  ".join(cells) + "\n</p>")
    readme = fill(
        readme, "languages",
        f'<p align="center">\n  <picture><img src="./assets/languages.svg" alt="Merged pull requests by project language: {alt}" width="100%" /></picture>\n</p>',
    )
    readme = fill(
        readme, "repositories",
        f"""I currently work across **{total} repositories: {stats['public']} public and {stats['private']} private**.

| Repositories | Count | What they are |
| :-- | :-: | :-- |
| 🍴 Public forks | **{stats['forks']}** | Copies of open source projects, used to prepare my contributions |
| 🌍 My public projects | **{stats['public'] - stats['forks']}** | Experiments, technical explorations, and selected projects |
| 🔒 Private | **{stats['private']}** | Mobile applications, websites, team projects, and confidential work |""",
    )
    path.write_text(readme, encoding="utf-8")


def main():
    store = ASSETS / "stats.json"
    previous = json.loads(store.read_text(encoding="utf-8"))
    stats = fetch_stats(os.environ["GITHUB_TOKEN"], os.environ.get("PROFILE_TOKEN"), previous)
    render(stats)
    store.write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
