# Native Linux bundles, layout 1

[简体中文](NativeBundles.zh-CN.md)

A native app runs with the user's normal host permissions. It has no Flatpak sandbox. A catalog reviewer must inspect the source, build, binaries and maintainer identity accordingly. Approving one release authorizes only the immutable assets named by that submission.

## Compatibility and rollout

Use a schema-2 application with `format: native-bundle` and `manifest: native-release.json`. The approved tag is exactly `vX.Y.Z`. Each component is a nonnegative integer of at most nine digits with no leading zeroes. Use the stable app ID and one record per ID. A developer must first publish a fully tested Settings adapter. Do not replace an existing production selection merely because a native release exists. Check a mixed catalog against both the shipping client and the new client. Older clients can parse the ordinary `bundles` map but cannot manage a native installation.

Commit the exact original bytes as `releases/<appId>.native-release.json`. No release or icon files are needed to change support for this protocol alone. Never include a command, a script, a URL, a desktop entry or an install path. The signed catalog embeds the same Base64 release envelope used by other package types. Publishing the application and signing a new catalog sequence are separate operations.

## Wire format

The JSON object below is shown indented for clarity. The wire representation is ASCII JSON with lexicographically sorted keys, no insignificant whitespace, no duplicate keys and one final LF. Use `json.dumps(data, sort_keys=True, separators=(",", ":")).encode() + b"\n"` in Python. Replace the sample identity, sizes and hashes with real values.

```json
{
  "schemaVersion": 2,
  "format": "native-bundle",
  "layoutVersion": 1,
  "appId": "org.example.Meter",
  "version": "1.2.3",
  "revision": "<40 lowercase hex characters>",
  "bundles": {
    "x86_64": {
      "asset": "org.example.Meter-1.2.3-linux-x86_64.tar",
      "os": "linux",
      "abi": "glibc-2.34-qt-6.8",
      "entry": "bin/app",
      "size": 10240,
      "installedSize": 2048,
      "sha256": "<SHA-256 of this exact tar file>"
    }
  }
}
```

Include one or both of `x86_64` and `aarch64`, each built and run natively at the same reviewed revision. The asset name is exactly `<appId>-<version>-linux-<arch>.tar`. The profile requires glibc 2.34 or newer, the Qt 6.8 public ABI or later Qt 6, and the supported system libraries and QML modules. Qt private APIs, musl, custom loaders, privately bundled libraries, install scripts and dependency installation are outside this profile. A minimum ABI does not guarantee every distribution works. Run the installed executable on the target environments.

Use uncompressed POSIX USTAR regular files only, with zero UID, GID and timestamp, empty owner names, no extended headers, no prefixes, links, special entries, duplicate names or extra paths. Include `bin/app` (0755, Linux ELF), `share/icon.png` (0644, PNG at most 512 KiB and 1024 pixels per side) and 1–16 files in `licenses/` (0644, 1 MiB each at most). License filenames must match `[A-Za-z0-9][A-Za-z0-9._-]{0,79}` and contain no consecutive dots. No directory entries. Use zero padding to 512-byte blocks and end with at least two full zero blocks. The full archive must fit 32 MiB. `installedSize` sums the unpadded regular files. Use Python's `tarfile.USTAR_FORMAT` with fresh TarInfo records.

## Publication checks

Catalog authentication and package SHA-256 are mandatory. A pinned publisher additionally signs **each raw tar** and the final raw manifest using the existing trusted key. Include the binary detached tar signature as canonical Base64 in the corresponding bundle's `signature`. Publish `native-release.json.sig` and submit it as `releases/<appId>.native-release.json.sig` via `release.signatureFile`. Both signatures must validate against the same primary fingerprint with SHA-256, SHA-384 or SHA-512. With no pinned publisher, omit both signature fields. A consumer may never discard a configured publisher to complete an install.

Review exact tag and asset origins on GitHub. Run `python3 build_catalog.py --check`, `python3 -m unittest discover -s tests` and `python3 build_catalog.py --check --check-native-assets /path/to/downloaded/archives`. The last check validates the downloaded bytes and required signatures without running the apps. It expects all selected native archives in that directory. Runtime, installation, cancellation, rollback and uninstall still require client acceptance. Do not publish a catalog change until those gates pass.

## Signing gate

Run `python3 build_catalog.py --check --verify-native-releases` before signing. For active native pins, assembly also requires `--verify-native-releases`. This verifies the stable public GitHub tag against the source commit, compares the original manifest and optional signature, checks all attachment digests and inspects the bounded USTAR layout without executing a package. The verification step has no signing credentials. Inactive and withdrawn entries do not require a reachable download. Preserve the old catalog until a compatible Settings release exists and identical archive hashes have run on each supported distribution per architecture.
