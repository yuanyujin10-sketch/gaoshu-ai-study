# 高数 AI 学习包 Android 离线版

独立 Android 工程，目标是在不修改现有 8000 网站、8100 账号服务和 Windows 电脑版的前提下，
实现一个离线优先、直接安装 APK 的手机/平板版。

- 先看：[架构盘点与移动端方案](docs/架构盘点与移动端方案.md)
- Android 技术验证工程：[android/README.md](android/README.md)

当前正式版本为 Android `0.13.2`：修复 AI 回答中 `\(...\)` / `\[...\]` 公式原样显示，前端同时支持 `$`、`$$`、`\(...\)`、`\[...\]` 四种分隔符；0.13.1 的手动框选撤回/反撤回、拖动平移、删除框，以及 0.13.0 已有的照片/相册扫描、手动纸张四角/旋转、斜框透视、题框调整、自定义题集合并全部保留。APK 在 `dist/GaoshuAI-Android-0.13.2-release.apk`，官网下载页 `https://viberteach.com/static/intro/android-0.13.2.html`，GitHub Release `android-0.13.2` 已发布；`latest.json` 的 `app` 含 `mirrors`（GitHub 第一、小主机第二）、`sha256`、`size`。发行记录见 [`docs/发布记录-0.13.2.md`](docs/发布记录-0.13.2.md)。主工程 `C:\dsww\gaoshu-ai-study` 不会被此工程改动。
