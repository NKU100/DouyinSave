# 运行时冒烟

冒烟会在同一条公开视频上对比模块关闭和开启时的保存行为。启用后，测试要求原生「保存至相册」只生成一份 MP4，文件出现在相册，且音视频可完整解码。

本地构建需要 JDK 21 和 Android SDK 37.2。执行 `./gradlew :app:testDebugUnitTest :app:assembleDebug`，测试用 APK 位于 `app/build/outputs/apk/debug/app-debug.apk`。

使用专用、已启动的 Android 模拟器，安装支持 API 102 的 LSPosed 和对应版本的抖音，完成抖音首次启动。测试需要 `adb root`，模拟器里的 LSPosed 只安装 DouyinSave。主机需提供 `adb`、Python 3、`ffmpeg` 和 `ffprobe`。

在仓库外创建 JSON 配置。填写以下字段。

| 字段 | 用途 |
| --- | --- |
| `serial` | ADB 列出的模拟器序列号 |
| `avd` | 模拟器的 AVD 名称，供脚本核对目标 |
| `size` | 屏幕宽和高，整数数组 |
| `aid` | 测试作品 ID，数字字符串。原生保存选项应为灰色，作品应能公开播放 |
| `manager.modulesTab` | LSPosed 管理器里「模块」标签的无障碍名称 |
| `manager.moduleCard` | 管理器模块卡片的点击坐标，整数数组 |
| `manager.enableSwitch` | 模块详情页启用开关的点击坐标，整数数组 |

```sh
python3 scripts/smoke.py --fixture "$DOUYINSAVE_SMOKE_FIXTURE" \
  --version "$DOUYIN_VERSION_CODE" --module "$DOUYINSAVE_APK" \
  --output "$SMOKE_OUTPUT"
```

`--output` 使用尚不存在的目录。要在验证前安装抖音，可传入 `--host-apk`。脚本先核对模拟器和屏幕，再执行安装。验证会留下截图、日志、相册状态和解码结果。

GitHub Actions 的 **Build module APK** 在推送到 `main` 或提交面向 `main` 的 PR 时运行单元测试、Lint 和构建，并上传调试 APK。

仓库所有者可从 `main` 手动运行 **Validate DouyinSave runtime**。该流程会先构建本次提交，再把 APK 交给专用 AVD 逐个验证两个抖音版本。准备好带 `douyinsave-avd` 标签的专用 runner 后，将仓库变量 `DOUYINSAVE_AVD_ENABLED` 设为 `true`。在 runner 环境中提供 `DOUYINSAVE_SMOKE_FIXTURE`、`DOUYIN_SMOKE_410101_APK` 和 `DOUYIN_SMOKE_410301_APK` 的绝对路径。

配置文件、抖音 APK 和运行时证据由运行环境保管。Actions 日志只记录每个版本的结果，在 runner 环境中用 `DOUYINSAVE_SMOKE_EVIDENCE_DIR` 指定工作区外的绝对路径，保存详细诊断。
