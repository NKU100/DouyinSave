# 抖音视频保存

启用模块后，在抖音播放普通视频时长按画面，点击「保存至相册」。视频会保存到系统相册的 `Movies/Douyin`。原生选项为灰色时也可以点击，结果以保存提示为准。文件使用抖音提供的播放资源，保留作者已加进画面里的文字和标识。

适配抖音 Android 41.1.0（410101）和 41.3.0（410301），需 Android 10 或以上，以及支持 API 102 的 LSPosed。安装 APK 后只为抖音启用本模块，再彻底退出并重新打开抖音。如果之前启用了验证包，先在 LSPosed 里关闭它。

本地构建需要 JDK 21 和 Android SDK 37.2。执行 `./gradlew :app:testDebugUnitTest :app:assembleDebug`，测试用 APK 位于 `app/build/outputs/apk/debug/app-debug.apk`。

Hook 入口通过 APK 的方法签名、下载动作字符串及作品字段定位。适配范围仍由上面的版本列表控制。

在专用 `DouyinApi37` 模拟器上可以自动验证原生保存流程。测试环境使用 Android 17、1080×2340 和 LSPosed 2.2.1 Manager（英文界面）。在模拟器上完成抖音首次启动、执行 `adb -s emulator-5588 root`，并让 `adb`、Python 3、`ffmpeg` 和 `ffprobe` 在 PATH 中可用。把待测抖音 APK 安装到模拟器，并在此模拟器中只安装 DouyinSave 这一个 LSPosed 模块。然后运行：

```sh
python3 scripts/smoke.py --version 410301 \
  --module app/build/outputs/apk/debug/app-debug.apk \
  --output smoke-evidence/410301
```

脚本在同一作品上对比模块关闭和开启时的保存行为，记录截图、日志、相册状态和完整解码结果。样片若不可访问，或作者开放了下载，可用 `--aid` 指定另一条原生保存项为灰色的公开视频。每次运行请使用新的输出目录。

GitHub Actions 自动执行构建和代码检查。手动触发时打开 `runtime` 可以在带 `douyinsave-avd` 标签的自托管 runner 上执行两版冒烟。runner 需连接已启动的专用模拟器 `emulator-5588`，并通过 `DOUYIN_SMOKE_410101_APK` 和 `DOUYIN_SMOKE_410301_APK` 提供本地 APK 路径。运行证据会保留七天，视频文件留在 runner 本地。
