# 抖音视频保存

[![构建](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2FNKU100%2FDouyinSave%2Fbuild-badge-data%2Fbuild.json)](https://github.com/NKU100/DouyinSave/actions/workflows/build.yml) [![抖音适配](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2FNKU100%2FDouyinSave%2Fcompatibility-badge-data%2Fdouyin.json)](https://github.com/NKU100/DouyinSave/actions/workflows/compatibility.yml)

适配徽章显示最近一次适配流程发现的抖音版本和流程结果。固定样本跑静态回归，绿色表示该候选通过了运行验证。当前模块的支持范围见[已验证版本列表](compatibility/versions.json)。

这是一个 LSPosed 模块，使用抖音自带的「保存至相册」按钮保存普通视频。保存的文件使用抖音播放资源，保留作者加在画面里的文字和标识。

## 安装

设备需运行 Android 10 或更高版本，已 Root，并安装支持 API 102 的 LSPosed。正式 APK 可在 [GitHub Releases](https://github.com/NKU100/DouyinSave/releases/latest) 下载。

1. 安装模块 APK。
2. 在 LSPosed 启用模块，并勾选抖音作用域。
3. 强行停止抖音，再重新打开。

如果安装时提示签名不一致，请先卸载旧调试版模块，再安装正式版并在 LSPosed 中启用。

## 使用

播放普通视频时长按画面，点「保存至相册」。原生选项为灰色时也可以点，结果以保存提示为准。保存成功后可在系统相册查看视频，文件位于 `Movies/Douyin`。

开发与验证见[运行时冒烟说明](docs/runtime-smoke.md)，依赖许可证见[第三方组件声明](THIRD_PARTY_NOTICES.md)。
