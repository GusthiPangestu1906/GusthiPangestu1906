import base64
import json
import os
import re
import urllib.request
from datetime import datetime, timezone

USERNAME = os.environ.get("GITHUB_USERNAME", "GusthiPangestu1906")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
ASSETS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets")

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    followers { totalCount }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false) {
      totalCount
      nodes {
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node { name color }
          }
        }
      }
    }
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            contributionCount
            date
          }
        }
      }
    }
  }
}
"""


def fetch_github_data() -> dict:
    """Fetch user stats, languages, and contribution calendar via GitHub GraphQL API."""
    if not TOKEN:
        raise RuntimeError("GITHUB_TOKEN environment variable is required.")

    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": USERNAME}}).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": "profile-svg-updater",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    if "errors" in payload:
        raise RuntimeError(f"GraphQL error: {payload['errors']}")
    return payload["data"]["user"]


def compute_streaks(weeks: list) -> tuple[int, int, int]:
    """Return (current_streak_days, best_streak_days, active_weeks_count)."""
    days = [d for w in weeks for d in w["contributionDays"]]
    best_streak = 0
    running = 0
    for d in days:
        if d["contributionCount"] > 0:
            running += 1
            best_streak = max(best_streak, running)
        else:
            running = 0

    current_streak = 0
    for d in reversed(days):
        if d["contributionCount"] > 0:
            current_streak += 1
        elif current_streak > 0:
            break

    active_weeks = sum(1 for w in weeks if any(d["contributionCount"] > 0 for d in w["contributionDays"]))
    return current_streak, best_streak, active_weeks


def compute_top_languages(repos: list, top_n: int = 5) -> list[tuple[str, int, str]]:
    """Aggregate language byte sizes across repositories and return top N (name, pct, color)."""
    totals: dict[str, int] = {}
    colors: dict[str, str] = {}
    for repo in repos:
        for edge in repo.get("languages", {}).get("edges", []):
            name = edge["node"]["name"]
            totals[name] = totals.get(name, 0) + edge["size"]
            colors[name] = edge["node"].get("color") or "#38bdf8"

    grand_total = sum(totals.values()) or 1
    sorted_langs = sorted(totals.items(), key=lambda x: x[1], reverse=True)[:top_n]
    return [(name, max(1, round(size * 100 / grand_total)), colors[name]) for name, size in sorted_langs]


def update_code_pet(total_contrib: int, active_weeks: int) -> None:
    path = os.path.join(ASSETS_DIR, "code-pet.svg")
    with open(path, "r", encoding="utf-8") as f:
        svg = f.read()

    streak_weeks = min(13, max(1, active_weeks // 4))
    stage = "vivid" if active_weeks >= 52 else ("young" if total_contrib >= 100 else "sprout")

    svg = re.sub(r">STREAK \d+/13<", f">STREAK {streak_weeks}/13<", svg)
    svg = re.sub(r">STREAK \d+/13 WEEKS<", f">STREAK {streak_weeks}/13 WEEKS<", svg)
    svg = re.sub(
        r'font-weight="700">\d+</text>\s*<text([^>]*)>contributions this year · [^<]+</text>',
        f'font-weight="700">{total_contrib}</text>\n  <text\\1>contributions this year · {stage}</text>',
        svg,
    )
    svg = re.sub(r">\d+/52 active weeks to go vivid<", f">{min(52, active_weeks)}/52 active weeks to go vivid<", svg)

    with open(path, "w", encoding="utf-8") as f:
        f.write(svg)


def fetch_avatar_base64() -> str:
    """Download GitHub profile avatar and return a base64 data URI."""
    url = f"https://github.com/{USERNAME}.png?size=200"
    req = urllib.request.Request(url, headers={"User-Agent": "profile-svg-updater"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = resp.read()
    b64 = base64.b64encode(data).decode("ascii")
    return f"data:image/png;base64,{b64}"


def update_pet_owner() -> None:
    path = os.path.join(ASSETS_DIR, "pet-owner.svg")
    with open(path, "r", encoding="utf-8") as f:
        svg = f.read()

    try:
        avatar_uri = fetch_avatar_base64()
        avatar_block = (
            '  <defs>\n'
            '    <clipPath id="avatarClip"><circle cx="765" cy="88" r="46"/></clipPath>\n'
            '  </defs>\n'
            f'  <image href="{avatar_uri}" x="719" y="42" width="92" height="92" clip-path="url(#avatarClip)" preserveAspectRatio="xMidYMid slice"/>'
        )
        # Replace GP placeholder text or previous avatar image
        svg = re.sub(
            r'  <text x="765" y="96"[^>]*>GP</text>',
            avatar_block,
            svg,
        )
        svg = re.sub(
            r'  <defs>\s*<clipPath id="avatarClip">.*?</clipPath>\s*</defs>\s*<image [^>]+/>',
            avatar_block,
            svg,
            flags=re.DOTALL,
        )
    except Exception:
        pass

    with open(path, "w", encoding="utf-8") as f:
        f.write(svg)


LANG_BADGES = {
    "Jupyter Notebook": ("#ea580c", "JN", "#ffffff"),
    "Dart": ("#0d9488", "DT", "#5eead4"),
    "HTML": ("#dc2626", "5", "#ffffff"),
    "JavaScript": ("#eab308", "JS", "#0f172a"),
    "Python": ("#2563eb", "Py", "#fde047"),
    "Java": ("#b45309", "Jv", "#ffffff"),
    "TypeScript": ("#2563eb", "TS", "#ffffff"),
    "CSS": ("#2563eb", "3", "#ffffff"),
    "Dockerfile": ("#0284c7", "DK", "#ffffff"),
}


OFFICIAL_ICONS = {
    "Jupyter Notebook": (
        '<path fill="#F37626" d="M7.157 22.201A1.784 1.799 0 0 1 5.374 24a1.784 1.799 0 0 1-1.784-1.799 1.784 1.799 0 0 1 1.784-1.799 1.784 1.799 0 0 1 1.783 1.799zM20.582 1.427a1.415 1.427 0 0 1-1.415 1.428 1.415 1.427 0 0 1-1.416-1.428A1.415 1.427 0 0 1 19.167 0a1.415 1.427 0 0 1 1.415 1.427zM4.992 3.336A1.047 1.056 0 0 1 3.946 4.39a1.047 1.056 0 0 1-1.047-1.055A1.047 1.056 0 0 1 3.946 2.28a1.047 1.056 0 0 1 1.046 1.056zm7.336 1.517c3.769 0 7.06 1.38 8.768 3.424a9.363 9.363 0 0 0-3.393-4.547 9.238 9.238 0 0 0-5.377-1.728A9.238 9.238 0 0 0 6.95 3.73a9.363 9.363 0 0 0-3.394 4.547c1.713-2.04 5.004-3.424 8.772-3.424zm.001 13.295c-3.768 0-7.06-1.381-8.768-3.425a9.363 9.363 0 0 0 3.394 4.547A9.238 9.238 0 0 0 12.33 21a9.238 9.238 0 0 0 5.377-1.729 9.363 9.363 0 0 0 3.393-4.547c-1.712 2.044-5.003 3.425-8.772 3.425Z"/>'
    ),
    "Dart": (
        '<path fill="#00B4AB" d="M4.105 4.105S9.158 1.58 11.684.316a3.079 3.079 0 0 1 1.481-.315c.766.047 1.677.788 1.677.788L24 9.948v9.789h-4.263V24H9.789l-9-9C.303 14.5 0 13.795 0 13.105c0-.319.18-.818.316-1.105l3.789-7.895zm.679.679v11.787c.002.543.021 1.024.498 1.508L10.204 23h8.533v-4.263L4.784 4.784zm12.055-.678c-.899-.896-1.809-1.78-2.74-2.643-.302-.267-.567-.468-1.07-.462-.37.014-.87.195-.87.195L6.341 4.105l10.498.001z"/>'
    ),
    "HTML": (
        '<path fill="#E34F26" d="M1.5 0h21l-1.91 21.563L11.977 24l-8.564-2.438L1.5 0zm7.031 9.75l-.232-2.718 10.059.003.23-2.622L5.412 4.41l.698 8.01h9.126l-.326 3.426-2.91.804-2.955-.81-.188-2.11H6.248l.33 4.171L12 19.351l5.379-1.443.744-8.157H8.531z"/>'
    ),
    "JavaScript": (
        '<path fill="#F7DF1E" d="M0 0h24v24H0V0zm22.034 18.276c-.175-1.095-.888-2.015-3.003-2.873-.736-.345-1.554-.585-1.797-1.14-.091-.33-.105-.51-.046-.705.15-.646.915-.84 1.515-.66.39.12.75.42.976.9 1.034-.676 1.034-.676 1.755-1.125-.27-.42-.404-.601-.586-.78-.63-.705-1.469-1.065-2.834-1.034l-.705.089c-.676.165-1.32.525-1.71 1.005-1.14 1.291-.811 3.541.569 4.471 1.365 1.02 3.361 1.244 3.616 2.205.24 1.17-.87 1.545-1.966 1.41-.811-.18-1.26-.586-1.755-1.336l-1.83 1.051c.21.48.45.689.81 1.109 1.74 1.756 6.09 1.666 6.871-1.004.029-.09.24-.705.074-1.65l.046.067zm-8.983-7.245h-2.248c0 1.938-.009 3.864-.009 5.805 0 1.232.063 2.363-.138 2.711-.33.689-1.18.601-1.566.48-.396-.196-.597-.466-.83-.855-.063-.105-.11-.196-.127-.196l-1.825 1.125c.305.63.75 1.172 1.324 1.517.855.51 2.004.675 3.207.405.783-.226 1.458-.691 1.811-1.411.51-.93.402-2.07.397-3.346.012-2.054 0-4.109 0-6.179l.004-.056z"/>'
    ),
    "Python": (
        '<path fill="#3776AB" d="M11.914 0C5.82 0 6.2 2.656 6.2 2.656l.007 2.752h5.814v.826H3.9S0 5.789 0 11.969c0 6.18 3.403 5.96 3.403 5.96h2.03v-2.867s-.109-3.42 3.35-3.42h5.766s3.24.052 3.24-3.148V3.202S18.28 0 11.914 0zM8.708 1.85a1.05 1.05 0 1 1 0 2.1 1.05 1.05 0 0 1 0-2.1z"/>'
        '<path fill="#FFD43B" d="M12.086 24c6.094 0 5.714-2.656 5.714-2.656l-.007-2.752h-5.814v-.826h8.121S24 18.211 24 12.031c0-6.18-3.403-5.96-3.403-5.96h-2.03v2.867s.109 3.42-3.35 3.42H9.451s-3.24-.052-3.24 3.148v5.292S5.72 24 12.086 24zm3.206-1.85a1.05 1.05 0 1 1 0-2.1 1.05 1.05 0 0 1 0 2.1z"/>'
    ),
}


def update_tech_stack(repos: list) -> None:
    """Regenerate tech-stack.svg with live top 5 languages."""
    top_langs = compute_top_languages(repos, top_n=5)
    rows = []
    for idx, (name, pct, color) in enumerate(top_langs):
        y_box = 60 + idx * 34
        y_badge = 74 + idx * 34
        y_text = 75 + idx * 34
        y_bar = 63 + idx * 34
        y_pct = 74 + idx * 34
        bar_w = max(12, round(560 * pct / 100))
        if name in OFFICIAL_ICONS:
            icon_svg = f'  <svg x="28" y="{y_box}" width="20" height="20" viewBox="0 0 24 24">{OFFICIAL_ICONS[name]}</svg>\n'
        else:
            bg_col, label, fg_col = LANG_BADGES.get(name, (color, name[:2].upper(), "#ffffff"))
            icon_svg = (
                f'  <rect x="28" y="{y_box}" width="20" height="20" rx="5" fill="{bg_col}"/>\n'
                f'  <text x="38" y="{y_badge}" text-anchor="middle" fill="{fg_col}" font-family="Segoe UI, Ubuntu, sans-serif" font-size="9.5" font-weight="800">{label}</text>\n'
            )
        rows.append(
            icon_svg +
            f'  <text x="58" y="{y_text}" fill="#f1f5f9" font-family="Segoe UI, Ubuntu, sans-serif" font-size="13.5" font-weight="600">{name}</text>\n'
            f'  <rect x="210" y="{y_bar}" width="560" height="12" rx="6" fill="#17283a"/>\n'
            f'  <rect x="210" y="{y_bar}" width="{bar_w}" height="12" rx="6" fill="{color}"/>\n'
            f'  <text x="830" y="{y_pct}" text-anchor="end" fill="#94a3b8" font-family="Segoe UI, Ubuntu, sans-serif" font-size="12.5">{pct}%</text>'
        )

    svg = (
        '<svg width="860" height="225" viewBox="0 0 860 225" fill="none" xmlns="http://www.w3.org/2000/svg">\n'
        '  <rect width="860" height="225" rx="16" fill="#0c1a28" stroke="#1e3246" stroke-width="1.5"/>\n'
        '  <text x="28" y="36" fill="#64748b" font-family="Segoe UI, Ubuntu, sans-serif" font-size="11" font-weight="700" letter-spacing="2">WHAT IT EATS</text>\n'
        + "\n".join(rows)
        + "\n</svg>\n"
    )
    with open(os.path.join(ASSETS_DIR, "tech-stack.svg"), "w", encoding="utf-8") as f:
        f.write(svg)


def _heatmap_color(count: int) -> str:
    if count == 0:
        return "#17283a"
    if count <= 2:
        return "#1f4d57"
    if count <= 5:
        return "#2dd4bf"
    return "#5eead4"


def update_care_log(total_contrib: int, current_streak: int, best_streak: int, weeks: list) -> None:
    """Update care-log.svg stats and 26-week heatmap grid."""
    recent_weeks = weeks[-26:]
    rects = []
    for col, week in enumerate(recent_weeks):
        for row, day in enumerate(week["contributionDays"][:7]):
            x = col * 16
            y = row * 16
            color = _heatmap_color(day["contributionCount"])
            rects.append(f'    <rect x="{x}" y="{y}" width="12" height="12" rx="2.5" fill="{color}"/>')

    svg = (
        '<svg width="860" height="205" viewBox="0 0 860 205" fill="none" xmlns="http://www.w3.org/2000/svg">\n'
        '  <rect width="860" height="205" rx="16" fill="#0c1a28" stroke="#1e3246" stroke-width="1.5"/>\n'
        '  <text x="28" y="36" fill="#64748b" font-family="Segoe UI, Ubuntu, sans-serif" font-size="11" font-weight="700" letter-spacing="2">CARE LOG  ·  26 WEEKS</text>\n'
        '  <g transform="translate(28, 56)">\n'
        + "\n".join(rects)
        + "\n  </g>\n"
        '  <text x="540" y="68" fill="#64748b" font-family="Segoe UI, Ubuntu, sans-serif" font-size="10.5" font-weight="700" letter-spacing="1.5">FED IN A ROW</text>\n'
        f'  <text x="540" y="90" fill="#f8fafc" font-family="Segoe UI, Ubuntu, sans-serif" font-size="20" font-weight="700">{current_streak} days</text>\n'
        '  <text x="540" y="118" fill="#64748b" font-family="Segoe UI, Ubuntu, sans-serif" font-size="10.5" font-weight="700" letter-spacing="1.5">BEST STREAK</text>\n'
        f'  <text x="540" y="140" fill="#f8fafc" font-family="Segoe UI, Ubuntu, sans-serif" font-size="20" font-weight="700">{best_streak} days</text>\n'
        '  <text x="540" y="168" fill="#64748b" font-family="Segoe UI, Ubuntu, sans-serif" font-size="10.5" font-weight="700" letter-spacing="1.5">MEALS THIS YEAR</text>\n'
        f'  <text x="540" y="190" fill="#f8fafc" font-family="Segoe UI, Ubuntu, sans-serif" font-size="20" font-weight="700">{total_contrib}</text>\n'
        '</svg>\n'
    )
    with open(os.path.join(ASSETS_DIR, "care-log.svg"), "w", encoding="utf-8") as f:
        f.write(svg)


def main() -> None:
    user = fetch_github_data()
    cal = user["contributionsCollection"]["contributionCalendar"]
    total_contrib = cal["totalContributions"]
    weeks = cal["weeks"]
    current_streak, best_streak, active_weeks = compute_streaks(weeks)

    update_code_pet(total_contrib, active_weeks)
    update_pet_owner()
    update_tech_stack(user["repositories"]["nodes"])
    update_care_log(total_contrib, current_streak, best_streak, weeks)
    print(f"Updated SVGs for @{USERNAME} at {datetime.now(timezone.utc).isoformat()}")


if __name__ == "__main__":
    main()
