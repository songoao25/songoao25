#!/usr/bin/env python3
"""Refresh profile daily: totals, per-project numbers, auto-discovered new projects.

- Totals: stars/forks/repos across all public repos; downloads = npm + GitHub releases.
- Curated projects keep hand-written bilingual one-liners; their star/download
  numbers are refreshed in place.
- Any new original (non-fork) public repo is auto-discovered and appended under
  "More projects" with its GitHub description and live numbers. No manual edit.
- Any API failure aborts the whole run; partial stats are never written.
"""
import json, os, re, sys, time, urllib.parse, urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path

USER = "songoao25"
ROOT = Path(__file__).resolve().parent.parent

# (category_en, category_zh, [(repo, name_en, name_zh, desc_en, desc_zh), ...])
CURATED = [
    ("Agent tools", "Agent 工具", [
        ("dsh-bottom-info-bar", "dsh-bottom-info-bar", "dsh-bottom-info-bar",
         "DSH plugin: model, balance/quota, peak pricing and session spend under the composer.",
         "DSH 插件：输入框下显示模型、余额/额度、峰谷价与会话花费。"),
        ("dsh-chatgpt-sub", "dsh-chatgpt-sub", "dsh-chatgpt-sub",
         "ChatGPT Plus/Pro subscription inside DSH via official OAuth, multi-account.",
         "官方 OAuth 把 ChatGPT Plus/Pro 订阅接进 DSH，支持多账号。"),
        ("songstack", "songstack", "songstack",
         "My agent-skill stack — IntentLoop and document-skill, adapted for every mainstream agent.",
         "我的 Agent Skill 集合：IntentLoop 与 document-skill，适配全部主流 Agent。"),
        ("apple-motion", "apple-motion", "apple-motion",
         "Apple's iOS/macOS motion system ported 1:1: three springs, code for web/Android/Windows/Flutter/RN, plus a skill.",
         "苹果 iOS/macOS 动效系统 1:1 移植：三弹簧，Web/Android/Windows/Flutter/RN 代码加 Skill。"),
    ]),
    ("Law × AI", "法学 × AI", [
        ("cn-law-verify", "cn-law-verify", "cn-law-verify",
         "MCP server + skill verifying Chinese law citations verbatim against official sources.",
         "MCP 服务加 Skill：中国法律引用逐字核验官方原文。"),
        ("document-skill", "document-skill", "document-skill",
         "Agent skill for documents that survive delivery: fixed templates, Word+PDF, page-by-page audit.",
         "文档制作 Skill：固定模板、Word+PDF 双版、逐页验收。"),
        ("resume-skill", "resume-skill", "resume-skill",
         "Universal bilingual resume skill for every industry, major and career stage.",
         "通用中英双语简历 Skill，覆盖全行业、全专业、各阶段。"),
    ]),
    ("Products", "产品", [
        ("niannian-releases", "Niannian", "念念",
         "AI roleplay creation tool with long-term memory and multi-device sync — nian.songsong.win.",
         "AI 角色扮演创作工具，长期记忆、多端同步 — nian.songsong.win。"),
        ("wenyin-downloads", "Wenyin", "文隐",
         "On-device sensitive-information redaction before sharing documents with AI (macOS/Android).",
         "本地脱敏软件：文档发给 AI 前先在设备上抹掉敏感信息（macOS/Android）。"),
        ("gitgit", "gitgit", "gitgit",
         "Swipe through GitHub like a short-video feed, one repo per screen — gitgit.songsong.win.",
         "像刷抖音一样竖刷 GitHub，一屏一个仓库 — gitgit.songsong.win。"),
        ("one-word-photo", "one-word-photo", "one-word-photo",
         "One-word photo skill: a giant word over an everyday photo, in any language.",
         "一字照片体 Skill：日常照片配一个大字，任意语言。"),
    ]),
]
CURATED_REPOS = {p[0] for _, _, ps in CURATED for p in ps}
# npm package that belongs to a repo (same name unless listed here)
NPM_FOR_REPO = {"dsh-bottom-info-bar": "dsh-bottom-info-bar",
                "dsh-chatgpt-sub": "dsh-chatgpt-sub",
                "dsh-pstack": "@songoao25/dsh-pstack"}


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


def release_downloads_by_repo(repos, token):
    by_repo = {}
    for repo in repos:
        if repo["fork"]:
            continue
        total, page = 0, 1
        while True:
            rels = get(f"https://api.github.com/repos/{USER}/{repo['name']}/releases?per_page=100&page={page}", token)
            total += sum(a["download_count"] for r in rels for a in r.get("assets", []))
            if len(rels) < 100:
                break
            page += 1
        by_repo[repo["name"]] = total
    return by_repo


def npm_downloads_by_package():
    found = get(f"https://registry.npmjs.org/-/v1/search?text=maintainer:{USER}&size=250")
    packages = sorted({o["package"]["name"] for o in found["objects"]})
    if not packages:
        raise RuntimeError("npm search returned no packages; refusing to overwrite stats")
    year = datetime.now(timezone.utc).year
    by_pkg = {}
    for pkg in packages:
        quoted = urllib.parse.quote(pkg, safe="")
        # Yearly chunks: the point API caps long ranges, chunking keeps the true cumulative total.
        by_pkg[pkg] = sum(
            get(f"https://api.npmjs.org/downloads/point/{y}-01-01:{y}-12-31/{quoted}")["downloads"]
            for y in range(2015, year + 1))
    return by_pkg


def numbers(repo, downloads):
    parts = []
    if repo["stargazers_count"]:
        parts.append(f"★ {repo['stargazers_count']:,}")
    if repo["forks_count"]:
        parts.append(f"⑂ {repo['forks_count']:,}")
    if downloads:
        parts.append(f"⬇ {downloads:,}")
    return f" ({' · '.join(parts)})" if parts else ""


def projects_section(lang, repos_by_name, downloads_by_repo):
    lines = []
    for cat_en, cat_zh, projects in CURATED:
        lines += [f"### {cat_en if lang == 'en' else cat_zh}", ""]
        for repo_name, name_en, name_zh, desc_en, desc_zh in projects:
            repo = repos_by_name.get(repo_name)
            if repo is None:
                raise RuntimeError(f"curated repo {repo_name} not found; refusing to overwrite")
            name = name_en if lang == "en" else name_zh
            desc = desc_en if lang == "en" else desc_zh
            lines.append(f"- [{name}]({repo['html_url']}){numbers(repo, downloads_by_repo.get(repo_name, 0))} — {desc}")
        lines.append("")
    # Auto-discovery: every other original public repo joins automatically.
    extra = [r for r in repos_by_name.values()
             if not r["fork"] and r["name"] not in CURATED_REPOS and r["name"] != USER]
    extra.sort(key=lambda r: (-r["stargazers_count"], -downloads_by_repo.get(r["name"], 0), r["name"]))
    if extra:
        lines += [f"### {'More projects' if lang == 'en' else '更多项目'}", ""]
        for repo in extra:
            desc = (repo.get("description") or "").strip()
            suffix = f" — {desc}" if desc else ""
            lines.append(f"- [{repo['name']}]({repo['html_url']}){numbers(repo, downloads_by_repo.get(repo['name'], 0))}{suffix}")
        lines.append("")
    return "\n".join(lines).rstrip()


def patch(path, stats, date, section):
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
    text, n = re.subn(r"(<!-- projects:start -->).*?(<!-- projects:end -->)",
                      lambda m: m.group(1) + "\n" + section + "\n" + m.group(2), text, flags=re.S)
    if n != 1:
        raise RuntimeError(f"{path.name}: projects markers matched {n} times, expected 1")
    path.write_text(text)


def main():
    token = os.environ.get("GITHUB_TOKEN")
    repos = all_repos(token)
    if not repos:
        raise RuntimeError("no repositories returned; refusing to overwrite stats")
    repos_by_name = {r["name"]: r for r in repos}
    npm_by_pkg = npm_downloads_by_package()
    release_by_repo = release_downloads_by_repo(repos, token)
    downloads_by_repo = dict(release_by_repo)
    for repo_name, pkg in NPM_FOR_REPO.items():
        downloads_by_repo[repo_name] = downloads_by_repo.get(repo_name, 0) + npm_by_pkg.get(pkg, 0)
    stats = {
        "repos": len(repos),
        "stars": sum(r["stargazers_count"] for r in repos),
        "forks": sum(r["forks_count"] for r in repos),
        "downloads": sum(npm_by_pkg.values()) + sum(release_by_repo.values()),
    }
    date = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")
    patch(ROOT / "README.md", stats, date, projects_section("en", repos_by_name, downloads_by_repo))
    patch(ROOT / "README.zh-CN.md", stats, date, projects_section("zh", repos_by_name, downloads_by_repo))
    print(json.dumps({**stats, "npm_packages": sorted(npm_by_pkg), "date": date,
                      "auto_discovered": sorted(r["name"] for r in repos
                                                if not r["fork"] and r["name"] not in CURATED_REPOS
                                                and r["name"] != USER)},
                     ensure_ascii=False))


if __name__ == "__main__":
    sys.exit(main())
