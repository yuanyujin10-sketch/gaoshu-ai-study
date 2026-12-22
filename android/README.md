# GaoshuAI Android（技术验证工程）

这是高数 AI 学习包 Android 离线版的独立工程，不会修改现有 8000/8100/Windows 服务。

## 当前阶段

第 1 个技术验证已通过构建：Android WebView + Chaquopy 17.2.0 + Python 3.12 +
FastAPI 0.115.0 + Pydantic 1.10.27 + Uvicorn 0.30.0。

当前调试 APK 只显示“Python 运行时启动成功”验证页，还没有接入主工程后端、
静态前端、本地账号、OCR、语音和 PDF。**不是可用的学生版。**

- 验证 APK：`app/build/outputs/apk/debug/app-debug.apk`
- 包名：`com.viberteach.gaoshu`
- 版本：`0.1.0-poc`，minSdk 24，targetSdk 34，ABI arm64-v8a + x86_64

## 本地工具链（工作区便携方式）

- JDK 17：`C:/dsww/toolchains/jdk17/jdk-17.0.21.1+2`
- Android SDK：`C:/dsww/toolchains/android-sdk`
- Gradle 8.7：`C:/dsww/toolchains/gradle-8.7`
- Gradle 缓存：`C:/dsww/toolchains/gradle-home`
- Python 3.12：系统 Python 安装目录

工具链位于工作区，不写入现有服务目录或系统服务。

## 构建（验证阶段）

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
& 'C:\dsww\toolchains\gradle-8.7\bin\gradle.bat' :app:assembleDebug --no-daemon
```

说明：

- Android 构建曾因用户目录下 `.android`/临时目录访问受限而失败；当前使用工作区内的
  `ANDROID_USER_HOME`、`TEMP/TMP`，不依赖用户目录。
- Python 依赖采用工作区内的纯 Python wheel 离线安装，清单在 `app/wheels/`，
  构建时不再请求 PyPI；这样也避免依赖下载卡住。
- Pydantic 必须保持 v1；若升级 pydantic 2，会引入 `pydantic-core` 原生 wheel 问题。
- 构建阶段仍需要本机 Clash 代理（Gradle 插件/依赖下载）；代理端口写在
  `gradle.properties` 的 `systemProp.*` 中。

当前只构建调试 APK，不发行、不上传商店。
