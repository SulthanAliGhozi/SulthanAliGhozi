#!/usr/bin/env python3
"""Update GitHub profile README dynamic sections and daily pulse log."""

from __future__ import annotations

import html
import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
README_PATH = ROOT / "README.md"
LOG_PATH = ROOT / "activity-log.md"
GRAPH_PATH = ROOT / "assets" / "activity-graph.svg"
ICON_BASE = "https://raw.githubusercontent.com/SulthanAliGhozi/SulthanAliGhozi/main/assets/icons"


def icon(name: str, size: int = 14) -> str:
    return f'<img src="{ICON_BASE}/{name}.svg" width="{size}" height="{size}" align="absmiddle" alt="" />'

WIB = timezone(timedelta(hours=7))


def fetch_json(url: str, token: str | None) -> object:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "SulthanAliGhozi-Profile-Sync",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def replace_section(content: str, marker: str, body: str) -> str:
    pattern = re.compile(
        rf"(<!--START_SECTION:{re.escape(marker)}-->).*?(<!--END_SECTION:{re.escape(marker)}-->)",
        re.DOTALL,
    )
    replacement = f"\\1\n{body.rstrip()}\n\\2"
    updated, count = pattern.subn(replacement, content, count=1)
    return updated if count else content


def format_repos_table(repos: list[dict], username: str) -> str:
    rows = [
        "| Repository | Description | Language | Stars | Last Push |",
        "| :--- | :--- | :--- | :---: | :---: |",
    ]
    shown = 0
    for repo in repos:
        if repo.get("fork") or repo.get("name", "").lower() == username.lower():
            continue
        name = repo.get("name", "unknown")
        html_url = repo.get("html_url", f"https://github.com/{username}/{name}")
        desc = (repo.get("description") or "Active software engineering project").replace("|", "\\|").strip()
        if len(desc) > 75:
            desc = desc[:72] + "..."
        lang = repo.get("language") or "—"
        stars = repo.get("stargazers_count", 0)
        pushed_raw = (repo.get("pushed_at") or "")[:10]
        rows.append(f"| [{name}]({html_url}) | {desc} | `{lang}` | {icon('star', 13)} {stars} | {pushed_raw} |")
        shown += 1
        if shown >= 6:
            break
    if shown == 0:
        return "_No public repositories found yet._"
    return "\n".join(rows)


def format_events(events: list[dict]) -> str:
    lines: list[str] = []
    for ev in events:
        ev_type = ev.get("type", "")
        repo_name = ev.get("repo", {}).get("name", "")
        repo_url = f"https://github.com/{repo_name}"
        date_str = (ev.get("created_at") or "")[:10]
        payload = ev.get("payload", {})

        if ev_type == "PushEvent":
            count = len(payload.get("commits", [])) or payload.get("size", 1)
            lines.append(f"- {icon('git-commit')} Pushed **{count}** commit(s) to [{repo_name}]({repo_url}) `{date_str}`")
        elif ev_type == "CreateEvent":
            ref_type = payload.get("ref_type", "repository")
            lines.append(f"- {icon('git-branch')} Created {ref_type} in [{repo_name}]({repo_url}) `{date_str}`")
        elif ev_type == "PullRequestEvent":
            action = payload.get("action", "updated")
            num = payload.get("number", "")
            lines.append(f"- {icon('git-merge')} {action.capitalize()} PR `#{num}` in [{repo_name}]({repo_url}) `{date_str}`")
        elif ev_type == "IssuesEvent":
            action = payload.get("action", "updated")
            num = payload.get("issue", {}).get("number", "")
            lines.append(f"- {icon('circle-dot')} {action.capitalize()} issue `#{num}` in [{repo_name}]({repo_url}) `{date_str}`")
        elif ev_type == "ReleaseEvent":
            tag = payload.get("release", {}).get("tag_name", "")
            lines.append(f"- {icon('tag')} Published release `{tag}` in [{repo_name}]({repo_url}) `{date_str}`")

        if len(lines) >= 6:
            break

    return "\n".join(lines) if lines else f"- {icon('code')} Building & maintaining fullstack web applications."


def update_activity_log(now_wib: datetime, repo_count: int) -> None:
    date_str = now_wib.strftime("%Y-%m-%d")
    time_str = now_wib.strftime("%Y-%m-%d %H:%M WIB")
    header = "# Daily GitHub Profile Pulse\n\nAutomated daily sync log for repository stats & profile freshness.\n\n| Date (WIB) | Public Repos | Synced At |\n| :--- | :---: | :--- |\n"

    existing_rows: list[str] = []
    if LOG_PATH.exists():
        for line in LOG_PATH.read_text(encoding="utf-8").splitlines():
            if line.startswith("| 20") and f"| {date_str} |" not in line:
                existing_rows.append(line)

    new_row = f"| {date_str} | {repo_count} | {time_str} |"
    rows = [new_row, *existing_rows[:29]]
    LOG_PATH.write_text(header + "\n".join(rows) + "\n", encoding="utf-8")


def build_activity_graph_svg(username: str, display_name: str, days: list[dict], total_year: int) -> str:
    w, h = 880, 290
    pad_l, pad_r, pad_t, pad_b = 58, 34, 68, 52
    pw = w - pad_l - pad_r
    ph = h - pad_t - pad_b

    recent = days[-31:] if len(days) > 31 else days
    counts = [int(d.get("count", 0)) for d in recent]
    max_c = max(counts) if counts else 1
    # Nice rounded y-axis top
    step = max(1, (max_c + 3) // 4)
    y_max = max(4, step * 4)
    total_31 = sum(counts)

    n = len(recent)
    def px(i: int) -> float:
        return pad_l + (pw * i / max(1, n - 1))

    def py(val: float) -> float:
        return pad_t + ph - (ph * val / y_max)

    pts = [(px(i), py(c)) for i, c in enumerate(counts)]

    # Smooth Catmull-Rom -> cubic Bezier curve clamped to plot area
    if len(pts) >= 2:
        line_d = [f"M {pts[0][0]:.1f},{pts[0][1]:.1f}"]
        for i in range(len(pts) - 1):
            p0 = pts[max(0, i - 1)]
            p1 = pts[i]
            p2 = pts[i + 1]
            p3 = pts[min(len(pts) - 1, i + 2)]
            c1x = p1[0] + (p2[0] - p0[0]) / 6.0
            c1y = max(pad_t, min(pad_t + ph, p1[1] + (p2[1] - p0[1]) / 6.0))
            c2x = p2[0] - (p3[0] - p1[0]) / 6.0
            c2y = max(pad_t, min(pad_t + ph, p2[1] - (p3[1] - p1[1]) / 6.0))
            line_d.append(f"C {c1x:.1f},{c1y:.1f} {c2x:.1f},{c2y:.1f} {p2[0]:.1f},{p2[1]:.1f}")
        path_line = " ".join(line_d)
        path_area = f"{path_line} L {pts[-1][0]:.1f},{pad_t + ph:.1f} L {pts[0][0]:.1f},{pad_t + ph:.1f} Z"
    else:
        path_line = ""
        path_area = ""

    grid_lines = []
    for tick in range(0, y_max + 1, step):
        yy = py(tick)
        grid_lines.append(
            f'<line x1="{pad_l}" y1="{yy:.1f}" x2="{w - pad_r}" y2="{yy:.1f}" stroke="#2f334d" stroke-width="1" stroke-dasharray="3 4"/>'
            f'<text x="{pad_l - 12}" y="{yy + 4:.1f}" text-anchor="end" fill="#787c99" font-size="11">{tick}</text>'
        )

    x_labels = []
    for i in range(0, n, 5):
        dstr = recent[i].get("date", "")
        label = dstr[5:] if len(dstr) >= 10 else dstr
        x_labels.append(
            f'<text x="{px(i):.1f}" y="{h - 22}" text-anchor="middle" fill="#787c99" font-size="10.5">{html.escape(label)}</text>'
        )
    if n > 1 and (n - 1) % 5 != 0:
        dstr = recent[-1].get("date", "")
        label = dstr[5:] if len(dstr) >= 10 else dstr
        x_labels.append(
            f'<text x="{px(n - 1):.1f}" y="{h - 22}" text-anchor="middle" fill="#787c99" font-size="10.5">{html.escape(label)}</text>'
        )

    dots = []
    for i, (x, y) in enumerate(pts):
        cnt = counts[i]
        dstr = recent[i].get("date", "")
        r = 3.5 if cnt > 0 else 2.2
        fill = "#bf91f3" if cnt == max_c and cnt > 0 else "#70a5fd"
        dots.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{fill}" stroke="#1a1b27" stroke-width="1.5">'
            f'<title>{html.escape(dstr)}: {cnt} contribution(s)</title></circle>'
        )

    title = html.escape(f"{display_name}'s Contribution Graph")
    subtitle = html.escape(f"Last {len(recent)} days: {total_31} contributions  •  Last year: {total_year} contributions")

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{title}">
  <defs>
    <linearGradient id="areaGrad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#70a5fd" stop-opacity="0.42"/>
      <stop offset="100%" stop-color="#70a5fd" stop-opacity="0.02"/>
    </linearGradient>
    <linearGradient id="lineGrad" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="#38bdae"/>
      <stop offset="55%" stop-color="#70a5fd"/>
      <stop offset="100%" stop-color="#bf91f3"/>
    </linearGradient>
  </defs>
  <rect x="0" y="0" width="{w}" height="{h}" rx="10" fill="#1a1b27"/>
  <g font-family="Segoe UI, Inter, Ubuntu, Helvetica, Arial, sans-serif">
    <text x="{pad_l}" y="30" fill="#70a5fd" font-size="16" font-weight="700">{title}</text>
    <text x="{pad_l}" y="49" fill="#38bdae" font-size="11.5">{subtitle}</text>
    <text x="{w - pad_r}" y="30" text-anchor="end" fill="#787c99" font-size="11">@{html.escape(username)}</text>
    {"".join(grid_lines)}
    {"".join(x_labels)}
    <path d="{path_area}" fill="url(#areaGrad)"/>
    <path d="{path_line}" fill="none" stroke="url(#lineGrad)" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>
    {"".join(dots)}
  </g>
</svg>
"""


def update_activity_graph(username: str, display_name: str, now_wib: datetime) -> None:
    try:
        data = fetch_json(
            f"https://github-contributions-api.jogruber.de/v4/{username}?y=last",
            None,
        )
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        print(f"Warning: contribution graph API failed ({exc}); keeping previous SVG.")
        return

    if not isinstance(data, dict):
        return
    contributions = data.get("contributions") or []
    today_str = now_wib.strftime("%Y-%m-%d")
    filtered = [d for d in contributions if isinstance(d, dict) and d.get("date", "") <= today_str]
    if not filtered:
        return
    total_year = int((data.get("total") or {}).get("lastYear", sum(int(d.get("count", 0)) for d in filtered)))
    svg = build_activity_graph_svg(username, display_name, filtered, total_year)
    GRAPH_PATH.parent.mkdir(parents=True, exist_ok=True)
    GRAPH_PATH.write_text(svg, encoding="utf-8")


def main() -> int:
    username = os.environ.get("GITHUB_USERNAME", "SulthanAliGhozi")
    token = os.environ.get("GITHUB_TOKEN")
    now_wib = datetime.now(WIB)

    repos: list[dict] = []
    events: list[dict] = []
    public_repo_count = 0
    display_name = "Sulthan Ali Ghozi"

    try:
        user_data = fetch_json(f"https://api.github.com/users/{username}", token)
        if isinstance(user_data, dict):
            public_repo_count = int(user_data.get("public_repos", 0))
            display_name = user_data.get("name") or display_name
        repos_data = fetch_json(
            f"https://api.github.com/users/{username}/repos?sort=pushed&per_page=15&type=owner",
            token,
        )
        if isinstance(repos_data, list):
            repos = repos_data
        events_data = fetch_json(
            f"https://api.github.com/users/{username}/events/public?per_page=20",
            token,
        )
        if isinstance(events_data, list):
            events = events_data
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        print(f"Warning: GitHub API fetch failed ({exc}); updating pulse log only.")

    if README_PATH.exists():
        readme = README_PATH.read_text(encoding="utf-8")
        if repos:
            readme = replace_section(readme, "recent_repos", format_repos_table(repos, username))
        if events:
            readme = replace_section(readme, "recent_activity", format_events(events))
        readme = replace_section(
            readme,
            "last_updated",
            f"<sub><em>Last synced automatically on <strong>{now_wib.strftime('%d %b %Y, %H:%M WIB')}</strong></em></sub>",
        )
        README_PATH.write_text(readme, encoding="utf-8")

    update_activity_graph(username, display_name, now_wib)
    update_activity_log(now_wib, public_repo_count or len(repos))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
