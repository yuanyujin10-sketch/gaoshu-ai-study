# 高数 AI 学习包 · macOS 未公证版

- 版本：1.1.4
- 构建：GitHub Actions macOS runner
- 架构：Apple Silicon (arm64) / Intel (x86_64)，按下载文件名区分
- 构建方式：x86_64 原生构建并跑后端 smoke test；arm64 在 Intel runner 上交叉组装（`smoke_tested=false`），没有在 Apple Silicon 上启动过
- 签名：本机临时 ad-hoc 签名；**没有** Apple Developer 付费签名，**没有** notarization
- 分发：未公证 DMG，不上 Mac App Store

## 安装与首次打开

1. 下载对应架构的 DMG，打开后把 `GaoshuAI.app` 拖到“应用程序”。
2. 首次打开：在“应用程序”里右键 `GaoshuAI.app` → 打开；或在“系统设置 → 隐私与安全性”里点“仍要打开”。
3. 不要期待“双击即可安装且无警告”；未公证版本一定会触发 Gatekeeper 提示。

## 已做的自动验证

- macOS runner 上运行 Python 后端测试。
- 构建 `GaoshuAI.app`，内置独立 CPython 运行时、Web UI、知识库/题库 JSON 和教材 PDF。
- ad-hoc 签名并用 `codesign --verify` 校验结构。
- `--smoke-test` 启动内置 Python + FastAPI，检查 `/api/health`、`/api/platform/build`、`/`。
- `hdiutil verify` 校验 DMG，挂载后检查 App 可执行文件。

## 尚未在真实 Mac 验证

- Gatekeeper 右键放行/系统设置放行流程。
- WKWebView 页面兼容性、文件选择、拖拽、剪贴板、窗口缩放。
- Apple Silicon / Intel 真机运行。
- 麦克风、屏幕录制、文件访问权限。
- 真实 8100 账号登录/注册/设备冲突/问卷流程。
- 键盘快捷键、中文输入法、系统代理下的 AI 请求。

## 已知限制

- 没有 Mac 自动更新；请关注本页新版本。
- 语音输入未随包（界面隐藏语音按钮）。
- 旧版 `.doc/.ppt` 转换不可用，请另存为 `.docx/.pptx`。
- 注册仍沿用当前 8100 账号服务的分享流程；Windows 1.1.5 的无分享注册改完后，Mac 需要同步跟进。
- 题库截图按需从教材 PDF 生成，首次打开某张截图题会稍慢。
