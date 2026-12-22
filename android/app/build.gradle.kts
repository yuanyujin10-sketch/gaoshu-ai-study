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
            install("fastapi==0.115.0")
            install("pydantic==1.10.27")
            install("uvicorn==0.30.0")
        }
    }
}
