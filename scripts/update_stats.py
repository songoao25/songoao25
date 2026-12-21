#!/usr/bin/env python3
"""Refresh profile totals: stars/forks (all public repos), downloads (npm + GitHub releases)."""
import json, os, re, sys, time, urllib.parse, urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path

USER = "songoao25"
ROOT = Path(__file__).resolve().parent.parent

def get(url, token=None):
    headers = {"User-Agent": f"{USER}-profile-stats", "Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    last = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as r:
                return json.load(r)
        except Exception as e:  # retry transient failures; never write partial stats
            last = e
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"GET failed: {url}: {last}")

def all_repos(token):
    repos, page = [], 1
    while True:
        batch = get(f"https://api.github.com/users/{USER}/repos?per_page=100&type=owner&page={page}", token)
        repos += batch
        if len(batch) < 100:
            return repos
        page += 1

def release_downloads(repos, token):
    total = 0
    for repo in repos:
        if repo["fork"]:
            continue
        page = 1
        while True:
            rels = get(f"https://api.github.com/repos/{USER}/{repo['name']}/releases?per_page=100&page={page}", token)
            total += sum(a["download_count"] for r in rels for a in r.get("assets", []))
            if len(rels) < 100:
                break
            page += 1
    return total

def npm_downloads():
    found = get(f"https://registry.npmjs.org/-/v1/search?text=maintainer:{USER}&size=250")
    packages = sorted({o["package"]["name"] for o in found["objects"]})
    if not packages:
        raise RuntimeError("npm search returned no packages; refusing to overwrite stats")
    year = datetime.now(timezone.utc).year
    total = 0
    for pkg in packages:
        quoted = urllib.parse.quote(pkg, safe="")
        # Yearly chunks: the point API caps long ranges, chunking keeps the true cumulative total.
        for y in range(2015, year + 1):
            total += get(f"https://api.npmjs.org/downloads/point/{y}-01-01:{y}-12-31/{quoted}")["downloads"]
    return total, packages

def patch(path, stats, date):
    text = path.read_text()
    subs = [
        (r"total%20stars-[\d%2C]+-", f"total%20stars-{stats['stars']}-"),
        (r"total%20forks-[\d%2C]+-", f"total%20forks-{stats['forks']}-"),
        (r"total%20downloads-[\d%2C]+-", "total%20downloads-" + f"{stats['downloads']:,}".replace(",", "%2C") + "-"),
        (r"public%20repositories-[\d%2C]+-", f"public%20repositories-{stats['repos']}-"),
        (r"(Updated|更新于) \d{4}-\d{2}-\d{2}", rf"\g<1> {date}"),
    ]
    for pattern, repl in subs:
        text, n = re.subn(pattern, repl, text)
        if n != 1:
            raise RuntimeError(f"{path.name}: pattern {pattern!r} matched {n} times, expected 1")
    path.write_text(text)

def main():
    token = os.environ.get("GITHUB_TOKEN")
    repos = all_repos(token)
    if not repos:
        raise RuntimeError("no repositories returned; refusing to overwrite stats")
    npm, packages = npm_downloads()
    stats = {
        "repos": len(repos),
        "stars": sum(r["stargazers_count"] for r in repos),
        "forks": sum(r["forks_count"] for r in repos),
        "downloads": npm + release_downloads(repos, token),
    }
    date = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")
    for name in ("README.md", "README.zh-CN.md"):
        patch(ROOT / name, stats, date)
    print(json.dumps({**stats, "npm_packages": packages, "date": date}, ensure_ascii=False))

if __name__ == "__main__":
    sys.exit(main())
