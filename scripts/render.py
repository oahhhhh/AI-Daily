"""
AI Daily 渲染器
读取 data/daily.json + templates/daily.html.j2 → 输出 site/index.html
"""
import json
import os
from datetime import datetime
from jinja2 import Environment, FileSystemLoader, select_autoescape

CATEGORY_LABEL = {
    "open_source": "开源", "product": "产品", "model_release": "模型",
    "discussion": "讨论", "research": "研究", "paper": "论文",
    "news": "新闻", "industry": "行业",
}


def fmt_heat(it):
    p = it.get("points", 0) or 0
    c = it.get("comments", 0) or 0
    if p == 0 and c == 0:
        return ""
    if p > 10000:
        return f" · ★ {p/1000:.0f}K"
    if c > 0:
        return f" · ▲ {p} ▼ {c}"
    return f" · ▲ {p}"


def main():
    with open("data/daily.json", encoding="utf-8") as f:
        data = json.load(f)

    env = Environment(
        loader=FileSystemLoader("templates"),
        autoescape=select_autoescape(["html"]),
    )
    tmpl = env.get_template("daily.html.j2")

    gen_at = data.get("generated_at", "")
    short = gen_at.replace("T", " ").split(".")[0] + " UTC" if gen_at else ""

    html = tmpl.render(
        date=data["date"],
        total_crawled=data["total_crawled"],
        top10=data["top10"],
        generated_at_short=short,
        label=CATEGORY_LABEL,
        heat=fmt_heat,
    )

    os.makedirs("site", exist_ok=True)
    out_path = "site/index.html"
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html)

    # 同时拷贝 JSON 供别处使用
    with open("site/daily.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    # 加 .nojekyll，让 GitHub Pages 不要走 Jekyll 处理
    with open("site/.nojekyll", "w") as f:
        f.write("")

    print(f"==> Rendered {out_path} ({len(html):,} bytes)")


if __name__ == "__main__":
    main()
