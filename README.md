# 高数 AI 学习包

高数学习相关的 AI 小工具合集。

- 仓库：<https://github.com/yuanyujin10-sketch/gaoshu-ai-study>（公开）
- 主分支：`main`

## 协作方式

两个人小项目，直接在 `main` 上提交即可；改动大或不确定时可以开分支。

### 第一次拉取

```bash
git clone https://github.com/yuanyujin10-sketch/gaoshu-ai-study.git
```

### 日常同步

```bash
git pull
git add .
git commit -m "说明这次改了什么"
git push
```

拉取前先 `git pull`，避免两边同时改同一处产生冲突。

## 目录

- `教材/` — 高等数学教材与习题解答 PDF
- `AI炼化/` — 给内置 AI 炼化用的 Markdown 资料（教材、习题全解、速成课全稿）
- `docs/` — 项目文档，其中 [产品规划](docs/产品规划.md) 记录了目前的整体规划

## 约定

- 不提交 `.venv/`、`node_modules/`、`dist/`、`build/` 等（见 `.gitignore`）
- 大文件（视频、模型权重）不要直接进 Git；教材 PDF 已放在 `教材/`
- 提交信息写清楚改了什么
