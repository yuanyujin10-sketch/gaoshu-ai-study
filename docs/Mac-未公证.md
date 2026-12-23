# macOS 未公证 DMG（MVP）

> 状态：构建流程已加入；实际构建结果、文件大小和 SHA-256 以 GitHub Actions 运行记录和 Release 为准。  
> 原则：不交 Apple Developer 费用、不做 notarization、不上 Mac App Store、不做 iOS。

## 目标与范围

第一版目标是能在 Mac 上启动、打开 Web UI、使用 8100 平台账号登录、打开基础 AI 老师/题库/课本页面的未公证 DMG。

已按交接文档实现：

- 新建 Swift/AppKit + WKWebView 外壳，启动内置 Python FastAPI 后端，等待本地端口可用后加载 `http://127.0.0.1:<port>/`。
- 关闭窗口/退出应用时停止 Python 子进程；另加父进程 watchdog，外壳被强杀后后端也会退出。
- 随包独立 CPython（python-build-standalone）、后端依赖、Web UI、题库/知识库 JSON、教材 PDF。
- 首次启动把题库/知识库 JSON 复制到 `~/Library/Application Support/GaoshuAI/data`，不覆盖已有用户数据库。
- macOS 账号凭据写入登录 Keychain（`GAOSHU_KEYCHAIN=1`）；API Key 的 Fernet 主密钥也存 Keychain，密文存本地 `app.db`。
- 旧版 `.doc/.ppt` 转换在 macOS 上返回明确错误，不因导入 Windows 依赖而崩溃。
- 预检、路径、打开外链等 Windows 专属逻辑做条件保护。
- macOS 首页隐藏语音按钮；Vosk/系统语音不随包。
- macOS 不消费 Windows 的更新地址：保留公告，更新版本固定为当前版本、下载地址为空，避免把 Mac 用户引向 Windows 安装器。

第一版暂不做：

- 公证、Developer ID 签名、Mac App Store。
- 应用内自动更新/Sparkle。
- 语音输入、Mac 本地 OCR 之外的额外系统能力、旧版 Office 转换。
- 与 Windows 1.1.5 完全等价的 AI 面板/打赏/推荐/无分享注册（Mac 分支从 `main` 1.1.4 出发，后续需与 Windows 1.1.5 对齐）。

## 构建

- 分支：`feature/mac-unsigned`（不直接改 `main`）。
- 工作流：`.github/workflows/mac-unsigned.yml`
- Runner 与架构（2026-12 起）：
  - 测试和两个架构的构建在**同一个 `macos-15-intel` job** 里顺序执行，只申请一个 macOS runner；
  - `x86_64`：原生构建并运行后端 smoke test；
  - `arm64`：在 Intel runner 上下载 arm64 Python 运行时和 arm64 wheels 交叉组装，Swift 目标为 `arm64-apple-macos12.0`；无法在 Intel 上启动 arm64 后端，因此跳过原生 smoke test（manifest 标记 `smoke_tested=false`）。
- 2026-12 GitHub 免费 macOS runner 有容量问题：并行申请多个 macOS job 时，有的会排队约 15 分钟后被取消且没有 runner。因此工作流顺序执行测试和两个架构，不依赖 `macos-15` arm64 runner。
- 脚本：`mac/build_dmg.sh`
- 产物：
  - `GaoshuAI-Mac-1.1.4-unsigned-arm64.dmg`
  - `GaoshuAI-Mac-1.1.4-unsigned-x86_64.dmg`
  - 每个 DMG 的 `.sha256` 和 `.manifest.json`
- 不在工作流中配置 Apple 证书、App Store Connect、notarytool；不做公证。

本地 macOS 复现：

```bash
VERSION=1.1.4 bash mac/build_dmg.sh
```

脚本会校验 python-build-standalone 的 SHA-256，用 pip 安装 `requirements-mac.txt`，生成知识库/题库 JSON，组装 `.app`，做临时 ad-hoc 签名（`codesign --force --deep --sign -`），运行 `--smoke-test`，再用 `hdiutil` 生成并校验 DMG。

## 运行与安装

```text
下载 DMG → 打开 → 把 GaoshuAI.app 拖到 Applications
首次打开若提示“无法验证开发者”：
  右键 App → 打开；
  或 系统设置 → 隐私与安全性 → 仍要打开
```

分发文案不要写“双击即可安装无警告”。

## 已验证（CI 可做的）

以 GitHub Actions 实际运行日志为准：

- macOS runner 上运行 `pytest`（含新增 macOS 平台分支单测）。
- 构建 arm64/x86_64 `.app` 与 DMG。
- ad-hoc 签名后用 `codesign --verify --deep --strict` 校验结构。
- x86_64 运行 `.app` 的 `--smoke-test`：启动内置 Python/FastAPI，检查 `/api/health`、`/api/platform/build`、`/`，并确认退出后无残留 Python 进程。
- arm64 交叉组装后用 `file` 检查 Swift 启动器和内置 Python 均为 arm64；做 ad-hoc 签名、`codesign --verify`、`hdiutil verify` 和挂载检查。**arm64 没有在 Apple Silicon 上启动过**。
- `hdiutil verify` 校验 DMG，挂载后检查 App 可执行文件。
- 产物大小、SHA-256、manifest 记录在 Actions artifact / Release。

**没有 Mac 真机，以下未验证，交付时必须保留：**

- 未在真实 Mac 上验证 Gatekeeper 右键放行和“系统设置 → 隐私与安全性 → 仍要打开”。
- 未验证 macOS 上 WKWebView 的完整兼容性（文件选择、拖拽、剪贴板、中文输入、窗口缩放）。
- 未验证 Apple Silicon / Intel 真机运行；arm64 只做了交叉组装和静态检查，x86_64 只在 GitHub runner 上做了后端 smoke test。
- 未验证麦克风、屏幕录制、文件访问权限。
- 未验证真实 8100 账号的登录/注册/设备冲突/问卷流程（runner 只做后端与本地页面烟测）。
- 未验证系统代理、Apple Silicon 上 Python 原生库的实际加载（只验证了构建产物与 runner 烟测）。

## 账号与注册语义

- Mac 继续走 8100 平台账号，与 Windows 共用 `GAOSHU_PLATFORM_URL`（默认 `https://viberteach.com/account-api`）。
- 目前 Mac 分支沿用 1.1.4 的“先分享 3 位访客再注册”流程；Windows 1.1.5 的无分享注册完成后，Mac 必须同步相同语义，不能单独发明另一套。
- 平台标识：Mac 上报 `platform=macos-local`，设备显示名为“macOS 本地版”；Windows 保持 `windows-local`。
- 不输出账号列表、密码、API Key、session token。

## 安全说明

- 服务端会话 token / 注册 Cookie 写入 macOS 登录钥匙串（`security` 命令行），不写明文文件。`security add-generic-password -w` 会短暂把秘密作为参数传给该进程；项目不记录该参数。
- 用户密码不落盘；API Key 以 Fernet 密文存本机 `app.db`，Fernet 主密钥存 Keychain。
- 如果 Keychain 不可用，macOS 生产配置会报错而不是降级明文；测试/显式路径模式才使用本地 Fernet 文件。
- DMG 未公证，用户必须自行确认来源并绕过 Gatekeeper 警告。

## 官网 Mac 下载页

截至交接时，官网 `https://viberteach.com/intro` 只有 Windows 和 Android 入口，没有 Mac 入口；官网 8000 源码在主机上，本会话环境没有可用的主机 SSH 凭据，因此没有直接改官网。  
构建并确认产物后，需要：

1. 在官网 Mac 下载页/介绍页加入两个架构的 DMG 和校验值；
2. 文案明确“未公证、右键打开/系统设置放行、不要写双击无警告”；
3. 不修改 Cloudflare Tunnel、DNS、8000/8100 其他路由；
4. 保留旧版回滚路径。

Release 产物下载地址可直接作为临时的 Mac 下载入口。
