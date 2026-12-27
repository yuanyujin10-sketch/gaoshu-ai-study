# GitHub 优先下载与镜像清单（第一阶段）

目标：GitHub Releases 作为首选下载源，小主机保持稳定回退。当前 1.1.8.1 / 0.13.3 / macOS 1.1.8.1 还没有客户端测速与续传能力，本阶段只补发布资产和清单字段，不强制旧客户端切换。

## 已发布的 GitHub Release

| 平台 | Tag | 资产 | 大小 | SHA-256 |
|---|---|---|---:|---|
| Windows 1.1.8.1 | `v1.1.8.1-local` | `GaoshuAI-Setup-Offline-1.1.8.1.exe` | 456,710,585 | `931babef036187133d3db45de0c638c08d392b00700a185d620445ae83f298f3` |
| Windows 1.1.8.1 | `v1.1.8.1-local` | `GaoshuAI-Windows-Local-1.1.8.1.zip` | 493,086,454 | `b1854d88eb3d47071bba333ccf54a511605465c958b2c0a178d5d1f0c92cae63` |
| Android 0.13.3 | `android-0.13.3` | `GaoshuAI-Android-0.13.3-release.apk` | 354,663,335 | `0f35f544df1e529dac48c1fac4de5a026f1ed8e54a9aeba4f8a9fc62a58bc4aa` |
| macOS 1.1.8.1 | `mac-1.1.8.1` | arm64 / x86_64 DMG | 283,397,828 / 316,000,742 | `574273aeff95a6571c273b9e0534dc99c09ab7350c3e31853ddbbbbe0bdbaa47` / `a4c2ffe04ecceacfc765b867d90f334075c81772a04ccc5305e5642af073ef85` |

所有资产与小主机 `https://viberteach.com/downloads/` 同名文件逐字节一致。GitHub Release 资产在 API 中带有 `digest: sha256:...`，下载后可再次校验。

## 清单字段

### Windows `/api/client/update`

`update` 对象新增：

```json
{
  "version": "1.1.8.1",
  "download_url": "https://viberteach.com/download/windows",
  "notes": "...",
  "mandatory": false,
  "sha256": "931babef036187133d3db45de0c638c08d392b00700a185d620445ae83f298f3",
  "size": 456710585,
  "mirrors": [
    {"name": "github", "url": "https://github.com/yuanyujin10-sketch/gaoshu-ai-study/releases/download/v1.1.8.1-local/GaoshuAI-Setup-Offline-1.1.8.1.exe"},
    {"name": "viberteach", "url": "https://viberteach.com/downloads/GaoshuAI-Setup-Offline-1.1.8.1.exe"}
  ]
}
```

- `download_url` 保持原有稳定入口，旧客户端继续使用，不因新增字段改变行为。
- `mirrors` 按优先级排列，第一项是 GitHub，第二项是小主机。
- 管理后台旧的更新表单不提交新字段时，服务端保留已保存的 `sha256`、`size`、`mirrors`。

### Android `/static/updates/latest.json`

```json
{
  "app": {
    "versionCode": 25,
    "versionName": "0.13.3",
    "url": "https://viberteach.com/downloads/GaoshuAI-Android-0.13.3-release.apk",
    "sha256": "0f35f544df1e529dac48c1fac4de5a026f1ed8e54a9aeba4f8a9fc62a58bc4aa",
    "size": 354663335,
    "mirrors": [
      {"name": "github", "url": "https://github.com/yuanyujin10-sketch/gaoshu-ai-study/releases/download/android-0.13.3/GaoshuAI-Android-0.13.3-release.apk"},
      {"name": "viberteach", "url": "https://viberteach.com/downloads/GaoshuAI-Android-0.13.3-release.apk"}
    ],
    "changelog": "...",
    "minSupportedVersionCode": 10
  }
}
```

生成器 `android/tools/build_update_manifest.py` 新增可重复参数 `--mirror NAME=URL`，用于写入 `app.mirrors`。

### Mac `/static/updates/macos.json`

`downloads` 保持原结构（GitHub 地址），新增 `sha256`、`size` 和按芯片分组的 `mirrors`：

```json
{
  "downloads": {"arm64": "https://github.com/.../GaoshuAI-Mac-1.1.8.1-unsigned-arm64.dmg"},
  "sha256": {"arm64": "574273ae..."},
  "size": {"arm64": 283397828},
  "mirrors": {
    "arm64": [
      {"name": "github", "url": "https://github.com/.../GaoshuAI-Mac-1.1.8.1-unsigned-arm64.dmg"},
      {"name": "viberteach", "url": "https://viberteach.com/downloads/GaoshuAI-Mac-1.1.8.1-unsigned-arm64.dmg"}
    ]
  }
}
```

Mac 客户端当前只读取 `version`、`download_url`、`notes`、`mandatory`、`downloads`，新增字段会被忽略。

## 官网下载入口

- Windows：`/download/windows` 改为下载选择页，提供“GitHub 下载（推荐）”和“小主机备用下载”两个入口；`/intro` 的 Windows 主按钮指向该页。
- Android：`/static/intro/android-0.13.3.html` 提供 GitHub 与小主机两个入口。
- Mac：`/static/intro/mac.html` 的备用按钮改为小主机地址。
- 网页只做单击选择，不承诺浏览器下载过程中自动切换域名。

## 验证

见仓库 `docs/发布记录-1.1.8.1.md` 的本轮验证记录与 `tools/release_smoke.ps1`。

## 未完成（第二阶段）

- 客户端侧短超时探测、慢速切换、Range 断点续传、SHA-256 终检；
- Windows 安装器静默安装/一键更新、Android 更新器；
- 代码签名与干净交互桌面真机验证。
