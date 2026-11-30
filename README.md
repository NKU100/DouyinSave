# 抖音视频保存

启用模块后，在抖音播放普通视频时长按画面，点击「保存至相册」。视频会保存到系统相册的 `Movies/Douyin`。原生选项为灰色时也可以点击，结果以保存提示为准。文件使用抖音提供的播放资源，保留作者已加进画面里的文字和标识。

适配抖音 Android 41.1.0（410101）和 41.3.0（410301），需 Android 10 或以上，以及支持 API 102 的 LSPosed。安装 APK 后只为抖音启用本模块，再彻底退出并重新打开抖音。如果之前启用了验证包，先在 LSPosed 里关闭它。

本地构建需要 JDK 21 和 Android SDK 37.2。执行 `./gradlew :app:testDebugUnitTest :app:assembleDebug`，测试用 APK 位于 `app/build/outputs/apk/debug/app-debug.apk`。

Hook 入口通过 APK 的方法签名、下载动作字符串及作品字段定位。适配范围仍由上面的版本列表控制。

开发者可参阅[运行时冒烟说明](docs/runtime-smoke.md)。
