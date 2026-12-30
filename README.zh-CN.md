# NextKde appCatalog

[English](README.md) · **简体中文** · [Português (Brasil)](README.pt-BR.md)

**[投稿桌面或 Dock 插件](widgets/README.zh-CN.md)** · [投稿 Flatpak 应用](#开发者如何上架) · [维护者发布指南](MAINTAINING.zh-CN.md)

在自己的 GitHub Release 发布安装包，向本仓库提交版本条目和原始发行清单。维护者审核并发布签名目录后，用户即可在设置中刷新目录。

## 开发者如何上架

1. 准备稳定的应用 ID 和 Flatpak 单文件包，在自己的 GitHub 仓库创建正式 Release，tag 使用 `vX.Y.Z`，不使用草稿或预发行。
2. 上传 `.flatpak` 包及对应发行清单（见 [发行协议](RELEASE-CONTRACT.zh-CN.md)）。SHA-256 必填，开发者签名可选。
3. 在 `apps/` 新建 `<appId>.json`，按下面的条目格式提交 PR。
4. 维护者核对仓库归属、应用身份、安装权限和发行附件，合并后发布签名目录。客户端刷新后即可显示。

```json
{
  "appId": "org.example.Notes",
  "key": "notes",
  "format": "flatpak",
  "name": {"en": "Notes", "zh-CN": "笔记"},
  "description": {"en": "A small notes application", "zh-CN": "轻量笔记应用"},
  "repository": "example-org/notes",
  "manifest": "flatpak-release.json",
  "icon": "icons/org.example.Notes.png",
  "release": {"version": "1.2.0", "tag": "v1.2.0", "manifestFile": "releases/org.example.Notes.flatpak-release.json"},
  "status": "active"
}
```

`repository` 必须是 GitHub 的 `owner/repository`。Flatpak 应用放在 `apps/`，QML 插件放在 `widgets/`。详见[Qt 打包指南](docs/QtRuntime.zh-CN.md)、[多语言约定](docs/Localization.zh-CN.md)和[发行协议](RELEASE-CONTRACT.zh-CN.md)。

可选 `publisher` 包含 `fingerprint`（完整主密钥指纹）及 `publicKey`（二进制公钥的 Base64）。一旦配置，客户端严格要求 `.sig` 和包内 commit 签名，不会因签名缺失或失败退回无签名模式。目录签名覆盖原始清单中的安装包摘要，上游同时替换包和清单也不能改变已批准的摘要；信任依赖目录维护者审核与签名密钥。

每个应用新版都需提交目录 PR，固定批准版本及原始发行清单；客户端只比较目录与本地版本，不逐仓库扫描。下架可将 `status` 改为 `withdrawn` 或删除条目；停止信任可用 `revoked`。这些操作阻止后续安装/更新，不删除用户已有应用或资料。

## 维护者发布目录

完整步骤见[维护指南](MAINTAINING.zh-CN.md)。可在虚拟机生成/验签、在保管密钥的机器签名后手工发布，无需把私钥上传 GitHub；以下是可选的 Actions 流程。

PR 工作流只检查数据结构，不下载或运行投稿者的程序，不接触签名私钥。

1. 审核并合并投稿。在 GitHub 设置 `catalog-release` environment，由维护者配置审批人员。
2. environment secret `CATALOG_SIGNING_PRIVATE_KEY` 保存 ASCII armored 签名私钥；需要口令时配置 `CATALOG_SIGNING_PASSPHRASE`。
3. 目录内容合入 `main` 后，审批自动发起的 **Publish catalog**。工作流自动编号。默认有效期 30 天，没有内容变更时也可在到期前手动发起续期。
4. 工作流分别签名并验签，向同一正式 Release 上传两份目录和两份签名。

发布必须使用信任根对应的私钥。仓库中的 `catalog-public.gpg` 及 `catalog-fingerprint.txt` 是当前客户端 bootstrap 信任根的公开信息；私钥不在仓库中。当前沿用核心已内置的发布公钥作为启动信任根，不自动生成或偷偷替换密钥。若改用独立目录密钥，首次客户端发行前必须同步 pin 新公钥。

初始五款应用保留现有开发者签名要求。目录发布不会自动替这些应用创建可安装的 Release。

本地准备（在开发虚拟机执行）：

```sh
python3 build_catalog.py --check
python3 build_catalog.py --sequence 1
# 用真实维护者密钥签原始文件，签完不得重新格式化 JSON。
gpg --batch --armor --detach-sign --output dist/catalog.json.sig dist/catalog.json
gpg --batch --armor --detach-sign --output dist/widgets.json.sig dist/widgets.json
```

## 第三方目录

复制时还需修改发布工作流的 `--source-id nextkde`，详见维护指南。可以复制此仓库的格式，在自己的 GitHub 仓库发布签名目录。`sourceId` 必须与用户添加时填写的来源标识一致，使用自己的公钥和完整指纹。

用户在 Settings → 应用与服务 → 管理应用来源中，填写来源标识、GitHub 仓库、公钥文件路径及完整指纹，明确选择信任后添加。公钥文件为 `gpg --export KEY > catalog-public.gpg` 产生的二进制文件。

不同目录不能静默覆盖相同应用 ID。下架或移除目录后仍保留已安装应用的打开/卸载入口。

目录签名证明目录由受信维护者发布；摘要证明下载与发行清单一致。这些均不保证应用没有恶意行为或漏洞。

开发者投稿前可使用[测试模式与 Release 选择](docs/DeveloperTesting.zh-CN.md)。测试模式保留原应用 ID，恢复正式版需自行卸载重装。

投稿细节见[批准版本与仓库图标](docs/PinnedReleases.zh-CN.md)。schema 2 需要兼容的 Settings 客户端。
