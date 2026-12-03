plugins {
    alias(libs.plugins.android.app)
}

android {
    namespace = "io.github.nku100.douyinsave"
    compileSdk = 37
    compileSdkMinor = 2
    buildToolsVersion = "37.0.0"

    if (providers.gradleProperty("hostedSoftwareDrawing").map(String::toBooleanStrict).orElse(false).get()) {
        sourceSets.getByName("debug").java.setSrcDirs(listOf("src/hostedSmoke/java"))
    }

    defaultConfig {
        applicationId = "io.github.nku100.douyinsave"
        minSdk = 29
        targetSdk = 37
        versionCode = 3
        versionName = "1.0.2"
        testInstrumentationRunner = "io.github.nku100.douyinsave.CompatibilityProbe"
    }

    packaging {
        jniLibs.useLegacyPackaging = true
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_21
        targetCompatibility = JavaVersion.VERSION_21
    }
}

dependencies {
    compileOnly(libs.libxposed.api)
    implementation(libs.dexkit)
    testImplementation(libs.junit)
}
