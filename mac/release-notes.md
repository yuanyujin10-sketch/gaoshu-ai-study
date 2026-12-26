# 高数 AI 学习包 · macOS 未公证版 1.1.8

- 版本：1.1.8
- 平台：macOS 12 及以上
- 架构：Apple Silicon (arm64) / Intel (x86_64)
- 签名：ad-hoc 签名；**没有** Apple Developer 付费签名，**没有** notarization，**不上** Mac App Store
- Apple 费用：0

## 本次更新

- 同步 Windows 1.1.8 的账号服务健康检查：启动连接账号服务时放宽超时并重试，减少首次冷启动误报。
- 同步 Windows 1.1.7 / 1.1.7.2：界面静态资源热更新、登录/注册/忘记密码表单互斥修复、版本号动态读取。
- 同步 Windows 1.1.7 的教材包增量更新：题库、页图、知识点、速成讲义等内容可以独立更新。
- 保留 Mac 专用的更新检测（`/static/updates/macos.json`）、跨端更新隔离和无分享注册。
- 本版本未包含尚未配置真实短信服务的手机号找回功能。

## 下载文件

- Apple Silicon (arm64)：`GaoshuAI-Mac-1.1.8-unsigned-arm64.dmg`（282,994,124 字节，约 270 MB）
  - SHA-256：`746d43ec1c529fed98cd4ba37c7c9036eeb808138a52dd4284f2349e528ab9a7`
- Intel (x86_64)：`GaoshuAI-Mac-1.1.8-unsigned-x86_64.dmg`（320,254,425 字节，约 305 MB）
  - SHA-256：`1d412e1abded13d4dc1578dab8a3e74faf19233992b27041a9577f6cccc2bf2f`

每个 DMG 旁有同名 `.sha256` 和 `.manifest.json`；GitHub Release：<https://github.com/yuanyujin10-sketch/gaoshu-ai-study/releases/tag/mac-1.1.8>。

## 验证与限制

- 由 GitHub Actions macOS runner 构建；Python 后端测试、DMG 校验、ad-hoc 签名校验按工作流执行。
- 没有 Mac 真机，Gatekeeper 右键放行、WKWebView 兼容性、权限和真实更新弹窗仍需真机验证。
- 语音输入、旧版 `.doc/.ppt` 自动转换仍不可用。
