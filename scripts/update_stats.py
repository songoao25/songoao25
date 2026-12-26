#!/usr/bin/env python3
"""Refresh profile daily: totals and per-project numbers for main projects only.

- Totals: stars/forks/repos across all public repos; downloads = npm + GitHub releases.
- Only the curated main projects below are listed, with hand-written bilingual
  one-liners; their star/download numbers are refreshed in place. Other repos
  (node configs, backups, release mirrors, small utilities) never auto-join;
  a repo is listed only when it is added to CURATED as a main project.
- Any API failure aborts the whole run; partial stats are never written.
"""
import json, os, re, sys, time, urllib.parse, urllib.request
from datetime import date, datetime, timezone, timedelta
from pathlib import Path

USER = "songoao25"
ROOT = Path(__file__).resolve().parent.parent

# (category_en, category_zh, [(repo, name_en, name_zh, desc_en, desc_zh), ...])
CURATED = [
    ("Tools other developers use", "有人在用的工具", [
        ("dsh-bottom-info-bar", "dsh-bottom-info-bar", "dsh-bottom-info-bar",
         "I could never tell what an AI coding session was costing me, so I put the model, balance, peak pricing and session spend right under the input box. It never shows a made-up number: if it can't check, it says so.",
         "用 AI 写代码时，我一直不知道这一轮到底花了多少钱，就把模型、余额、峰谷价和会话花费放到了输入框下面。查不到就明说，绝不显示假数字。"),
        ("dsh-chatgpt-sub", "dsh-chatgpt-sub", "dsh-chatgpt-sub",
         "I was paying for ChatGPT Plus but could only use it on the official site. This brings the subscription into DeepSeek Harness through OpenAI's official sign-in, with several accounts kept separate.",
         "ChatGPT Plus 买了却只能在官网用，太浪费。这个插件走 OpenAI 官方登录，把订阅接进 DeepSeek Harness，多个账号分别登录、互不干扰。"),
        ("songstack", "songstack", "songstack",
         "My own collection of agent skills, built from problems I kept hitting: IntentLoop keeps an agent faithful to what you actually asked, document-skill stops documents from coming out different every time.",
         "我自己的 Agent Skill 集合，都是被真实问题逼出来的：IntentLoop 让 Agent 别把你的意思做偏，document-skill 让文档每次生成都长一个样。"),
        ("apple-motion", "apple-motion", "apple-motion",
         "Apple's iOS/macOS motion, ported 1:1 as three springs you can drop into web, Android, Windows, Flutter or React Native, plus a skill so agents use it properly.",
         "把苹果 iOS/macOS 的动效 1:1 搬出来，三个弹簧，Web、Android、Windows、Flutter、React Native 都能用，还带一个 Skill 教 Agent 正确使用。"),
    ]),
    ("Law × AI", "法学 × AI", [
        ("cn-law-verify", "cn-law-verify", "cn-law-verify",
         "AI models invent legal citations with total confidence. This checks every citation against the official text before it reaches you — 892 regulations, 46,185 articles, kept in sync as the law changes.",
         "AI 回答法律问题时编法条编得理直气壮。这个服务在引用之前先回官方原文核对，库里有 892 部法规、46,185 条条文，法规更新后同步入库。"),
        ("document-skill", "document-skill", "document-skill",
         "Ask an agent for the same document twice and you get two different layouts. Fixed templates, Word and PDF together, and a page-by-page check before delivery.",
         "同一份文档让 Agent 做两次，版式能长两个样。固定模板、Word 和 PDF 双版、交付前逐页验收。"),
        ("resume-skill", "resume-skill", "resume-skill",
         "A bilingual resume skill for any industry or major, written after I had to figure out resumes from scratch myself.",
         "中英双语简历 Skill，全行业、全专业都能用。是我自己从零搞懂简历之后，顺手做出来的。"),
    ]),
    ("Products I run", "我在运营的产品", [
        ("niannian-releases", "Niannian", "念念",
         "An AI roleplay writing tool that actually remembers: long-term memory, phone and desktop in sync, old conversations imported and turned into memory. Live at [nian.songsong.win](https://nian.songsong.win), with paying members.",
         "AI 角色扮演创作工具，聊久了也记得住事，手机和电脑数据同步，旧对话能导入整理成记忆。已经上线 [nian.songsong.win](https://nian.songsong.win)，有人付费在用。"),
        ("wenyin-downloads", "Wenyin", "文隐",
         "Lawyers handle documents they can't just upload somewhere. Wenyin redacts sensitive information on the device itself, before anything is shared with AI. Live at [wenyin.songsong.win](https://wenyin.songsong.win).",
         "律师手里的文档不能随便往网上传。文隐在设备本地把敏感信息抹掉，再分享给 AI，文件不出本机。官网 [wenyin.songsong.win](https://wenyin.songsong.win)。"),
        ("https://brick.songsong.win", "Brick Index", "红砖索引",
         "Campus information at Jiangxi Normal University was scattered everywhere, so I built one index for it — notices, services and a daily briefing, refreshed every day. Live at [brick.songsong.win](https://brick.songsong.win).",
         "江师大的校园信息散得到处都是，我做了一个索引站把它们收拢起来，通知、服务、每日简报都有，每天自动刷新。已上线 [brick.songsong.win](https://brick.songsong.win)。"),
        ("gitgit", "gitgit", "gitgit",
         "I created gitgit to make discovering GitHub projects feel like swiping through a short-video feed. As its creator and maintainer, I lead product design, coordinate AI-assisted development, and iterate on feedback from real users. Official site: [gitgit.songsong.win](https://gitgit.songsong.win).",
         "我发起并上线了 gitgit，把 GitHub 项目发现设计成一屏一个仓库、像刷短视频一样的体验。作为原作者与维护者，我负责产品设计、协调 AI 开发，并根据真实用户反馈持续迭代。官网 [gitgit.songsong.win](https://gitgit.songsong.win)。"),
        ("one-word-photo", "one-word-photo", "one-word-photo",
         "One giant word over an everyday photo, and suddenly it means something. A small skill, in any language.",
         "日常照片配一个大字，突然就有了分量。一个小 Skill，任意语言都能用。"),
    ]),
]
CURATED_REPOS = {p[0] for _, _, ps in CURATED for p in ps}
# Node/proxy-type repos are never shown on the profile and are excluded from
# the totals as well. Add any future repo of that kind here.
EXCLUDED_REPOS = {"xray-nodes", "xray-nodes-pxxl", "shadowrocket"}
# npm package that belongs to a repo (same name unless listed here)
NPM_FOR_REPO = {"dsh-bottom-info-bar": "dsh-bottom-info-bar",
                "dsh-chatgpt-sub": "dsh-chatgpt-sub",
                "gitgit": "dsh-gitgit"}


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
    today = datetime.now(timezone.utc).date()
    by_pkg = {}
    for pkg in packages:
        quoted = urllib.parse.quote(pkg, safe="")
        metadata = get(f"https://registry.npmjs.org/{quoted}")
        # npm can return 404 for dates before a new package exists.
        # Use its registry creation date, not the latest version's release date.
        created = date.fromisoformat(metadata["time"]["created"][:10])
        if created > today:
            raise RuntimeError(f"npm package {pkg} has a future creation date")
        start = max(date(2015, 1, 1), created)
        total = 0
        # Yearly chunks preserve cumulative downloads without exceeding API range limits.
        while start <= today:
            end = min(date(start.year, 12, 31), today)
            total += get(f"https://api.npmjs.org/downloads/point/{start}:{end}/{quoted}")["downloads"]
            start = end + timedelta(days=1)
        by_pkg[pkg] = total
    return by_pkg


def numbers(repo, downloads, lang):
    parts = []
    if repo["stargazers_count"]:
        n = repo["stargazers_count"]
        parts.append(f"{n:,} star" + ("s" if n != 1 else ""))
    if repo["forks_count"]:
        n = repo["forks_count"]
        parts.append(f"{n:,} fork" + ("s" if n != 1 else ""))
    if downloads:
        parts.append(f"{downloads:,} downloads" if lang == "en" else f"{downloads:,} 次下载")
    return f" `{' · '.join(parts)}`" if parts else ""


def projects_section(lang, repos_by_name, downloads_by_repo):
    lines = []
    for cat_en, cat_zh, projects in CURATED:
        lines += [f"### {cat_en if lang == 'en' else cat_zh}", ""]
        for repo_name, name_en, name_zh, desc_en, desc_zh in projects:
            name = name_en if lang == "en" else name_zh
            desc = desc_en if lang == "en" else desc_zh
            if repo_name.startswith("http"):  # website-only main project, no public repo
                lines.append(f"- **[{name}]({repo_name})** — {desc}")
                continue
            repo = repos_by_name.get(repo_name)
            if repo is None:
                raise RuntimeError(f"curated repo {repo_name} not found; refusing to overwrite")
            lines.append(f"- **[{name}]({repo['html_url']})** — {desc}{numbers(repo, downloads_by_repo.get(repo_name, 0), lang)}")
        lines.append("")
    # Main projects only: nothing else is listed, however new it is.
    return "\n".join(lines).rstrip()


def stats_sentence(lang, stats, date):
    if lang == "en":
        return (f"So far that adds up to **{stats['stars']:,} stars**, **{stats['forks']:,} forks** "
                f"and **{stats['downloads']:,} downloads** across my open-source work. "
                f"<sub>Updated {date}</sub>")
    return (f"到现在为止，我的开源项目一共拿到 **{stats['stars']:,} 个 star**、**{stats['forks']:,} 个 fork**，"
            f"被下载了 **{stats['downloads']:,} 次**。<sub>更新于 {date}</sub>")


def patch(path, lang, stats, date, section):
    text = path.read_text()
    text, n = re.subn(r"(<!-- stats:start -->).*?(<!-- stats:end -->)",
                      lambda m: m.group(1) + "\n" + stats_sentence(lang, stats, date) + "\n" + m.group(2),
                      text, flags=re.S)
    if n != 1:
        raise RuntimeError(f"{path.name}: stats markers matched {n} times, expected 1")
    text, n = re.subn(r"(<!-- projects:start -->).*?(<!-- projects:end -->)",
                      lambda m: m.group(1) + "\n" + section + "\n" + m.group(2), text, flags=re.S)
    if n != 1:
        raise RuntimeError(f"{path.name}: projects markers matched {n} times, expected 1")
    path.write_text(text)


def main():
    token = os.environ.get("GITHUB_TOKEN")
    repos = [r for r in all_repos(token) if r["name"] not in EXCLUDED_REPOS]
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
    patch(ROOT / "README.md", "en", stats, date, projects_section("en", repos_by_name, downloads_by_repo))
    patch(ROOT / "README.zh-CN.md", "zh", stats, date, projects_section("zh", repos_by_name, downloads_by_repo))
    print(json.dumps({**stats, "npm_packages": sorted(npm_by_pkg), "date": date,
                      "listed_main_projects": sorted(CURATED_REPOS)},
                     ensure_ascii=False))


if __name__ == "__main__":
    sys.exit(main())
