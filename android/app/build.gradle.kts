plugins {
    id("com.android.application")
    id("com.chaquo.python")
}

// Default is the phone/tablet build; pass -PtargetAbi=x86_64 for an emulator build.
val targetAbi = (findProperty("targetAbi") as String?) ?: "arm64-v8a"
val androidSyncToken = System.getenv("GAOSHU_ANDROID_SYNC_TOKEN") ?: ""

val checkAiMathRendering by tasks.registering(Exec::class) {
    workingDir = rootProject.projectDir
    commandLine(
        System.getenv("GAOSHU_PYTHON") ?: "python",
        "tools/check_ai_math_rendering.py"
    )
}
tasks.named("preBuild") { dependsOn(checkAiMathRendering) }

android {
    namespace = "com.viberteach.gaoshu"
    compileSdk = 34

    defaultConfig {
        applicationId = "com.viberteach.gaoshu"
        minSdk = 24
        targetSdk = 34
        versionCode = 25
        versionName = "0.13.3"
        ndk {
            abiFilters += listOf(targetAbi)
        }
        buildConfigField("String", "ANDROID_SYNC_TOKEN", "\"$androidSyncToken\"")
    }

    buildFeatures {
        buildConfig = true
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    buildTypes {
        release {
            isMinifyEnabled = false
        }
    }
}

dependencies {
    implementation("com.google.mlkit:text-recognition-chinese:16.0.1")
    implementation("androidx.core:core:1.13.1")
    implementation("com.alphacephei:vosk-android:0.3.75")
    implementation("net.java.dev.jna:jna:5.18.1@aar")
}

configurations.all {
    // Kotlin 1.8's main stdlib already contains the JDK7/JDK8 classes. The old
    // transitive kotlin-stdlib-jdk7/jdk8 1.6.21 jars conflict with ML Kit's 1.8.22 stdlib.
    exclude(group = "org.jetbrains.kotlin", module = "kotlin-stdlib-jdk7")
    exclude(group = "org.jetbrains.kotlin", module = "kotlin-stdlib-jdk8")
}

chaquopy {
    defaultConfig {
        version = "3.12"
        buildPython(
            System.getenv("GAOSHU_PYTHON")
                ?: "C:/Users/Administrator/AppData/Local/Programs/Python/Python312/python.exe"
        )
        pip {
            // Offline wheels: pure Python plus Chaquopy native support wheels.
            // --no-deps keeps builds independent of PyPI/Chaquopy pip access.
            options("--no-index", "--no-deps")
            install("wheels/fastapi-0.115.0-py3-none-any.whl")
            install("wheels/starlette-0.38.6-py3-none-any.whl")
            install("wheels/pydantic-1.10.27-py3-none-any.whl")
            install("wheels/uvicorn-0.30.0-py3-none-any.whl")
            install("wheels/anyio-4.6.2-py3-none-any.whl")
            install("wheels/sniffio-1.3.1-py3-none-any.whl")
            install("wheels/idna-3.10-py3-none-any.whl")
            install("wheels/h11-0.14.0-py3-none-any.whl")
            install("wheels/click-8.1.7-py3-none-any.whl")
            install("wheels/colorama-0.4.6-py2.py3-none-any.whl")
            install("wheels/typing_extensions-4.12.2-py3-none-any.whl")
            install("wheels/httpx-0.27.2-py3-none-any.whl")
            install("wheels/httpcore-1.0.7-py3-none-any.whl")
            install("wheels/certifi-2024.8.30-py3-none-any.whl")
            install("wheels/python_multipart-0.0.9-py3-none-any.whl")
            install("wheels/pypdf-4.3.1-py3-none-any.whl")
            install("wheels/pycparser-2.22-py3-none-any.whl")
            if (targetAbi == "x86_64") {
                install("wheels/chaquopy_openblas-0.2.20-5-py3-none-android_21_x86_64.whl")
                install("wheels/chaquopy_libgfortran-4.9-0-py3-none-android_21_x86_64.whl")
                install("wheels/chaquopy_libcxx-11000-0-py3-none-android_21_x86_64.whl")
                install("wheels/chaquopy_freetype-2.9.1-2-py3-none-android_21_x86_64.whl")
                install("wheels/chaquopy_libjpeg-1.5.3-1-py3-none-android_21_x86_64.whl")
                install("wheels/chaquopy_libxml2-2.9.8-2-py3-none-android_21_x86_64.whl")
                install("wheels/chaquopy_libxslt-1.1.32-2-py3-none-android_21_x86_64.whl")
                install("wheels/numpy-1.26.2-0-cp312-cp312-android_21_x86_64.whl")
                install("wheels/pillow-11.0.0-0-cp312-cp312-android_24_x86_64.whl")
                install("wheels/lxml-5.3.0-0-cp312-cp312-android_24_x86_64.whl")
            } else {
                install("wheels/chaquopy_openblas-0.2.20-5-py3-none-android_21_arm64_v8a.whl")
                install("wheels/chaquopy_libgfortran-4.9-0-py3-none-android_21_arm64_v8a.whl")
                install("wheels/chaquopy_libcxx-11000-0-py3-none-android_21_arm64_v8a.whl")
                install("wheels/chaquopy_freetype-2.9.1-2-py3-none-android_21_arm64_v8a.whl")
                install("wheels/chaquopy_libjpeg-1.5.3-1-py3-none-android_21_arm64_v8a.whl")
                install("wheels/chaquopy_libxml2-2.9.8-2-py3-none-android_21_arm64_v8a.whl")
                install("wheels/chaquopy_libxslt-1.1.32-2-py3-none-android_21_arm64_v8a.whl")
                install("wheels/numpy-1.26.2-0-cp312-cp312-android_21_arm64_v8a.whl")
                install("wheels/pillow-11.0.0-0-cp312-cp312-android_24_arm64_v8a.whl")
                install("wheels/lxml-5.3.0-0-cp312-cp312-android_24_arm64_v8a.whl")
            }
            install("wheels/python_pptx-0.6.23-py3-none-any.whl")
            install("wheels/python_docx-1.1.2-py3-none-any.whl")
            install("wheels/XlsxWriter-3.2.0-py3-none-any.whl")
        }
    }
}
