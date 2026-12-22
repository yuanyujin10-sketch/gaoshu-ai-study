plugins {
    id("com.android.application")
    id("com.chaquo.python")
}

android {
    namespace = "com.viberteach.gaoshu"
    compileSdk = 34

    defaultConfig {
        applicationId = "com.viberteach.gaoshu"
        minSdk = 24
        targetSdk = 34
        versionCode = 1
        versionName = "0.1.0-poc"
        ndk {
            abiFilters += listOf("arm64-v8a", "x86_64")
        }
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

chaquopy {
    defaultConfig {
        version = "3.12"
        buildPython("C:/Users/Administrator/AppData/Local/Programs/Python/Python312/python.exe")
        pip {
            // All current wheels are pure Python (py3-none-any); install them
            // offline so builds do not depend on PyPI/Chaquopy network access.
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
        }
    }
}
