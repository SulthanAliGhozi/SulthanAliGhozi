#!/usr/bin/env python3
"""Update GitHub profile README dynamic sections and daily pulse log."""

from __future__ import annotations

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
        rows.append(f"| [{name}]({html_url}) | {desc} | `{lang}` | ⭐ {stars} | {pushed_raw} |")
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
            lines.append(f"- 🚀 Pushed **{count}** commit(s) to [{repo_name}]({repo_url}) `{date_str}`")
        elif ev_type == "CreateEvent":
            ref_type = payload.get("ref_type", "repository")
            lines.append(f"- 🌱 Created {ref_type} in [{repo_name}]({repo_url}) `{date_str}`")
        elif ev_type == "PullRequestEvent":
            action = payload.get("action", "updated")
            num = payload.get("number", "")
            lines.append(f"- 🔀 {action.capitalize()} PR `#{num}` in [{repo_name}]({repo_url}) `{date_str}`")
        elif ev_type == "IssuesEvent":
            action = payload.get("action", "updated")
            num = payload.get("issue", {}).get("number", "")
            lines.append(f"- 🐛 {action.capitalize()} issue `#{num}` in [{repo_name}]({repo_url}) `{date_str}`")
        elif ev_type == "ReleaseEvent":
            tag = payload.get("release", {}).get("tag_name", "")
            lines.append(f"- 📦 Published release `{tag}` in [{repo_name}]({repo_url}) `{date_str}`")

        if len(lines) >= 6:
            break

    return "\n".join(lines) if lines else "- 🛠️ Building & maintaining fullstack web applications."


def update_activity_log(now_wib: datetime, repo_count: int) -> None:
    date_str = now_wib.strftime("%Y-%m-%d")
    time_str = now_wib.strftime("%Y-%m-%d %H:%M WIB")
    header = "# 📈 Daily GitHub Profile Pulse\n\nAutomated daily sync log for repository stats & profile freshness.\n\n| Date (WIB) | Public Repos | Synced At |\n| :--- | :---: | :--- |\n"

    existing_rows: list[str] = []
    if LOG_PATH.exists():
        for line in LOG_PATH.read_text(encoding="utf-8").splitlines():
            if line.startswith("| 20") and f"| {date_str} |" not in line:
                existing_rows.append(line)

    new_row = f"| {date_str} | {repo_count} | {time_str} |"
    rows = [new_row, *existing_rows[:29]]
    LOG_PATH.write_text(header + "\n".join(rows) + "\n", encoding="utf-8")


def main() -> int:
    username = os.environ.get("GITHUB_USERNAME", "SulthanAliGhozi")
    token = os.environ.get("GITHUB_TOKEN")
    now_wib = datetime.now(WIB)

    repos: list[dict] = []
    events: list[dict] = []
    public_repo_count = 0

    try:
        user_data = fetch_json(f"https://api.github.com/users/{username}", token)
        if isinstance(user_data, dict):
            public_repo_count = int(user_data.get("public_repos", 0))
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
            f"_Last synced automatically on **{now_wib.strftime('%d %b %Y, %H:%M WIB')}**_",
        )
        README_PATH.write_text(readme, encoding="utf-8")

    update_activity_log(now_wib, public_repo_count or len(repos))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
