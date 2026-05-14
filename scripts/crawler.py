"""
AI Daily 爬虫 (v3)
- v2 修复：arXiv SSL + GitHub Trending 解析
- v3 修复：arXiv 请求间隔 / Reddit 用浏览器 UA + old.reddit.com
"""
import json
import re
import ssl
import time
import os
from datetime import datetime, timezone
from urllib.parse import quote
import urllib.request
import certifi
import feedparser

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 AIDaily/1.0"
BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
TIMEOUT = 25

_SSL_CTX = ssl.create_default_context(cafile=certifi.where())


def fetch(url, timeout=TIMEOUT, ua=UA, accept=None):
    headers = {
        "User-Agent": ua,
        "Accept": accept or "application/json, text/html, application/rss+xml, */*",
        "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8",
    }
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout, context=_SSL_CTX) as r:
        return r.read().decode("utf-8", errors="ignore")


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def fetch_hn():
    items = []
    keywords = ["AI", "LLM", "agent", "GPT", "Claude", "Gemini", "MCP", "RAG"]
    seen = set()
    cutoff = int(time.time()) - 48 * 3600
    for kw in keywords:
        try:
            url = (
                f"https://hn.algolia.com/api/v1/search?"
                f"query={quote(kw)}&tags=story"
                f"&numericFilters=created_at_i>{cutoff}"
                f"&hitsPerPage=25"
            )
            data = json.loads(fetch(url))
            for h in data.get("hits", []):
                oid = h.get("objectID")
                if oid in seen or not h.get("title"):
                    continue
                seen.add(oid)
                items.append({
                    "title": h["title"].strip(),
                    "url": h.get("url") or f"https://news.ycombinator.com/item?id={oid}",
                    "source": "Hacker News",
                    "category": "news",
                    "points": h.get("points") or 0,
                    "comments": h.get("num_comments") or 0,
                    "published": (h.get("created_at") or now_iso())[:10],
                    "summary": "",
                })
        except Exception as e:
            print(f"  [HN/{kw}] error: {e}")
    print(f"  Hacker News: {len(items)} items")
    return items


def fetch_github_trending():
    items = []
    try:
        html = fetch("https://github.com/trending?since=daily")
        blocks = html.split('<article class="Box-row">')[1:]
        if not blocks:
            print(f"  [GitHub] 警告：没找到 article 块")
            return items

        for block in blocks:
            block = block.split('</article>')[0]
            m = re.search(r'<a[^>]+href="(/[^/"]+/[^/"]+)"', block)
            if not m:
                continue
            href = m.group(1).strip()
            name = href.lstrip("/")

            desc_m = re.search(
                r'<p[^>]*class="[^"]*col-9[^"]*"[^>]*>(.*?)</p>',
                block, flags=re.DOTALL,
            )
            desc = re.sub(r"<[^>]+>", "", desc_m.group(1)).strip() if desc_m else ""

            stars_m = re.search(r'([\d,]+)\s*stars\s*today', block, flags=re.IGNORECASE)
            stars_today = int(stars_m.group(1).replace(",", "")) if stars_m else 0

            lang_m = re.search(r'<span itemprop="programmingLanguage">([^<]+)</span>', block)
            lang = lang_m.group(1).strip() if lang_m else ""

            text = (name + " " + desc).lower()
            if not any(kw in text for kw in [
                "ai", "llm", "agent", "gpt", "claude", "model", "neural",
                "rag", "mcp", "prompt", "diffusion", "transformer",
                "deep", "openai", "anthropic", "embed",
            ]):
                continue

            items.append({
                "title": name,
                "url": f"https://github.com{href}",
                "source": "GitHub Trending",
                "category": "open_source",
                "points": stars_today,
                "comments": 0,
                "published": now_iso()[:10],
                "summary": desc,
                "language": lang,
            })
    except Exception as e:
        print(f"  [GitHub] error: {e}")
    print(f"  GitHub Trending: {len(items)} items")
    return items


def fetch_arxiv():
    """arXiv 官方要求请求间隔 ≥3 秒"""
    items = []
    cats = ["cs.AI", "cs.LG", "cs.CL"]
    for i, cat in enumerate(cats):
        try:
            url = (
                f"https://export.arxiv.org/api/query?"
                f"search_query=cat:{cat}"
                f"&sortBy=submittedDate&sortOrder=descending"
                f"&max_results=20"
            )
            feed = feedparser.parse(fetch(url))
            for e in feed.entries:
                pub = e.get("published", now_iso())[:10]
                items.append({
                    "title": e.title.replace("\n", " ").strip(),
                    "url": e.link,
                    "source": f"arXiv {cat}",
                    "category": "paper",
                    "points": 0,
                    "comments": 0,
                    "published": pub,
                    "summary": e.get("summary", "").replace("\n", " ").strip()[:400],
                    "authors": ", ".join([a.name for a in e.get("authors", [])][:3]),
                })
        except Exception as ex:
            print(f"  [arXiv/{cat}] error: {ex}")
        if i < len(cats) - 1:
            time.sleep(3.5)
    print(f"  arXiv: {len(items)} items")
    return items


def fetch_reddit():
    """用浏览器 UA + old.reddit.com 子域降低 403 概率"""
    items = []
    for sub in ["MachineLearning", "LocalLLaMA"]:
        try:
            url = f"https://old.reddit.com/r/{sub}/top.json?t=day&limit=25"
            raw = fetch(url, ua=BROWSER_UA, accept="application/json")
            data = json.loads(raw)
            for child in data.get("data", {}).get("children", []):
                p = child.get("data", {})
                if p.get("stickied") or not p.get("title"):
                    continue
                pub = datetime.fromtimestamp(
                    p.get("created_utc", 0), timezone.utc
                ).isoformat()[:10]
                items.append({
                    "title": p["title"].strip(),
                    "url": p.get("url_overridden_by_dest") or
                           f"https://reddit.com{p.get('permalink','')}",
                    "source": f"r/{sub}",
                    "category": "discussion",
                    "points": p.get("score") or 0,
                    "comments": p.get("num_comments") or 0,
                    "published": pub,
                    "summary": (p.get("selftext") or "")[:300],
                })
            time.sleep(2)
        except Exception as e:
            print(f"  [Reddit/{sub}] error: {e}")
    print(f"  Reddit: {len(items)} items")
    return items


def fetch_cn_media():
    items = []
    feeds = [
        ("机器之心", "https://www.jiqizhixin.com/rss"),
        ("量子位",   "https://www.qbitai.com/feed"),
        ("InfoQ AI", "https://www.infoq.cn/feed.xml"),
    ]
    for name, url in feeds:
        try:
            feed = feedparser.parse(fetch(url))
            for e in feed.entries[:20]:
                pub = (e.get("published") or e.get("updated") or now_iso())[:10]
                items.append({
                    "title": e.get("title", "").strip(),
                    "url": e.get("link", ""),
                    "source": name,
                    "category": "news",
                    "points": 0,
                    "comments": 0,
                    "published": pub,
                    "summary": re.sub(r"<[^>]+>", "", e.get("summary", ""))[:300].strip(),
                })
        except Exception as ex:
            print(f"  [{name}] error: {ex}")
    print(f"  CN Media: {len(items)} items")
    return items


def main():
    print(f"==> AI Daily Crawler · {now_iso()}")
    all_items = []
    all_items += fetch_hn()
    all_items += fetch_github_trending()
    all_items += fetch_arxiv()
    all_items += fetch_reddit()
    all_items += fetch_cn_media()

    seen, dedup = set(), []
    for it in all_items:
        u = it.get("url", "").strip().rstrip("/")
        if u and u not in seen:
            seen.add(u)
            dedup.append(it)

    os.makedirs("data", exist_ok=True)
    out_path = "data/raw.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump({
            "generated_at": now_iso(),
            "count": len(dedup),
            "items": dedup,
        }, f, ensure_ascii=False, indent=2)
    print(f"\n==> Wrote {len(dedup)} unique items to {out_path}")
    return dedup


if __name__ == "__main__":
    main()