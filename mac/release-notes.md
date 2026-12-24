# 高数 AI 学习包 · macOS 未公证版 1.1.5

- 版本：1.1.5
- 平台：macOS 12 及以上
- 架构：Apple Silicon (arm64) / Intel (x86_64)
- 签名：本机临时 ad-hoc 签名；**没有** Apple Developer 付费签名，**没有** notarization，**不上** Mac App Store
- Apple 费用：0

## 本次更新

- **注册不再要求先分享给 3 位访客**：Mac 客户端直接调用 8100 的桌面客户端无分享注册入口；官网 `/api/auth/register` 仍保留分享门槛。
- **Mac 独立更新检测**：每次启动并登录后检查 `https://viberteach.com/static/updates/macos.json`；有新版本时弹窗，并按芯片打开对应 DMG 下载地址；不再消费 Windows 的 `/api/client/update`。
- **跨端更新隔离**：Windows 使用 `/api/client/update`；Android 原生使用 `/static/updates/latest.json`，Android Web UI 不再消费 Windows 的 update 对象；Mac 使用 `/static/updates/macos.json`。
- **重要**：1.1.4 的 Mac 版没有更新检测，必须手动安装 1.1.5 一次；从 1.1.5 开始，后续 Mac 版本才会在应用内提示更新。
- **更新提示只提示，不自动安装**：点击后打开对应 DMG，用户仍需手动下载、拖到 Applications。

## 下载文件

- Apple Silicon (arm64)：`GaoshuAI-Mac-1.1.5-unsigned-arm64.dmg`（304,235,648 字节，约 304 MB）
  - SHA-256：`5224a13d1194b14d8d8f1b0429097e41f2215aa912540d76348c998c68abe3a4`
- Intel (x86_64)：`GaoshuAI-Mac-1.1.5-unsigned-x86_64.dmg`（342,835,698 字节，约 343 MB）
  - SHA-256：`5b6830d1023a175fb21444a3315930f5468093862024efdbec0874f53cf8bffd`

每个 DMG 旁有同名 `.sha256` 和 `.manifest.json`；`release-manifest.json` 汇总两个架构和构建来源。

## 验证与限制

已完成（GitHub Actions macOS runner，同一个 run）：

- Python 后端测试 `pytest` 通过（macOS runner）。
- x86_64：原生构建、ad-hoc 签名校验、`--smoke-test`（`/api/health`、`/api/platform/build`、`/`）、DMG 校验。
- arm64：在 Intel runner 上交叉组装（arm64 Python 运行时 + arm64 wheels + arm64 Swift 启动器），做了架构检查、ad-hoc 签名、DMG 校验；**没有在 Apple Silicon 上启动验证**。
- 8100 注册入口：macos-local 与 windows-local 通过客户端门槛测试；官网 `/api/auth/register` 仍返回 share_required；服务健康检查正常。
- Mac 更新后端单测：只读 `/static/updates/macos.json`，Windows 的 `/api/client/update` 不会进入 Mac 弹窗。

**没有 Mac 真机，以下未验证：**

- 真实 Mac 上的 Gatekeeper 右键放行和“系统设置 → 仍要打开”。
- WKWebView 页面兼容性、文件选择/拖拽/剪贴板、中文输入、窗口缩放。
- 麦克风、屏幕录制、文件访问权限。
- 真实 8100 账号的无分享注册、登录、设备冲突、问卷流程（8100 只做了门槛和健康检查，Mac 客户端测试用 mock）。
- Apple Silicon / Intel 实机运行与系统代理。
- Mac 更新弹窗的真实点击/下载流程（1.1.5 首次打开只会显示“当前已是最新版本”；需要后续版本才能验证实际更新弹窗）。

## 已知限制

- 没有 Mac 应用内自动安装；更新检测只提示并打开 DMG 下载地址。
- 语音输入未随包（界面隐藏语音按钮）。
- 旧版 `.doc/.ppt` 自动转换不可用，请另存为 `.docx/.pptx`。
- 题库截图按需从教材 PDF 生成，首次打开某张截图题会稍慢。

## 构建来源

- GitHub Actions run `51646965928`，commit `8d7be16fb62dacb3a17c76366abd681b2826606e`。
- 同一个 macOS 26 Intel runner 上依次完成：pytest → x86_64 原生构建与 smoke test → arm64 交叉组装。
