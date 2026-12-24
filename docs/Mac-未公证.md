# macOS 未公证 DMG（1.1.5）

> 状态：1.1.5 已构建并发布（GitHub Release `v1.1.5-mac-unsigned`，Actions run `51646965928`），官网 Mac 下载页与 Mac 更新清单已更新。  
> 原则：不交 Apple Developer 费用、不做 notarization、不上 Mac App Store、不做 iOS。  
> 用户没有 Mac 真机；本文“未验证”部分必须保留。

## 目标与范围

目标：在 Mac 上启动、打开 Web UI、使用 8100 平台账号登录/无分享注册、打开基础 AI 老师/题库/课本页面。

1.1.5 在 1.1.4 基础上新增：

- **注册不再要求先分享给 3 位访客**：Mac 客户端走 8100 的 `/api/auth/register/client`；8100 已放行 `macos-local`；官网 `/api/auth/register` 仍保留分享门槛。
- **Mac 专用更新检测**：每次启动并登录后读取 `https://viberteach.com/static/updates/macos.json`；有新版弹窗，按芯片选择 arm64/x86_64 DMG 下载地址；不使用 Windows 的 `/api/client/update`。
- **跨端更新隔离**：
  - Windows：`/api/client/update`（Windows 安装器/更新清单）；
  - Android：原生 `MainActivity` 使用 `/static/updates/latest.json`，Android Web UI 不再消费 `/api/client/update` 的 Windows update（Android 0.13.0 commit `3f7c030`）；
  - Mac：`/static/updates/macos.json`。
- Mac 端从 1.1.4 升级时，1.1.4 没有更新检测，必须手动安装 1.1.5 一次；从 1.1.5 起后续 Mac 版本才会在应用内提示更新。

仍然存在的基础能力：

- Swift/AppKit + WKWebView 外壳；启动内置 Python FastAPI 后端，等待本地端口后加载 `http://127.0.0.1:<port>/`；退出/关闭窗口停止 Python，并有父进程 watchdog。
- 随包独立 CPython、后端依赖、Web UI、题库/知识库 JSON、教材 PDF；首次启动复制到 `~/Library/Application Support/GaoshuAI/data`。
- 账号凭据写入 macOS 登录 Keychain；API Key 的 Fernet 主密钥也存 Keychain，密文存本地 `app.db`。
- 旧版 `.doc/.ppt` 在 macOS 返回明确不支持提示；语音按钮隐藏（Vosk 未随包）；本地 OCR 保留用于题库截图按需生成。

1.1.5 仍未同步的（Mac 分支基于 1.1.4）：

- Windows 1.1.5 的 AI 面板新交互、打赏、推荐等其余体验。
- Windows 1.1.6/1.1.7 的语音入口隐藏、UI 静态资源热更新、教材包增量更新。
- 公证、Developer ID 签名、Mac App Store、Sparkle 自动安装。
- 语音输入；应用内自动安装 DMG（1.1.5 只提示并打开下载地址）。

## 构建

- 分支：`feature/mac-unsigned`（不直接改 `main`）。
- 成功构建 commit：`8d7be16fb62dacb3a17c76366abd681b2826606e`。
- 工作流：`.github/workflows/mac-unsigned.yml`
- Runner 与架构：
  - 测试和两个架构的构建在**同一个 `macos-26-intel` job** 里顺序执行，只申请一个 macOS runner；
  - `x86_64`：原生构建并运行后端 smoke test；
  - `arm64`：在 Intel runner 上下载 arm64 Python 运行时和 arm64 wheels 交叉组装，Swift 目标 `arm64-apple-macos12.0`；无法在 Intel 上启动 arm64 后端，跳过原生 smoke test（manifest 标记 `smoke_tested=false`）。
- 2026-12 免费 macOS runner 容量排队：并行申请多个 macOS job 时，有的会排队约 15 分钟后被取消；因此改单 job 顺序执行。
- 构建脚本：`mac/build_dmg.sh`。
- 连续构建两个架构时曾出现 `hdiutil create failed - Resource busy`；已改为每个架构使用独立 DMG 卷名，并移除构建脚本里的 DMG 挂载检查（只做 `hdiutil verify` 校验和与暂存 App 可执行文件检查）。
- 不在工作流中配置 Apple 证书、App Store Connect、notarytool；不做公证。

本地 macOS 复现：

```bash
VERSION=1.1.5 bash mac/build_dmg.sh
```

## 发布结果（2026-12-25）

- GitHub Actions run：`51646965928`，commit `8d7be16fb62dacb3a17c76366abd681b2826606e`。
- GitHub Release：<https://github.com/yuanyujin10-sketch/gaoshu-ai-study/releases/tag/v1.1.5-mac-unsigned>（prerelease）。
- Apple Silicon / arm64：`GaoshuAI-Mac-1.1.5-unsigned-arm64.dmg`，304,235,648 字节，SHA-256 `5224a13d1194b14d8d8f1b0429097e41f2215aa912540d76348c998c68abe3a4`。
- Intel / x86_64：`GaoshuAI-Mac-1.1.5-unsigned-x86_64.dmg`，342,835,698 字节，SHA-256 `5b6830d1023a175fb21444a3315930f5468093862024efdbec0874f53cf8bffd`。
- 官网镜像（`-build11` 后缀，避免 Cloudflare 同名旧缓存）：
  - `https://viberteach.com/downloads/GaoshuAI-Mac-1.1.5-unsigned-arm64-build11.dmg`
  - `https://viberteach.com/downloads/GaoshuAI-Mac-1.1.5-unsigned-x86_64-build11.dmg`
- Apple 费用：0；无 Developer ID、无公证、未上架 Mac App Store。

## 已验证

以 GitHub Actions 运行日志和主机验证为准：

- macOS runner 上 `pytest` 通过。
- 同一个 run 构建 x86_64 与 arm64；x86_64 运行 `.app --smoke-test`（`/api/health`、`/api/platform/build`、`/`）；arm64 用 `file` 确认 Swift 启动器与内置 Python 均为 arm64。
- ad-hoc 签名后用 `codesign --verify --deep --strict` 校验；`hdiutil verify` 校验 DMG 校验和。
- 8100 注册入口门槛测试：`macos-local` 与 `windows-local` 可通过客户端门槛（返回 bad_username 而非 client_required）；browser 客户端仍返回 client_required；官网 `/api/auth/register` 仍返回 share_required；`/health` 正常；无测试账号写入。
- Mac 更新后端单测：只读取 `/static/updates/macos.json`；Windows `/api/client/update` 的 update 不会进入 Mac 更新弹窗。
- 主机 `data/downloads` 的 build11 DMG 与 Release 的 SHA-256 一致；官网页面/更新清单返回 200；`macos.json` 指向对应架构 DMG。

**没有 Mac 真机，以下未验证：**

- 真实 Mac 上的 Gatekeeper 右键放行 / “系统设置 → 仍要打开”。
- WKWebView 页面兼容性、文件选择/拖拽/剪贴板、中文输入、窗口缩放。
- 麦克风、屏幕录制、文件访问权限。
- 真实 8100 账号的无分享注册、登录、设备冲突、问卷流程（8100 只做门槛/健康检查；Mac 客户端测试用 mock）。
- Apple Silicon / Intel 实机运行与系统代理。
- 真正的 Mac 更新弹窗点击/下载流程：1.1.5 首次打开只会显示“当前已是最新版本 1.1.5”；需要后续 Mac 版本（macos.json 版本更高）才能实测弹窗。
- 1.1.4 旧用户的手动升级流程（1.1.4 无法自行更新）。

## 账号与注册语义

- Mac 继续走 8100 平台账号，与 Windows 共用 `GAOSHU_PLATFORM_URL`。
- 8100 的 `/api/auth/register/client` 接受 `X-Gaoshu-Client: windows-local` 或 `macos-local`，且 UA 以 `GaoshuAI-Local/` 开头；`require_share=False`。
- 官网 `/api/auth/register` 仍保留 3 位访客分享门槛和服务端问卷/分享门槛。
- 平台标识：Mac 上报 `platform=macos-local`，设备显示名“macOS 本地版”；Windows 保持 `windows-local`。
- 不输出账号列表、密码、API Key、session token。

## 8100 主机改动记录

- 审查/修改主机 `C:\dsww\account-service\app\routers\auth.py`：新增 `MACOS_CLIENT = "macos-local"`，`register_client` 允许 windows-local/macos-local，错误文案改为“此注册入口仅限桌面客户端”。
- 备份：
  - `C:\dsww\gaoshu-server\backups\auth-before-mac-20261225-012237.py`
  - `C:\dsww\gaoshu-server\backups\account-before-mac-20261225-012237.db`
- 重启 8100 后健康检查通过；`/api/auth/register/client` 门槛测试通过；官网 `/register` 分享门槛未变。
- 未修改官网 8000、Cloudflare Tunnel、DNS、Windows 安装器/更新清单；未重启 8000。

## 官网 Mac 下载页

已更新并验证：

- 主机 `C:\dsww\gaoshu-ai-study\app\static\intro\mac.html`：1.1.5 页面，含两个架构、SHA-256、Gatekeeper 放行步骤、1.1.4 手动升级说明、未验证项。
- 主机 `data/downloads/`：保留 1.1.4 build4 文件；新增 1.1.5 build11 DMG、`.sha256`、`.manifest.json`；删除旧标准名 1.1.5 DMG 避免哈希混淆。
- 主机 `app/static/updates/macos.json`：version 1.1.5，按架构指向 build11 DMG。
- `/intro` 的 Mac 入口是 2026-12-24 加入的，本次保持不变。
- 验证：`https://viberteach.com/static/intro/mac.html` 含 1.1.5 SHA；两个 build11 下载链接返回 200，Content-Length 为 304,235,648 / 342,835,698；`macos.json` 指向 build11。
- 未修改 Cloudflare Tunnel、DNS、8000/8100 其他路由。

## 官网 Mac 更新清单约定

```json
{
  "version": "1.1.5",
  "download_url": "https://viberteach.com/static/intro/mac.html",
  "notes": "Mac 1.1.5：注册不再要求先分享给 3 位访客；加入 Mac 专用更新检测。请按芯片下载对应 DMG。",
  "mandatory": false,
  "downloads": {
    "arm64": "https://viberteach.com/downloads/GaoshuAI-Mac-1.1.5-unsigned-arm64-build11.dmg",
    "x86_64": "https://viberteach.com/downloads/GaoshuAI-Mac-1.1.5-unsigned-x86_64-build11.dmg"
  }
}
```

- Mac 后端按 `platform.machine()` 选择 `downloads.arm64` 或 `downloads.x86_64` 覆盖 `download_url`；前端弹窗打开该地址。
- 更新检查在启动并登录后执行一次；不写 `localStorage` 抑制，所以每次启动都会提示。
- 1.1.5 自身版本等于清单版本，不会弹窗；等 1.1.6 清单发布后才会真正验证更新弹窗。

## 安全说明

- macOS 生产配置把账号 token/注册 Cookie 写入 Keychain（`security` 命令行）；API Key 的 Fernet 主密钥也存 Keychain。`security add-generic-password -w` 会短暂把秘密作为参数传给该进程，项目不记录该参数。
- 用户密码不落盘；API Key 以 Fernet 密文存本机 `app.db`。
- Keychain 不可用时 macOS 生产配置报错；测试/显式路径模式才使用本地 Fernet 文件。
- DMG 未公证，用户必须自行确认来源并绕过 Gatekeeper 警告。
