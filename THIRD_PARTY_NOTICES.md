# 第三方组件声明

模块 APK 包含 LuckyPray 的 DexKit 2.3.0（`org.luckypray:dexkit:2.3.0`）。DexKit 使用 Apache-2.0，其 `Core/` 使用 LGPL-3.0。DexKit 的对应源码和构建文件见 [DexKit 2.3.0](https://github.com/LuckyPray/DexKit/tree/2.3.0)。

APK 还包含以下 Apache-2.0 运行依赖。

| Maven 坐标 | 版本 |
| --- | --- |
| `org.jetbrains.kotlin:kotlin-stdlib` | `2.2.10` |
| `org.jetbrains:annotations` | `13.0` |
| `com.google.flatbuffers:flatbuffers-java` | `23.5.26` |
| `dev.rikka.ndk.thirdparty:cxx` | `1.2.0` |

APK 的 `assets/licenses/` 提供 [Apache-2.0](app/src/main/assets/licenses/Apache-2.0.txt)、[DexKit Core 的 LGPL-3.0](app/src/main/assets/licenses/DexKit-LGPL-3.0.txt)和 [GPL-3.0](app/src/main/assets/licenses/GPL-3.0.txt)的完整文本。

模块通过 Gradle 声明 DexKit 依赖。验证修改后的 DexKit 时，可以按上游说明构建 AAR，将 `app/build.gradle.kts` 中的 `implementation(libs.dexkit)` 替换为指向该文件的依赖，再运行 `./gradlew :app:assembleDebug` 构建测试 APK。

libxposed API 由运行框架提供。
