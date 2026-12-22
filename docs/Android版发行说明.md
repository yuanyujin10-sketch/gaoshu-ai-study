# Android 0.10.1 发行说明

## 产物

- 包名：`com.viberteach.gaoshu`
- 版本：`0.10.1`，versionCode `12`
- ABI：`arm64-v8a`
- 最低系统：Android 7.0（API 24）
- 文件：`dist/GaoshuAI-Android-0.10.1.apk`
- 大小：354,581,415 字节（约 338 MiB）
- SHA-256：`6180D3FF418966A8EEEBAAB7D3F63B2D50554770AF1AB888957AC17B5A5A45A0`
- 签名：正式 release 签名，APK Signature Scheme v2 + v3；证书 `CN=Gaoshu AI, OU=Gaoshu, O=Gaoshu, L=Shanghai, ST=Shanghai, C=CN`，RSA 4096。

## 官网发行地址

- 下载页：`https://viberteach.com/static/intro/android-0.10.1.html`
- APK：`https://viberteach.com/downloads/GaoshuAI-Android-0.10.1-release.apk`

## 0.10.1 更新

- 本地账号会在联网时镜像到 8100 账号服务，后台用户列表可以看到 Android 注册用户。
- 本机数据丢失/换设备后，登录会尝试用云端账号验证并重建本机账号（仍需原密码）。
- Android 注册不再显示“先分享才能注册”的旧面板，注册直接进行；旧的分享门槛不再作为 Android 注册条件。
- 侧栏新增“推荐给同学”提示和左下角“支持作者”微信打赏二维码模块。
- 启动图标改用电脑版 `desktop/icon.ico` 的蓝色积分符号，并补齐 Android 自适应图标和圆形图标。
- API Key 和学习数据仍只保存在本机，不会随账号同步上传。

官网 `/intro` 下载页已经加上「下载 Android 版」按钮，指向独立下载页；Windows 下载按钮保持不变。目前还没有发公告，也没有在站内做额外推广。

官网仍使用同一台小主机和 Cloudflare 链路，338 MiB 大文件在高峰期/部分网络可能较慢，特别是 Edge。页面已建议使用 Chrome 或系统浏览器。要明显改善下载体验，后续应把 APK 放到国内 OSS/CDN。

## 正式签名密钥

keystore 是 Android 应用的身份签名密钥，不是 DeepSeek API Key，也不是网站或服务器密码。Android 系统用它判断“新版本是否来自同一个开发者”；以后升级 APK 必须继续使用同一把密钥，否则用户必须先卸载旧版，且本地数据会丢失。

本机签名材料不在 Git 仓库内：

- keystore：`D:\dswork\gaoshu-android-release\gaoshu-release.keystore`
- 密码文件：`D:\dswork\gaoshu-android-release\keystore-password.txt`

请立即把这两个文件一起备份到安全位置。不要提交 Git、不要发到 QQ 群、不要外传。丢失私钥/密码后，已发布应用无法签名升级。

## 真机验证状态

- 完整功能验证基于小米平板 6（Android 14 / arm64-v8a）上的同代码 `0.10.0-poc` debug 包。
- 正式 `0.10.0` release 签名包已在该平板重新安装并启动到登录页，内置 Python/FastAPI 服务启动无错误。
- 正式包关闭了 WebView 远程调试，未在该包上重复跑完整自动化流程。
- 目前没有多品牌、多 Android 版本的完整机型矩阵验证；建议先灰度。
- 曾经安装过 `0.10.0-poc` 测试版的设备需要先卸载旧版；测试版和正式版的签名不同，不能直接覆盖安装。

## 已知限制

- 旧版 `.doc/.ppt` 转换仍不支持。
- 题卡素材仍有 37 张缺完整题卡图。
- x86_64 构建选项保留，但未实测。
- 系统 SpeechRecognizer 回退路径未单独强测；Vosk 离线语音主路径已验证。
- Edge 下载大文件可能较慢；官网同机链路也会受高峰期影响。
- Android 版账号/数据与 Windows 版相互独立，暂不云同步。
