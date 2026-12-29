# Submit a QML widget

[简体中文](README.zh-CN.md) · [Português (Brasil)](README.pt-BR.md) · [Flatpak applications](../README.md#submit-an-application)

**One pull request per package version.** Publish the widget in your own GitHub Release. Submit the entry and the original manifest here. Keep the archive in your repository.

## 1. Publish your package

Use a stable tag such as `v1.0.0`. Attach the archive and `widget-release.json`. Prefer `.tgz` or `.tar.gz` for compatibility with local import. The catalog also accepts `.zip` and `.koswidget`. Keep the archive within 32 MiB. Include `metadata.json` and the referenced QML files at the root or in one top-level directory. No symlinks.

Replace the sample size and digest with the exact byte count and lowercase SHA-256 of your uploaded archive. The ID and version must match `metadata.json`. Use the **package ID** even when a package contains several widgets.

```json
{
  "schemaVersion": 2,
  "appId": "org.example.Clock",
  "version": "1.0.0",
  "package": {
    "asset": "clock-1.0.0.tgz",
    "size": 12345,
    "sha256": "0000000000000000000000000000000000000000000000000000000000000000"
  }
}
```

## 2. Open a pull request

Copy the **unchanged bytes** of the released manifest into `releases/org.example.Clock.widget-release.json`. Add `widgets/org.example.Clock.json` using your own values.

```json
{
  "appId": "org.example.Clock",
  "key": "example-clock",
  "format": "qml-widget",
  "name": {"en": "Clock", "zh-CN": "时钟"},
  "description": {"en": "A clock for the desktop and Dock", "zh-CN": "桌面和 Dock 时钟"},
  "repository": "example-org/clock",
  "manifest": "widget-release.json",
  "release": {
    "version": "1.0.0",
    "tag": "v1.0.0",
    "manifestFile": "releases/org.example.Clock.widget-release.json"
  },
  "status": "active"
}
```

Use a stable reverse-domain ID with at least three segments. Each starts with a letter, contains ASCII letters, digits or hyphens and ends with a letter or digit. Keep `key` stable and supply English fallback text. Optional artwork goes in `icons/<appId>.png` and the entry’s `icon` field. If you pin a [publisher](../README.md#trust-and-publication), include the detached manifest signature under `releases/` and set `release.signatureFile` to its path.

## 3. Review and availability

Include a screenshot, license, supported styles, containers and the release URL. Explain file, network and process access. **Gallery previews execute QML inside the shell.** Maintainers review source and archive contents before signing. After the signed catalog is published, refresh **Settings → Applications and services → Plugins**. For updates, keep the same identity and submit the new version and exact manifest. Use `withdrawn` or `revoked` to stop distribution. Maintainers generate `widgets.json` and its signature.
