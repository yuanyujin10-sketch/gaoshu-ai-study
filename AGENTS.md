# 项目约定：Windows 本地版 + Android 本地 APK

从 2026-12-21 起，本项目同时维护 Windows 本地版和 Android 本地 APK。

## 固定发布规则

1. **每次 Windows 功能改动，都要同步到 Android APK。** 新功能、交互改动、bug 修复、账号/门槛/API Key 逻辑、安装与配置变化，都要在 Android 端实现并验证，不能只发 Windows。
2. Android 版本以本地 APK 为目标：内容、题库、教材、Python/FastAPI 后端和用户数据在手机本地；账号服务、注册分享/问卷、公告更新和用户主动 AI 调用可以联网。
3. Android 端要对照 Windows 本地版做功能回归；Windows 清单和 Android 清单都要更新。
4. 发布前必须确认：Windows 和 Android 的版本/修复状态一致；若 Android 暂时无法同步某个 Windows 专属能力（例如 Windows 旧版 `.doc/.ppt` COM 转换），必须在 `docs/Android-APK.md` 明确记录原因、替代方案和用户可见行为。
5. iOS 暂不做；Mac 以未公证 DMG 为第一版目标（`feature/mac-unsigned`，GitHub Actions macos runner），不做 Apple 付费签名/公证/App Store。

## 当前实现目标

- Windows 主版本：v1.1.4（安装器主源为 `https://viberteach.com/downloads/`）。
- Android：优先做可直接安装的本地 APK；不以上架商店为第一阶段目标。
- Mac：未公证 DMG MVP，Swift/AppKit + WKWebView 外壳，随包 CPython，无 Apple 开发者费用；详见 `docs/Mac-未公证.md`。
- 开发目录：`android/`；详细状态、构建命令和功能对照看 `docs/Android-APK.md`。

## 其他约定

- 继续遵守 D 盘落盘约定。
- 现有主机 8000 网站/下载、GitHub Release 可联动；8100 账号服务、Tunnel、Cloudflare、DNS 在未明确授权时不主动改。
- 不要删除用户数据目录；测试和发布前保留既有用户数据。
