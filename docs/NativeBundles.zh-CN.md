# 原生 Linux 应用包，第 1 版

[English](NativeBundles.md)

原生应用以当前用户权限直接运行，不具备 Flatpak 沙箱。审核时要检查发布者、构建过程、源码和两种架构的实际成品。适配器和应用可以先行开发，只有已发行的 Settings 能安装、更新、验证和卸载，并且旧客户端仍能载入混合目录后，才切换已签目录的版本。保留旧版和已有用户数据。

## 提交约定

- 使用目录 schema 2 和原有应用 ID。每个 ID 只保留一个条目。`format` 为 `native-bundle`，`manifest` 为 `native-release.json`，标签为精确的 `vX.Y.Z`。三段数字分别为 0 或无前导零的 1 至 9 位数字。目录仍使用原始清单字节的 Base64 封装。
- 将 GitHub Release 原始清单保存在 `releases/<appId>.native-release.json`。按[英文协议](NativeBundles.md)的完整字段和示例生成。使用按键排序、无多余空白和重复键的 ASCII JSON，末尾加一个换行。清单内只使用 40 位小写十六进制提交号。已有客户端能识别普通的 `bundles` 对象，但不能安装这种格式。
- 每个架构使用同一份已核实源码，原生编译和实测。架构只允许 `x86_64` 和 `aarch64`。文件名必须为 `<appId>-<version>-linux-<arch>.tar`。系统为 Linux，现行 ABI 为 `glibc-2.34-qt-6.8`，要求至少 glibc 2.34 和 Qt 6.8 公共 ABI，以及必需的系统库和 QML 模块。兼容性以实测为准。缺依赖时停止，不自动补包、编译或提权。
- 每个包为不超过 32 MiB 的普通 USTAR。仅包含 `bin/app`（0755 的 Linux ELF）、`share/icon.png`（0644，最大 512 KiB、1024 像素见方）及 `licenses/` 下 1 至 16 个常规文件（0644，单文件最多 1 MiB）。许可证文件名匹配 `[A-Za-z0-9][A-Za-z0-9._-]{0,79}`，不含连续点号。禁止目录条目、特殊类型、链接、重复路径、其他路径及脚本。所有者名称为空，UID、GID、时间戳为零。按 512 字节对齐并用零填充，结尾至少两个全零块。`size` 为归档大小，`installedSize` 为未填充的文件大小之和。
- 必须核验目录签名、发布来源和每个归档的 SHA-256。配置了发布者时，其原有密钥先给每个原始归档生成分离签名，将签名字节以 Base64 写入对应的 `signature`，再给最终原始清单签名。`release.signatureFile` 指向 `releases/<appId>.native-release.json.sig`。两种签名都必须匹配固定的主指纹，摘要算法仅允许 SHA-256、SHA-384 或 SHA-512。未配置发布者时省略这两个签名字段。
- 运行 `python3 build_catalog.py --check` 和 `python3 -m unittest discover -s tests`。下载全部选定的原生归档后用 `python3 build_catalog.py --check --check-native-assets <目录>` 复核。该命令不会执行归档中的应用。正式签发前需另行通过客户端安装、更新、失败回退、取消和卸载验收。

## 签名前检查

签名前运行 `python3 build_catalog.py --check --verify-native-releases`。生成含有效原生版本的正式目录也必须加上 `--verify-native-releases`。校验程序逐项核对正式标签、源码提交、原始清单、可选签名和全部原生附件的摘要与 USTAR 布局。校验步骤不使用签名凭据，也不执行安装包。已撤回或停用的条目不依赖仍能下载的附件。兼容 Settings 发布且同架构、同一份归档在目标发行版均通过实际安装运行之前，保留旧目录。
