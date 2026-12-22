# GaoshuAI Android（离线完整底座验证版）

这是高数 AI 学习包 Android 离线版的独立工程，不会修改现有 8000/8100/Windows 服务。

## 当前阶段

已接入真实的 `v1.1.4-local` 后端、静态前端、本地独立账号、内置题库/知识库/题卡截图；
APK 可以在 Android 上启动 Python FastAPI 服务并用 WebView 打开真实页面。

**尚未在真机/模拟器上验证启动**（主机 emulator 的 WHPX 启动崩溃、TCG 启动挂起），且以下功能还在替换中：

- 教材逐页阅读已用预渲染页图解决；自定义 PDF 上传解析和自定义题库切题已接入原生 PdfRenderer + ML Kit OCR，但尚未真机验证
- OCR 已接入 ML Kit 中文离线模型，但尚未真机验证
- 语音已接入 Vosk 离线模型 + 系统 `SpeechRecognizer` 回退，但尚未真机验证
- 模拟卷抽题需要的题目/解析拆分图现在会尝试用 ML Kit OCR 生成，但尚未真机验证；PDF 生成器已有 Pillow 降级版；PDF 保存/外部打开已接入 FileProvider 原生桥
- 旧版 `.doc/.ppt` 转换

当前 APK：
`app/build/outputs/apk/debug/app-debug.apk`
- 包名：`com.viberteach.gaoshu`
- 版本：`0.10.0-poc`
- ABI：默认 arm64-v8a；`-PtargetAbi=x86_64` 可构建 x86_64 模拟器版（未验证）
- 大小约 454 MB（含内置题卡截图、845 张教材/习题页图、ML Kit OCR 模型、Vosk 中文语音模型）

## 已完成的本地化改动

- `mobile_main.py`：首次启动把种子数据从 Python 包复制到应用私有目录，设置 `GAOSHU_DATA_DIR`
  和 `GAOSHU_ACCESS_GATE=0`，然后导入真实 `app.main:app` 并启动 Uvicorn。
- `app/platform.py`：用本机 SQLite 账号、加密本地 token、独立会话替代 Windows DPAPI 和 8100。
- `app/routers/platform.py`、`platform.py`：保留前端需要的 session/login/register 接口；
  注册不需要分享/问卷门槛；不访问任何云端账号。
- 静态前端、题库、知识库、AI 提示词、题卡截图已纳入 Android Python 资源。
- 预渲染 442 页教材 + 403 页习题全解，接入题卡原书页和知识点拼页；不依赖 `pypdfium2`。
- 模拟卷 PDF 生成加入 Pillow 图片 PDF 降级实现；无 PyMuPDF 时仍可写 PDF。
- `MainActivity` 增加文件选择器、返回键、麦克风权限和系统 `SpeechRecognizer` 语音桥。
- 新增 ML Kit 中文 OCR（`NativeBridge.ocrImage`）并接入资料解析、自定义题库 OCR、题卡拆题标记和自检。
- 新增原生 PdfRenderer 桥（`pdfPageCount` / `renderPdfPageToJpeg`），资料解析与自定义题库可在无 PyMuPDF 时走原生渲染 + OCR。
- 下载文件在 Android 上通过 `FileProvider` 交给系统阅读器；加入 androidx core 与 Kotlin 重复类规避配置。
- 语音接入 Vosk Android 0.3.75 + JNA 5.18.1 + 中文小模型，离线优先，系统 `SpeechRecognizer` 回退。
- Pydantic 使用 v1；现有少量 `.model_dump()` 已兼容改成 `.dict()`。
- 纯 Python 与 Android 原生 wheel 都放在 `app/wheels/`，构建时不访问 PyPI。

## 本地工具链（工作区便携方式）

- JDK 17：`C:/dsww/toolchains/jdk17/jdk-17.0.21.1+2`
- Android SDK：`C:/dsww/toolchains/android-sdk`
- Gradle 8.7：`C:/dsww/toolchains/gradle-8.7`
- Gradle 缓存：`C:/dsww/toolchains/gradle-home`
- Python 3.12：系统 Python 安装目录

工具链位于工作区，不写入现有服务目录或系统服务。

## 构建

```powershell
cd C:\dsww\gaoshu-android\android
$env:JAVA_HOME='C:\dsww\toolchains\jdk17\jdk-17.0.21.1+2'
$env:ANDROID_HOME='C:\dsww\toolchains\android-sdk'
$env:ANDROID_SDK_ROOT=$env:ANDROID_HOME
$env:ANDROID_USER_HOME='C:\dsww\gaoshu-android\.android-user'
$env:GRADLE_USER_HOME='C:\dsww\toolchains\gradle-home'
$env:TEMP='C:\dsww\gaoshu-android\.tmp'
$env:TMP=$env:TEMP
$env:GRADLE_OPTS='-Djava.io.tmpdir=C:\dsww\gaoshu-android\.tmp -Dfile.encoding=UTF-8'
$env:GAOSHU_PYTHON='C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe'
& 'C:\dsww\toolchains\gradle-8.7\bin\gradle.bat' :app:assembleDebug --no-daemon
```

说明：

- Android 构建曾因用户目录下 `.android`/临时目录访问受限而失败；当前使用工作区内的
  `ANDROID_USER_HOME`、`TEMP/TMP`，不依赖用户目录。
- 默认构建 arm64-v8a；如需 x86_64 模拟器版，加 `-PtargetAbi=x86_64`。x86_64 原生 wheel 已放入 `app/wheels/`，但 x86_64 构建与运行尚未验证。
- `build.gradle.kts` 的 Chaquopy Python 路径可由 `GAOSHU_PYTHON` 覆盖；换机器时必须设置成该机的 Python 3.12。
- 交接后继续开发的完整提示词见 `docs/交接提示词.md`。
- 构建阶段仍需本机 Clash 代理（Gradle 插件/依赖下载）；代理端口写在
  `gradle.properties` 的 `systemProp.*` 中。
- 大型内置资产 `app/src/main/python/seed/data/question_crops/`（约 269 MB）从主工程
  `C:\dsww\gaoshu-ai-study\data\question_crops` 本地同步，未提交进本仓库的 Git；
  可用 `tools/sync-mobile-data.ps1` 重新同步。
- `app/src/main/python/seed/data/page_cache/`（约 73 MB，845 张教材/习题页图）由
  `tools/render-source-pages.py` 从教材 PDF 预渲染，同样未提交进 Git；复现时需在有
  pypdfium2 的主机 Python 中运行该脚本。
- Vosk 中文模型位于 `app/src/main/assets/model-cn/`（约 65 MB），未提交进 Git；可用
  `tools/sync-vosk-model.ps1` 下载并解包 `vosk-model-small-cn-0.22`。

当前只构建调试 APK，不发行、不上传商店。
