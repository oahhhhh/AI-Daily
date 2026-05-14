"""
AI Daily 打分器
读取 data/raw.json → 计算分数 → 输出 Top 10 到 data/daily.json
"""
import json
import math
import os
from datetime import datetime, timezone
from collections import Counter

# ============ 关键词权重（agent / 应用导向）============
HIGH_VALUE_KEYWORDS = {
    # === Agent 核心 ===
    "agent": 8, "agents": 8, "agentic": 9, "multi-agent": 9, "multi agent": 9,
    "autonomous": 7, "orchestrat": 7, "subagent": 8, "sub-agent": 8,
    "agent harness": 9, "agent framework": 9, "agent gateway": 8,
    "智能体": 8, "代理": 6,

    # === AI 应用 & 工具 ===
    "claude code": 8, "cursor": 6, "copilot": 5, "devin": 7, "codex": 6,
    "coding agent": 9, "coding assistant": 7, "browser agent": 8,
    "computer use": 8, "tool use": 7, "tool-use": 7, "tool calling": 7, "function call": 6,
    "mcp": 8, "model context protocol": 9, "skill": 6, "skills": 6,
    "rag": 6, "retrieval": 4, "memory": 5,
    "workflow": 5, "automation": 5, "pipeline": 4,

    # === 模型发布 ===
    "release": 4, "launch": 4, "open source": 5, "open-source": 5, "开源": 5, "发布": 4,
    "deepseek": 5, "qwen": 5, "kimi": 5, "glm": 5, "llama": 4,
    "gemini": 3, "gpt": 3, "claude": 4, "anthropic": 5, "openai": 4, "文心": 3,

    # === 突破信号 ===
    "first": 3, "breakthrough": 4, "novel": 3, "sota": 3,
    "首次": 3, "突破": 3, "超越": 3,

    # === reasoning ===
    "reasoning": 4, "planning": 5, "swe-bench": 6,

    # === 降权 ===
    "ransom": -2, "phishing": -3, "ipo": -3,
    "融资": -2, "营收": -3, "估值": -2,
}

LOW_VALUE_PENALTY = {
    "tutorial": -3, "how to": -3, "guide": -2,
    "top 10": -3, "top ten": -3, "list of": -3,
}

SOURCE_WEIGHT = {
    "Hacker News": 1.0,
    "GitHub Trending": 1.15,
    "arXiv cs.AI": 0.85, "arXiv cs.LG": 0.85, "arXiv cs.CL": 0.85,
    "r/LocalLLaMA": 0.95, "r/MachineLearning": 0.95,
    "量子位": 1.0, "机器之心": 1.05, "InfoQ AI": 0.95,
}

CATEGORY_WEIGHT = {
    "model_release": 1.1,
    "research": 1.0,
    "paper": 0.9,
    "product": 1.3,
    "open_source": 1.4,
    "news": 0.7,
    "industry": 0.6,
    "discussion": 0.8,
}


def detect_category(item):
    """从标题/摘要推断类别（爬虫给的 category 是粗分类）"""
    text = (item["title"] + " " + item.get("summary", "")).lower()
    src = item.get("source", "")

    if "arxiv" in src.lower():
        return "paper"
    if src == "GitHub Trending":
        return "open_source"
    if any(k in text for k in ["release", "launch", "发布", "open source", "开源", "v1", "v2", "v3", "v4", "v5"]):
        if any(k in text for k in ["agent", "framework", "sdk", "tool", "mcp", "platform"]):
            return "product"
        if any(k in text for k in ["model", "llm", "gpt", "claude", "qwen", "deepseek", "llama", "gemini"]):
            return "model_release"
        return "open_source"
    if "reddit.com" in item.get("url", "") or src.startswith("r/"):
        return "discussion"
    return item.get("category", "news")


def score_item(item):
    text = (item["title"] + " " + item.get("summary", "")).lower()

    keyword_score = 0
    matched = []
    for kw, w in HIGH_VALUE_KEYWORDS.items():
        if kw in text:
            keyword_score += w
            matched.append(kw)
    for kw, w in LOW_VALUE_PENALTY.items():
        if kw in text:
            keyword_score += w

    # 热度 log 归一
    points = item.get("points", 0) or 0
    comments = item.get("comments", 0) or 0
    heat_score = math.log1p(points) * 1.5 + math.log1p(comments) * 1.0

    # 时效（越新分数越高）
    try:
        days_old = (datetime.now(timezone.utc).date() -
                    datetime.strptime(item["published"], "%Y-%m-%d").date()).days
        recency = max(0, 5 - days_old) * 0.4
    except Exception:
        recency = 0

    # 重新推断类别
    cat = detect_category(item)
    item["category"] = cat

    src_w = SOURCE_WEIGHT.get(item.get("source", ""), 0.8)
    cat_w = CATEGORY_WEIGHT.get(cat, 1.0)

    total = (keyword_score + heat_score + recency) * src_w * cat_w
    item["_score"] = round(total, 2)
    item["_matched"] = matched[:5]
    return item


def main():
    with open("data/raw.json", encoding="utf-8") as f:
        raw = json.load(f)
    items = raw["items"]
    print(f"==> Scoring {len(items)} items...")

    scored = [score_item(it) for it in items]
    scored.sort(key=lambda x: x["_score"], reverse=True)

    # 多样性：每来源最多 3 条
    src_count = Counter()
    top = []
    for it in scored:
        src = it["source"].split(" / ")[0]
        if src_count[src] < 3:
            top.append(it)
            src_count[src] += 1
        if len(top) == 10:
            break

    out = {
        "date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_crawled": len(items),
        "top10": top,
    }
    os.makedirs("data", exist_ok=True)
    with open("data/daily.json", "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    print(f"\n==> Top 10:")
    for i, it in enumerate(top, 1):
        print(f"  {i:2d}. [{it['_score']:5.1f}] [{it['source'][:18]:18s}] {it['title'][:55]}")
    print(f"\n==> Wrote data/daily.json")


if __name__ == "__main__":
    main()
