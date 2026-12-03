# 抖音视频保存

[![LSPosed 仓库](https://img.shields.io/badge/LSPosed-%E6%A8%A1%E5%9D%97%E4%BB%93%E5%BA%93-blue)](https://github.com/Xposed-Modules-Repo/io.github.nku100.douyinsave) [![最新版](https://img.shields.io/github/v/release/NKU100/DouyinSave?label=%E6%9C%80%E6%96%B0%E7%89%88)](https://github.com/NKU100/DouyinSave/releases/latest) [![许可证](https://img.shields.io/github/license/NKU100/DouyinSave)](https://github.com/NKU100/DouyinSave/blob/main/LICENSE)

[![构建](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2FNKU100%2FDouyinSave%2Fbuild-badge-data%2Fbuild.json)](https://github.com/NKU100/DouyinSave/actions/workflows/build.yml) [![抖音适配](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2FNKU100%2FDouyinSave%2Fcompatibility-badge-data%2Fdouyin.json)](https://github.com/NKU100/DouyinSave/actions/workflows/compatibility.yml)

适配徽章显示最近一次适配流程检查的抖音版本和结果。绿色表示该版本通过了运行验证。 [已验证版本列表](https://github.com/NKU100/DouyinSave/blob/main/compatibility/versions.json)

这是一个 LSPosed 模块，通过抖音长按菜单里的原生「保存至相册」下载无平台水印的普通视频。保存的文件使用抖音播放资源，保留作者加在画面里的文字和标识。

## 下载

- [DouyinSave 最新版](https://github.com/NKU100/DouyinSave/releases/latest)
- [LSPosed 模块仓库最新版](https://github.com/Xposed-Modules-Repo/io.github.nku100.douyinsave/releases/latest)

## 安装与升级

设备需运行 Android 10 或更高版本，已 Root，并安装支持 API 102 的 LSPosed。

1. 安装模块 APK。
2. 在 LSPosed 启用模块，并勾选抖音作用域。
3. 强行停止抖音，再重新打开。

如果安装时提示签名不一致，请先卸载旧调试版模块，再安装正式版并在 LSPosed 中启用。

## 使用

播放普通视频时长按画面，点「保存至相册」。原生选项为灰色时也可以点，结果以保存提示为准。保存成功后可在系统相册查看视频，文件位于 `Movies/Douyin`。

## 反馈

反馈时请附上抖音版本、模块版本、Android 版本和具体现象。 [GitHub Issues](https://github.com/NKU100/DouyinSave/issues)

## 许可证

DouyinSave 自有代码采用 [GPL-3.0-only](https://github.com/NKU100/DouyinSave/blob/main/LICENSE)。第三方组件沿用各自的许可证，详情见[第三方组件声明](https://github.com/NKU100/DouyinSave/blob/main/THIRD_PARTY_NOTICES.md)。

[运行时验证说明](https://github.com/NKU100/DouyinSave/blob/main/docs/runtime-smoke.md)
