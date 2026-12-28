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

## 保存与启动检查

长按菜单和点击保存共用普通视频判断。广告、付费或限免剧集、空视频和无效作品 ID 保留抖音原有行为。普通视频没有可用的 HTTPS 播放地址时，模块给出提示。下载时逐段校验 MP4 顶层容器和响应长度，在发布相册记录前用 Android 媒体提取器确认存在视频样本。失败时清理未发布记录并尝试下一个地址。无声视频也能保存，冒烟用的指定视频则要求音视频都能完整解码。

模块首次匹配成功后，在抖音私有缓存目录写入 `douyinsave-binding`，只记录安装标识和反射所需的名称。下次启动先核对抖音和模块 APK 的安装路径、文件系统设备号、inode、大小、状态变更时间和修改时间，再检查方法签名和字段类型。记录缺失、身份变化或绑定失败时重跑 DexKit。测量缓存收益时应分别在新进程里比较首次扫描和后续命中，避免把同一进程里已加载的类计入收益。

## CI 分工

Android 回归在一次性设备上设置 `DOUYINSAVE_CHECK_MEDIA=true`，先用合成素材运行相册测试。探针只替换 HTTP 响应，使用模块自身的下载和发布逻辑。索引前置的 MP4 被截断、或响应只有音频时，第二个地址的无声视频应原样保存。两个地址都无效时应返回失败，且不留下待发布或已发布的记录。测试只清理本次生成的相册条目。本地运行 `scripts/probe-binding.sh` 时默认只检查绑定。

测试素材只打包到 AndroidTest APK。在 `app/src/androidTest/assets` 下可用以下命令重新生成。

```sh
ffmpeg -f lavfi -i 'color=c=black:s=16x16:r=1:d=2' -c:v libx264 -pix_fmt yuv420p \
  -preset ultrafast -movflags +faststart -bsf:v filter_units=remove_types=6 -fflags +bitexact black.mp4
ffmpeg -f lavfi -i 'anullsrc=r=8000:cl=mono' -t 0.1 -c:a aac -movflags +faststart -fflags +bitexact silence.m4a
```

**Build module APK** 运行单元测试、Lint 和打包，并使用生成的模块 APK 对 `compatibility/regression.json` 中的固定样本跑 Android 回归。普通推送和 PR 仍在独立的模拟器中运行这项检查，不读取验收视频标识。绑定探针和 LSPosed 模块共用 `SaveAction.resolve` 和 `LongPressSaveVisibility.resolve`，每个样本先清除探针缓存并执行完整扫描，再禁止重新扫描，检查缓存恢复是否命中同一保存方法。作业摘要列出通过和跳过的样本。云端使用记录了下载地址的样本，并校验签名、版本号和 SHA-256。只有本地存档的样本也可通过 `python3 -m scripts.regression --local-apks <目录> --build-tools <Android Build Tools 目录> --output <目录>` 准备，文件名为 `douyin-<versionCode>.apk`。

**Check Douyin compatibility** 每天从[抖音官方下载入口](https://d.toutiao.com/mGFG?apk=1)检查版本，下载失败时改查[应用宝](https://sj.qq.com/appdetail/com.ss.android.ugc.aweme)。手动运行时可以指定精确的官方或应用宝 CDN 下载地址。

兼容性入口按完整提交 SHA 调用 [LSPosedModuleCI](https://github.com/NKU100/LSPosedModuleCI)。`ci/apps/douyin.json` 声明国内版包名、签名和记录范围。`ci/douyin.py` 负责下载渠道、固定样本、长按菜单、视频解码和相册判定。该配置未启用自动修复，不需要模型账号。

`compat-checker` 是只依赖 JDK 21 和主机 DexKit 的独立 Gradle 工程。JVM 先对候选和固定样本运行模块同一份 `SaveActionMatcher`，再读取 DEX 元数据核对长按入口、视频模型和播放地址。下载失败、签名不符、历史回归失败都会阻止后续构建和复用。仅本地存档的版本单独列出。

在 Linux 上将框架固定提交检出到 `.module-ci` 或用 `MODULE_CI_ROOT` 指定目录，准备锁文件中的编译依赖后运行 `./gradlew -p compat-checker test installDist`。macOS 本地验证需要从锁定源码另行编译 JNI，再将 `MODULE_CI_DARWIN_JNI` 指向包含 `libdexkit.dylib` 的目录。

仅默认分支的官方定时检查可以复用 `compatibility/acceptance/` 中的记录。版本、APK 摘要、检查结果、固定样本、源码、工具和授权模式都需要匹配。命中时跳过模块构建和设备验收。未命中时才打包测试产物，在同一台 ReDroid 上执行真实绑定、缓存恢复和相册回归，再核验长按、保存和完整解码。手动检查始终重新验证，默认只读。

仓库所有者在 `main` 上勾选 `verify_runtime` 且留空 APK 地址时，若报告确认保存、视频验证或长按 Hook 失败，工作流只撤销版本、APK 哈希和验证指纹都一致的通过记录。历史版本和固定样本仍参与回归。下一轮必须重新通过运行验证才能复用。下载、设备启动、网络等环境异常以及缺少可信报告时保留原记录。保存阶段还需要 Android 侧访问抖音网页和接口域名都得到非服务端错误的 HTTP 响应。相册查询成功但缺少已发布记录才视为相册验证失败。登记或撤销前若 `main` 已前进，本轮不写入。

判断原生版本确实没有保存入口时，必须观察到长按菜单、确认详情页进程仍在运行且进程号未变，并排除网络、登录等异常。切换模块时上一个进程的主动停止记录不影响判断，崩溃记录仍阻止确认。

适配流程通过 `-PhostedSoftwareDrawing=true` 为 debug 包选择 `src/hostedSmoke` 的软件绘制实现。该实现仅用于 ReDroid。公开构建的 debug APK 和 release APK 都使用空实现，构建会检查各产物的 DEX。适配徽章的运行结果来自 ReDroid 冒烟包。

云端使用 GitHub 托管的 ARM64 runner，由公共框架启动 ReDroid、Magisk 和 LSPosed，核对模块开关、作用域和已安装的 APK 字节。每次验证新建一次性 Android 环境，无需注册专用 runner。仓库 Secret `DOUYINSAVE_SMOKE_AID` 提供公开测试视频。默认使用基本功能模式，只有经授权并设置 `DOUYINSAVE_CI_CONSENT=true` 才在该测试环境同意首次启动协议。验证全程不登录。详细日志、截图和视频保存在运行环境中，公开产物只包含运行结论及诊断阶段。

定时任务或仓库所有者在 `main` 勾选 `verify_runtime` 且留空 APK 地址时，运行验证通过后由独立作业将验收记录和新增的固定回归样本登记到 `main`。手动指定 APK 时，验收结果保留在该次运行中。已验收版本清单供 CI 使用。
