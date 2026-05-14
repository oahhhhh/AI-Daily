# AI Daily

一个每天自动抓取并筛选 Agent / AI 应用 / 开源工具链头条的静态站。
完全跑在 GitHub Actions 上，零成本，无服务器。

## 在做什么

每天北京时间 08:00：

1. **爬** Hacker News (Algolia API) + GitHub Trending + arXiv + Reddit + 国内 RSS
2. **打分**（规则引擎，agent/应用关键词重权）
3. **挑** Top 10（带多样性约束：每来源最多 3 条）
4. **渲染** HTML 静态页
5. **部署** 到 GitHub Pages

## 本地测试

```bash
pip install -r requirements.txt

python scripts/crawler.py   # → data/raw.json
python scripts/score.py     # → data/daily.json
python scripts/render.py    # → site/index.html

# 本地预览
python -m http.server 8000 -d site
# 打开 http://localhost:8000
```

## 项目结构

```
.
├── .github/workflows/daily.yml   # cron 定时任务
├── scripts/
│   ├── crawler.py                # 五合一爬虫
│   ├── score.py                  # 规则打分
│   └── render.py                 # Jinja2 渲染
├── templates/
│   └── daily.html.j2             # HTML 模板
├── data/                         # 运行时生成
│   ├── raw.json
│   └── daily.json
├── site/                         # 渲染产物（GitHub Pages 上传）
│   ├── index.html
│   └── daily.json
└── requirements.txt
```

## 调参

打分逻辑在 `scripts/score.py`：

- `HIGH_VALUE_KEYWORDS`：关键词加权
- `LOW_VALUE_PENALTY`：负权关键词（教程、Top 榜单等）
- `SOURCE_WEIGHT`：按来源权重
- `CATEGORY_WEIGHT`：按类别权重

改完直接 push，下次 cron 自动用新规则。
