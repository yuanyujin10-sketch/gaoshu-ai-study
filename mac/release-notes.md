# 高数 AI 学习包 · macOS 未公证版

- 版本：1.1.4（第一版）
- 平台：macOS 12 及以上
- 架构：Apple Silicon (arm64) / Intel (x86_64)，按下载文件名区分
- 签名：本机临时 ad-hoc 签名；**没有** Apple Developer 付费签名，**没有** notarization，**不上** Mac App Store
- Apple 费用：0

## 安装与首次打开

1. 下载对应架构的 DMG，打开后把 `GaoshuAI.app` 拖到“应用程序 / Applications”。
2. 首次打开：在“应用程序”里右键 `GaoshuAI.app` → 打开；或在“系统设置 → 隐私与安全性”里点“仍要打开”。
3. 不要期待“双击即可安装且无警告”；未公证版本一定会触发 Gatekeeper 提示。

## 下载文件

- Apple Silicon (arm64)：`GaoshuAI-Mac-1.1.4-unsigned-arm64.dmg`（280,906,928 字节）
  - SHA-256：`2b9a90c3ebf97215d33e5bc1579130882f9990eee393bb2cc3254a007dc29ab7`
- Intel (x86_64)：`GaoshuAI-Mac-1.1.4-unsigned-x86_64.dmg`（322,249,090 字节）
  - SHA-256：`a450dd18770a12ba2b122001caa6c40b467d886bceaef003880523f9760779d2`

每个 DMG 旁都有 `.sha256` 和 `.manifest.json`；`release-manifest.json` 汇总两个架构和构建来源。

## 验证与限制

已完成（GitHub Actions macOS runner，同一个 run）：

- Python 后端测试 `pytest` 通过（macOS runner）。
- x86_64：构建、ad-hoc 签名校验、后端 `--smoke-test`（`/api/health`、`/api/platform/build`、`/`）、DMG 校验和挂载检查。
- arm64：在 Intel runner 上交叉组装（arm64 Python 运行时 + arm64 wheels + arm64 Swift 启动器），做了架构检查、ad-hoc 签名、DMG 校验和挂载检查；**没有在 Apple Silicon 上启动验证**。

**没有 Mac 真机，以下未验证：**

- 真实 Mac 上的 Gatekeeper 右键放行和“系统设置 → 仍要打开”。
- WKWebView 页面兼容性、文件选择/拖拽/剪贴板、中文输入、窗口缩放。
- 麦克风、屏幕录制、文件访问权限。
- 真实 8100 账号的登录/注册/设备冲突/问卷流程。
- Apple Silicon / Intel 实机运行与系统代理。

## 第一版已知限制

- 没有 Mac 应用内自动更新；请关注本页或 GitHub Release 的新版本。
- 语音输入未随包（界面隐藏语音按钮）。
- 旧版 `.doc/.ppt` 自动转换不可用，请另存为 `.docx/.pptx`。
- 注册仍沿用 8100 的分享流程；Windows 1.1.5 的无分享注册入口目前只对 Windows 客户端开放，Mac 这版尚未同步，后续版本需要跟进。
- 题库截图按需从教材 PDF 生成，首次打开某张截图题会稍慢。
- 账号凭据保存在 macOS 登录钥匙串；API Key 的加密主密钥也在钥匙串，密文存本机数据库。

## 构建来源

- GitHub Actions run `51404912718`，commit `8b8817ddfc91fcbfbffb8c2d867f1add15d0e4c5`。
- 同一个 macOS 26 Intel runner 上依次完成：pytest → x86_64 原生构建与 smoke test → arm64 交叉组装。
- 2026-12 GitHub 免费 macOS runner 有容量排队，之前的并行任务有被取消的情况；最终发布使用这次成功运行的两个架构产物。
