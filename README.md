# 高数 AI 学习包

高数应考 AI 学习工具：基于《高等数学（同济第七版·上册）》教材、习题全解与速成课书面稿，提供考点体系、考情复习计划、资料突击分析、速成课讲解、搜题与内置 AI 问答，并带账号体系与收费/邀请/降价机制。

- 仓库：<https://github.com/yuanyujin10-sketch/gaoshu-ai-study>（公开）
- 主分支：`main`

## 快速开始（Windows）

1. 安装 Python 3.10+（推荐 3.13）。
2. 双击 `update.cmd` 安装依赖。
3. 双击 `start.cmd`，打开 <http://127.0.0.1:8000>。
4. 注册账号（**第一个注册的账号自动成为管理员**）。
5. 到「我的 API Key」配置 API Key（默认 DSH / DeepSeek，OpenAI 兼容）。没有 Key 的话，先双击 `一键配置API.cmd`（前置助手），再回网页点「一键导入」。

> 未配置 API Key 时：考点体系、速成课阅读、资料分析的离线关键词兜底、搜题的离线考点命中仍可用；AI 讲解、精准分析、解题步骤需要 Key。

## 功能对应产品规划

| 规划 | 状态 | 说明 |
|---|---|---|
| 内置 AI（教材→MD→skill） | ✅ | `AI炼化/` 下三份 md 自动解析为知识库，`skills/内置AI.md` 作为系统提示词，检索增强作答（无需向量库/额外模型） |
| 考点体系 | ✅ | 7 章 46 节多层分类；每节配教材知识点整理 + 习题全解常考题型 + 速成课要点 |
| 考情定向复习 | ✅ | 选考点 / 填考情 → AI 生成复习计划（已去掉考试日期/日历）；可保存、查看、删除 |
| 资料上传分析 | ✅（并入「考情复习计划」页面） | 支持 .md .txt .pdf .docx .pptx → 提取文本 → AI 找考点 + 突击清单；识别到的考点自动勾选到计划，也可手动选择考点；无 Key 时关键词兜底 |
| 速成课 | ✅ / 部分 | 12 讲书面稿讲义化排版（侧边目录 + 按知识点拆卡片 + 题型/方法/易错/小结标签；不显示原课程来源与原视频时间段）+ AI 讲解；**视频分镜脚本仅管理员（创作者）可见/可用**；**视频成片**需后续录制/渲染 |
| 多模态搜题 | ✅（需视觉模型） | 图片 → 视觉模型转文字 → 判断考点 + 做题思路；需在「我的 API Key」填写支持识图的模型 |
| 账号 / 找回密码 / 改密码 | ✅ | 注册、登录、密保问题找回、修改密码 |
| 单设备登录 | ✅ | 同一账号同时只允许一个会话；新设备登录会提示并强制下线旧设备 |
| 防转售 | 部分 | 账号 + API Key 都在服务端、浏览器不落地 Key、单设备限制；软件是网页应用，代码可复制，靠服务端口令与账号体系约束，建议统一部署在小主机 |
| 一键注册充值助手 | ✅ / 部分 | 打开注册/充值页 + 校验 + 保存；注册与支付本身仍需在服务商页面完成 |
| 收费 / 小白鼠免费 / 推销降价 / 建议降价 | ✅ | 套餐、0 元内测版、邀请码、建议采纳奖励、兑换码、管理员确认订单；**未接入在线支付** |
| 学习模式 | 暂缓 | 首页占位 |

## 目录

- `app/` — 后端（FastAPI + SQLite）与前端静态页面 `app/static/`
- `AI炼化/` — 内置 AI 的三份 Markdown 资料
- `skills/内置AI.md` — 内置 AI 的 skill 提示词
- `tools/` — `build_kb.py` 构建知识库；`api_key_wizard.py` 一键 Key 助手；`manage.py` 管理 CLI
- `tests/` — pytest 测试（`python -m pytest tests -q`）
- `data/` — 运行数据（数据库、知识库缓存、加密密钥等），已 `.gitignore`
- `docs/实现说明.md` — 实现、部署、配置与限制说明
- `docs/产品规划.md` — 规划原文 + 实现状态
- `教材/` — 原始 PDF
- `start.cmd` / `update.cmd` / `一键配置API.cmd`
- `requirements.txt` / `.env.example`

## 部署到小主机

- 小主机（Tailscale `100.84.198.61`）上：同步本项目 → `python -m pip install -r requirements.txt` → `python -m uvicorn app.main:app --host 0.0.0.0 --port 8000`
- 用 Tailscale 地址访问 `http://100.84.198.61:8000`（仅私有 tailnet 可见；不要直接裸露公网，密码明文传输需加 HTTPS/反代）
- 数据都在 `data/`，备份这个目录；`data/secret.key` 丢失后已存的 API Key 无法解密（重新填即可），用户密码仍可登录
- 详细说明见 [docs/实现说明.md](docs/实现说明.md)

## 配置（可选）

复制 `.env.example` 为 `.env` 后修改，常用项：

- `DSH_BASE_URL` / `DSH_DEFAULT_MODEL` / `DSH_SIGNUP_URL` / `DSH_RECHARGE_URL`：默认服务商 DSH 的 OpenAI 兼容接口（默认按 DeepSeek 官方预置；如 DSH 有专用地址改这里）
- `GAOSHU_REQUIRE_PLAN=1`：开启付费墙（AI 功能需要有效套餐；默认关闭，内测全功能可用）
- `GAOSHU_DATA_DIR`：数据目录
- `GAOSHU_SECRET_KEY`：加密主密钥（默认自动生成到 `data/secret.key`）
- 定价与减免上限在 `data/pricing.json`（首次启动生成，可改；示例价格 19.9 / 49.9 元待定）

## 约定

- 不提交 `.venv/`、`node_modules/`、`dist/`、`build/`、`data/` 等（见 `.gitignore`）
- 大文件不要直接进 Git；教材 PDF 已在 `教材/`
- 提交信息写清楚改了什么
