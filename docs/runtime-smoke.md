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

## CI 分工

**Build module APK** 运行单元测试、Lint 和打包，并使用生成的模块 APK 对 `compatibility/regression.json` 中的固定样本跑静态回归。静态探针和 LSPosed 模块共用 `SaveAction.resolve` 和 `LongPressSaveVisibility.resolve`，检查保存操作和长按菜单能否绑定。云端使用记录了下载地址的样本，并校验签名、版本号和 SHA-256。只有本地存档的样本也可通过 `python3 -m scripts.regression --local-apks <目录> --build-tools <Android Build Tools 目录> --output <目录>` 准备，文件名为 `douyin-<versionCode>.apk`。

**Check Douyin compatibility** 每天从[抖音官方下载入口](https://d.toutiao.com/mGFG?apk=1)检查版本，下载失败时改查[应用宝](https://sj.qq.com/appdetail/com.ss.android.ugc.aweme)。手动运行时可以指定精确的官方或应用宝 CDN 下载地址。

模块在运行时尝试唯一匹配保存操作，并校验方法和字段的结构。匹配成功即可启用，匹配失败时沿用抖音原有行为。CI 使用同一套匹配逻辑对历史样本做静态回归，然后在候选 APK 上验证原生保存全链路，无需在构建中预先写入候选版本。

通过本轮固定样本回归后，工作流可以复用 `compatibility/acceptance/` 中记录的运行验收。记录同时匹配 APK 版本、SHA-256、模块及验证代码、首次启动模式。匹配时徽章显示「已兼容」，缺少记录或输入变化时重新跑运行验证。手动指定 APK 或勾选 `verify_runtime` 会强制重跑。

适配流程通过 `-PhostedSoftwareDrawing=true` 为 debug 包选择 `src/hostedSmoke` 的软件绘制实现。该实现仅用于 ReDroid。公开构建的 debug APK 和 release APK 都使用空实现，构建会检查各产物的 DEX。适配徽章的运行结果来自 ReDroid 冒烟包。

云端使用 GitHub 托管的 ARM64 runner，复用 ImPad 固定提交的 ReDroid、Magisk 和 LSPosed 启动代码，以及 Manager 的 UI 自动化。每次验证新建一次性 Android 环境，无需注册专用 runner。仓库 Secret `DOUYINSAVE_SMOKE_AID` 提供公开测试视频。默认使用基本功能模式，只有经授权并设置 `DOUYINSAVE_CI_CONSENT=true` 才在该测试环境同意首次启动协议。验证全程不登录。详细日志、截图和视频保存在运行环境中，公开产物只包含运行结论及诊断阶段。

定时任务或仓库所有者手动查新通过运行验证后，工作流会把验收记录和新增的固定回归样本登记到 `main`，并在运行摘要中给出提交链接。手动指定 APK 时，验收结果保留在该次运行中。已验收版本清单供 CI 使用。
