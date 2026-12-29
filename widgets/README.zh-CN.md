# 投稿桌面与 Dock 组件插件

[English](README.md) · [Português (Brasil)](README.pt-BR.md) · [Flatpak 应用投稿](../README.zh-CN.md#开发者如何上架)

**每个版本提交一个 PR，核心文件只有两份。** 插件压缩包保留在作者自己的 GitHub Release。

| 提交到本仓库的文件 | 内容 |
| --- | --- |
| `widgets/<appId>.json` | 插件名称、简介、源码仓库和获批版本，`format` 填 `qml-widget` |
| `releases/<appId>.widget-release.json` | 从作者 Release 原样复制的 `widget-release.json`，不要重新排版 |

## 1. 发布插件

使用 `v1.0.0` 这样的正式标签，上传组件压缩包和[发行清单示例](README.md#1-publish-your-package)对应的 JSON。把示例中的 `size` 和 `sha256` 换成实际压缩包的字节数与小写 SHA-256。`appId` 和 `version` 必须与 `metadata.json` 一致。多组件包使用包 ID。

建议使用 `.tgz` 或 `.tar.gz`，方便用户本地导入。在线目录也接受 `.zip` 和 `.koswidget`，上限为 32 MiB。`metadata.json` 和所引用的 QML 文件放在根目录或唯一的一级子目录中，包内不能包含符号链接。

## 2. 提交目录 PR

按[完整条目示例](README.md#2-open-a-pull-request)填写上述两份文件。名称和简介保留英文回退。使用稳定的反向域名 ID 和 `key`。可选图标放在 `icons/<appId>.png` 并填写 `icon`。如果固定了 `publisher`，还需在 `releases/` 提交清单的独立签名，路径填入 `release.signatureFile`。

在 PR 中附发行链接、截图、许可证、适用风格与容器，说明文件、网络和进程访问。**图库预览也会在 Shell 进程内执行 QML。** 维护者需审核源码和压缩包内容。

## 3. 上架与更新

维护者发布签名目录后，用户在**设置 → 应用与服务 → 插件**中刷新。更新时沿用原 ID 和 `key`，提交新版本和原始清单。停止分发可将 `status` 设为 `withdrawn` 或 `revoked`。维护者统一生成并签署 `widgets.json`。
