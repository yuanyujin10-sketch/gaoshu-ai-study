# GaoshuAI Android（技术验证工程）

这是高数 AI 学习包 Android 离线版的独立工程，不会修改现有 8000/8100/Windows 服务。

## 当前阶段

第 1 个技术验证：Android WebView + Chaquopy + 内嵌 FastAPI/Uvicorn。
先验证 Python 3.12、Pydantic v1、FastAPI、Uvicorn 能在 Android 上构建并启动；
验证通过后再接入主项目 `app/` 和静态前端。

## 本地工具链（工作区便携方式）

- JDK 17：`C:/dsww/toolchains/jdk17`
- Android SDK：`C:/dsww/toolchains/android-sdk`
- Gradle 8.7：`C:/dsww/toolchains/gradle-8.7`
- Python 3.12：系统 Python 安装目录

工具链位于工作区，不写入现有服务目录或系统服务。

## 构建（验证阶段）

```powershell
cd C:\dsww\gaoshu-android\android
$env:JAVA_HOME='C:\dsww\toolchains\jdk17'
$env:ANDROID_HOME='C:\dsww\toolchains\android-sdk'
& 'C:\dsww\toolchains\gradle-8.7\bin\gradle.bat' :app:assembleDebug
```

当前只构建调试 APK，不发行、不上传商店。
