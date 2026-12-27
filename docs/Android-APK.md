# Android 本地 APK

## 目标

在现有 Windows 本地版（Python/FastAPI + 静态网页）的基础上，交付功能基本一致的 Android 本地 APK：

- 内容、题库、教材、Python/FastAPI 后端和用户数据在手机本地运行。
- 账号登录/注册、分享与问卷门槛、公告更新和用户主动 AI 调用可以联网。
- 不是在线薄客户端，也不是仅把网页套一层浏览器壳。
- 第一阶段直接发可安装 APK，不以上架应用商店为目标。
- iOS 暂不做；Mac 视进度另议。

## 固定规则

**每次 Windows 功能改动或 bug 修复完成后，必须同步实现 Android APK 版本并做功能回归。**  
不能只发 Windows；如果某个 Windows 专属能力在 Android 上暂时无法等价实现，必须在本文件记录。

## 技术路线

候选路线是 Android 原生外壳（Kotlin/Java）+ WebView + 内嵌 Python 运行时（Chaquopy 或等效方案），启动本地 FastAPI 服务，复用现有网页和大部分 Python 业务逻辑。

待验证的关键项：

1. Android 工具链：JDK 17、Android SDK、Gradle、APK 打包。
2. Python 嵌入：FastAPI、uvicorn、SQLite 在 Android 上启动。
3. 原生依赖：OpenCV、ONNX Runtime、PyMuPDF、pypdfium2、Vosk 等是否有 Android 可用的替代或移植。
4. 内容资源：约 492MB 的题库/教材/知识库如何放进 APK、首次启动解压和存储占用。
5. 系统接口：本地文件选择、PDF 显示/下载、麦克风、语音识别、后台生命周期。
6. 账号与安全：主机账号、单设备、注册分享/问卷、API Key 安全存储。
7. 包体与更新：APK 体积、下载/安装、版本号和更新方式。

## 当前状态

- 2026-12-21：项目已登记 Android 本地 APK 长期任务；尚未完成工具链安装或最小 APK。
- 当前 Windows 版本：v1.1.8.1；安装器主下载源已改为主机镜像 `https://viberteach.com/downloads/`。
- Android 第一目标：先完成“能安装、能打开、本地 Python 服务能启动”的最小 APK，再逐项接入功能。

## 构建与测试记录

后续每次构建记录版本、命令、APK 路径、大小、SHA-256 和真机测试结果。

## 功能对照清单

后续按 Windows 版本功能逐项核对，至少包括：

- 账号注册/登录、设备限制、注册分享和问卷门槛
- API Key 配置、验证、加密保存
- 考情分析、资料上传、历史分析
- 复习计划、学习日志、学习报告
- 速成课、课本、题库、抽题、模拟卷
- AI 老师、AI 客服、反馈
- 语音输入
- 本地数据目录、更新、卸载/数据保留

## Windows 1.1.8 同步说明（2026-12-27）

Windows 1.1.8 修复的是 Windows 客户端访问主机账号服务 `/account-api` 时首次健康检查 6 秒超时误报的问题；Android 0.13.1 的注册/登录使用本机 `platform.py` 中的本地账号库，不经过该主机健康检查，因此不需要新增 APK 版本。Android 端仍保持 0.13.1；主线账号同步只走 `android_cloud` 的 `/api/android/accounts` 镜像，和这次修复的链路不同。

## AI 公式渲染同步（2026-12-27）

AI 返回的 `\(...\)` / `\[...\]` 在 Windows/Mac/Android 前端都曾原样显示。三端已同时支持 `$`、`$$`、`\(...\)`、`\[...\]` 四种公式分隔符，并同步强化 AI 提示词。Windows/Mac 通过界面热更新 `1.1.7.3` 下发；Android 发布 `0.13.2`（versionCode 24），保留 0.13.1 的全部扫描功能。

## 注册密保/QQ 邮箱与找回页同步（2026-12-27）

Windows 1.1.8.1 与 Android 0.13.3（versionCode 25）都已把注册规则改为：密保问题（问题 + 答案）与 QQ 邮箱至少填一项。后端和注册页同时校验；只填问题不填答案、或只填答案不填问题会被拒绝。

- Windows 安装包 1.1.8.1 随包界面 1.1.7.6；线上 UI 热更新仍为 1.1.7.5，供 1.1.8 旧引擎使用。
- 平台模式登录页「忘记密码？」打开找回密码页（`https://viberteach.com/static/recover.html`，密保问题 / QQ 邮箱验证码）。
- Android APK：`dist/GaoshuAI-Android-0.13.3-release.apk`，354,663,335 字节，SHA-256 `0f35f544df1e529dac48c1fac4de5a026f1ed8e54a9aeba4f8a9fc62a58bc4aa`；GitHub Release `android-0.13.3`，下载页 `https://viberteach.com/static/intro/android-0.13.3.html`。
- Android 本地账号联网同步到 8100 后可用网页找回密码；纯本地、未同步账号仍以密保问题找回为主；只填邮箱且从未同步的本地账号暂时无法通过邮箱找回。
- Android 0.13.3 本轮只完成构建、签名、版本校验，未在 Android 真机上重新做完整回归。
