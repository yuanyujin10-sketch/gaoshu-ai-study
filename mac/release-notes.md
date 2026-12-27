# 高数 AI 学习包 · macOS 未公证版 1.1.8.1

- 版本：1.1.8.1
- 平台：macOS 12 及以上
- 架构：Apple Silicon (arm64) / Intel (x86_64)
- 签名：ad-hoc 签名；**没有** Apple Developer 付费签名，**没有** notarization，**不上** Mac App Store
- Apple 费用：0

## 本次更新

- 界面同步到 1.1.7.5：注册时密保问题（含答案）或 QQ 邮箱至少填一项，用于后续找回密码。
- 登录页「忘记密码？」打开找回密码页，支持密保问题和 QQ 邮箱验证码（网页找回页：`https://viberteach.com/static/recover.html`）。
- 同步 Windows 1.1.8.1 的账号服务改动：密保/QQ 邮箱找回；0.13.3 Android 同步注册规则。
- 保留 Mac 专用的更新检测（`/static/updates/macos.json`）、跨端更新隔离和无分享注册。
- 本版本未包含尚未配置真实短信服务的手机号找回功能。

## 下载文件

- Apple Silicon (arm64)：`GaoshuAI-Mac-1.1.8.1-unsigned-arm64.dmg`
- Intel (x86_64)：`GaoshuAI-Mac-1.1.8.1-unsigned-x86_64.dmg`

每个 DMG 旁有同名 `.sha256` 和 `.manifest.json`，大小与 SHA-256 以构建产物为准；GitHub Release：<https://github.com/yuanyujin10-sketch/gaoshu-ai-study/releases/tag/mac-1.1.8.1>。

## 验证与限制

- 由 GitHub Actions macOS runner 构建；Python 后端测试、DMG 校验、ad-hoc 签名校验按工作流执行。
- 没有 Mac 真机，Gatekeeper 右键放行、WKWebView 兼容性、权限和真实更新弹窗仍需真机验证。
- 语音输入、旧版 `.doc/.ppt` 自动转换仍不可用。
