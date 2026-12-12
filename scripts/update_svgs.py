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


def update_pet_owner(followers: int, repo_count: int) -> None:
    path = os.path.join(ASSETS_DIR, "pet-owner.svg")
    with open(path, "r", encoding="utf-8") as f:
        svg = f.read()

    svg = re.sub(
        r"·  \d+ followers  ·  \d+ repositories",
        f"·  {followers} followers  ·  {repo_count} repositories",
        svg,
    )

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
        bg_col, label, fg_col = LANG_BADGES.get(name, (color, name[:2].upper(), "#ffffff"))
        if name == "Dart":
            icon_svg = (
                f'  <rect x="28" y="{y_box}" width="20" height="20" rx="5" fill="#0f293a"/>\n'
                f'  <polygon points="32,{y_box + 8} 38,{y_box + 3} 44,{y_box + 8} 44,{y_box + 15} 38,{y_box + 17} 32,{y_box + 12}" fill="#0175c2"/>\n'
                f'  <polygon points="38,{y_box + 3} 44,{y_box + 8} 44,{y_box + 15} 38,{y_box + 10}" fill="#13b9fd"/>\n'
            )
        else:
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
    update_pet_owner(user["followers"]["totalCount"], user["repositories"]["totalCount"])
    update_tech_stack(user["repositories"]["nodes"])
    update_care_log(total_contrib, current_streak, best_streak, weeks)
    print(f"Updated SVGs for @{USERNAME} at {datetime.now(timezone.utc).isoformat()}")


if __name__ == "__main__":
    main()
