# 抖音视频保存

[![构建](https://github.com/NKU100/DouyinSave/actions/workflows/build.yml/badge.svg?branch=main)](https://github.com/NKU100/DouyinSave/actions/workflows/build.yml)
[![自动适配检查](https://github.com/NKU100/DouyinSave/actions/workflows/compatibility.yml/badge.svg?branch=main)](https://github.com/NKU100/DouyinSave/actions/workflows/compatibility.yml)

启用模块后，在抖音播放普通视频时长按画面，点击「保存至相册」。视频会保存到系统相册的 `Movies/Douyin`。原生选项为灰色时也可以点击，结果以保存提示为准。文件使用抖音提供的播放资源，保留作者已加进画面里的文字和标识。

适配抖音 Android 41.1.0（410101）和 41.3.0（410301），需 Android 10 或以上，以及支持 API 102 的 LSPosed。安装 APK 后只为抖音启用本模块，再彻底退出并重新打开抖音。

Hook 入口通过 APK 的方法签名、下载动作字符串及作品字段定位。适配范围由[已验证的版本列表](compatibility/versions.json)控制。适配检查徽章反映最近一次工作流状态，候选版本的设备验证结果见对应运行记录。

开发者可参阅[运行时冒烟说明](docs/runtime-smoke.md)和[第三方组件声明](THIRD_PARTY_NOTICES.md)。
