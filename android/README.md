# GaoshuAI Android（离线完整底座验证版）

这是高数 AI 学习包 Android 离线版的独立工程，不会修改现有 8000/8100/Windows 服务。

## 当前阶段

已接入真实的 `v1.1.4-local` 后端、静态前端、本地独立账号、内置题库/知识库/题卡截图；
APK 可以在 Android 上启动 Python FastAPI 服务并用 WebView 打开真实页面。

**已在小米平板 6（Android 14 / API 34，arm64-v8a）完成真机验证**（2026-12-22），包括首次启动、注册/登录、题库、教材、AI 老师、学习报告、复习计划、模拟卷、ML Kit OCR、原生 PDF、文件选择器和 Vosk 离线语音。验证记录、修复项和已知限制见 [`docs/真机验证记录.md`](../docs/真机验证记录.md)。

仍存在的现实限制：

- 旧版 `.doc/.ppt` 转换仍不支持（需要另存为 `.docx`/`.pptx` 或 PDF/图片）
- 题卡素材仍有 37 张缺完整题卡图；模拟卷 PDF 使用 Pillow 图片 PDF 降级生成
- 本轮只验证了 arm64-v8a 真机；x86_64 构建选项保留但未在本轮实际运行

当前正式发行 APK：
`dist/GaoshuAI-Android-0.13.2-release.apk`
- 包名：`com.viberteach.gaoshu`
- 版本：`0.13.2`（versionCode 24）
- ABI：arm64-v8a；`-PtargetAbi=x86_64` 的模拟器构建选项保留但未验证
- 官网下载页：`https://viberteach.com/static/intro/android-0.13.2.html`
- 官网直链：`https://viberteach.com/downloads/GaoshuAI-Android-0.13.2-release.apk`
- 大小：354,663,335 字节；SHA-256：`A425BFA4675DCB6B143D1D5FDAFE8453A1DD4A7D38B1E02AEDCFB5EF78BE7EEB`
- 0.13.2 新增：修复 AI 回答中 `\(...\)` / `\[...\]` LaTeX 公式原样显示，前端同时支持 `$`、`$$`、`\(...\)`、`\[...\]` 四种分隔符。
- 0.13.1 已有：手动框选撤回/反撤回（新建、平移、拖角调整、删除，最多 80 步）；点框选中后可拖动平移；选中框顶部“删除框”和列表“删除”均进入历史。
- 0.13.0 已有：切题行清洗和题号前缀拆分；题框“调整框”四角拖拽、默认不选中、全选/全不选；自定义题库与错题集合并为“自定义题集”；题库/抽题/模拟卷的来源按自定义题集细分并全选；模拟卷支持带解析的自定义题集来源。
- 0.12.x 已有：手动纸张四角/旋转、OCR 行四角点、斜框透视拉平、扫描异步请求保护；0.11.0 起支持教材包独立增量更新；本轮保留。
- 签名：本机正式 release 签名（v2/v3；证书 `CN=Gaoshu AI`）；签名文件和密码不提交 Git
- 大小说明：包含题卡截图、教材/习题页图、ML Kit OCR 模型、Vosk 中文语音模型及原生运行库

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
- 本地会话 token 和 API Key 改由 Android Keystore AES-GCM（`SecureStore.java`）保存，移除了 cryptography/cffi 及 libffi 依赖。
- 补齐 NumPy/Pillow/lxml 所需的 Chaquopy 运行库：`chaquopy-openblas`、`libgfortran`、`libcxx`、`freetype`、`libjpeg`、`libxml2`、`libxslt`，并在 `app/src/main/jniLibs/` 保留对应 ABI 运行库。
- Vosk 模型根目录增加 `uuid` 标记；`sync-vosk-model.ps1` 会自动补。
- Android 语音通过 `GaoshuNative` 桥接 Vosk/系统语音结果，修复前端未接收原生语音事件的问题。
- Python 本地服务增加进程级启动保护，Activity 重建时不再重复绑定 8765。
- 关键本地表增加 `sync_uuid`、`updated_at`、`deleted_at`、`schema_version` 字段，新增行由触发器补齐；仍不做云同步。
- Android 注册后不再弹 API Key 引导层，改为 App 顶部常驻提示与「去配置」按钮；保存 Key 后自动隐藏。
- DeepSeek 注册/获取 Key/充值等外部链接交给系统浏览器打开，App 页面保持不动，切回不丢当前页。
- WebView 静态资源使用 `LOAD_NO_CACHE`，避免覆盖安装后继续加载缓存里的旧前端。

## 本地工具链（工作区便携方式）

- JDK 17：`C:/dsww/toolchains/jdk17/jdk-17.0.21.1+2`
- Android SDK：`C:/dsww/toolchains/android-sdk`
- Gradle 8.7：`C:/dsww/toolchains/gradle-8.7`
- Gradle 缓存：`C:/dsww/toolchains/gradle-home`
- Python 3.12：系统 Python 安装目录

工具链位于工作区，不写入现有服务目录或系统服务。

本次真机验证实际使用：JDK 17 `D:\Android\jdk`、Android SDK 34 `D:\Android\Sdk`、Gradle 8.9 `D:\Android\gradle-8.9`、Python 3.12 `D:\Python312\python.exe`。可参考下方的环境变量命令；换成自己的路径即可。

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

发布前先运行公式渲染门禁（`preBuild` 也会自动执行）：

```powershell
& 'D:\Python312\python.exe' tools\check_ai_math_rendering.py
```

门禁会检查 MathJax 是否同时支持 `$`、`$$`、`\(...\)`、`\[...\]`，以及公式引用包装和 AI 提示词；缺任一项时 Android 构建直接失败。

说明：

- Android 构建曾因用户目录下 `.android`/临时目录访问受限而失败；当前使用工作区内的
  `ANDROID_USER_HOME`、`TEMP/TMP`，不依赖用户目录。
- 默认构建 arm64-v8a；如需 x86_64 模拟器版，加 `-PtargetAbi=x86_64`。x86_64 原生 wheel 已放入 `app/wheels/`，但 x86_64 构建与运行尚未验证。
- `build.gradle.kts` 的 Chaquopy Python 路径可由 `GAOSHU_PYTHON` 覆盖；换机器时必须设置成该机的 Python 3.12。
- 交接后继续开发的完整提示词见 `docs/交接提示词.md`。
- 依赖 wheel 已离线放在 `app/wheels/`；首次构建仍要下载 Gradle/Android 插件依赖。
  `gradle.properties` 不再写死本机代理，按自己网络环境配置即可。
- 大型内置资产 `app/src/main/python/seed/data/question_crops/`（约 269 MB）从主工程
  `C:\dsww\gaoshu-ai-study\data\question_crops` 本地同步，未提交进本仓库的 Git；
  可用 `tools/sync-mobile-data.ps1` 重新同步。
- `app/src/main/python/seed/data/page_cache/`（约 73 MB，845 张教材/习题页图）由
  `tools/render-source-pages.py` 从教材 PDF 预渲染，同样未提交进 Git；复现时需在有
  pypdfium2 的主机 Python 中运行该脚本。
- Vosk 中文模型位于 `app/src/main/assets/model-cn/`（约 65 MB），未提交进 Git；可用
  `tools/sync-vosk-model.ps1` 下载并解包 `vosk-model-small-cn-0.22`。

当前只构建调试 APK，不发行、不上传商店。
