"""Offline validation of a native-bundle v1 submission. Never executes a package."""
import base64
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
import struct
import tarfile


MAX_BYTES = 32 * 1024 * 1024
PROFILE = "glibc-2.34-qt-6.8"
ARCHES = {"x86_64", "aarch64"}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def signature_bytes(text):
    require(isinstance(text, str) and len(text) <= 65536, "Invalid archive signature")
    raw = base64.b64decode(text, validate=True)
    require(raw and base64.b64encode(raw).decode() == text, "Invalid archive signature encoding")
    return raw


def verify_signature(payload, signature, publisher):
    """Use only the pinned key in an isolated keyring. No network or user keyring."""
    with tempfile.TemporaryDirectory() as work:
        key, sig, data = (Path(work) / f for f in ("key.gpg", "sig", "data"))
        key.write_bytes(base64.b64decode(publisher["publicKey"], validate=True))
        sig.write_bytes(signature)
        data.write_bytes(payload)
        result = subprocess.run(["gpgv", "--homedir", work, "--keyring", str(key),
                                 "--status-fd", "1", "--", str(sig), str(data)],
                                capture_output=True, timeout=15)
        status = result.stdout.decode("utf-8", "replace").splitlines()
        valid = [line.split() for line in status if line.startswith("[GNUPG:] VALIDSIG ")]
        require(result.returncode == 0 and len(valid) == 1 and len(valid[0]) >= 11
                and valid[0][9] in {"8", "9", "10"}
                and valid[0][11 if len(valid[0]) >= 12 else 2] == publisher["fingerprint"]
                and not any(line.startswith("[GNUPG:] " + name + " ") for line in status
                            for name in ("BADSIG", "ERRSIG", "EXPKEYSIG", "REVKEYSIG", "EXPSIG")),
                "Invalid native publisher signature")


def validate_entry(app):
    allowed = {"appId", "key", "format", "manifest", "repository", "name", "description",
               "icon", "publisher", "status", "release"}
    require(not set(app) - allowed and app["manifest"] == "native-release.json",
            "Unexpected native catalog field or manifest")
    if "publisher" in app:
        require(set(app["publisher"]) == {"fingerprint", "publicKey"}, "Unexpected publisher field")
    release = app["release"]
    if release is None:
        return
    path = f"releases/{app['appId']}.native-release.json"
    expected = {"version", "tag", "manifestFile"}
    if "publisher" in app:
        expected.add("signatureFile")
    require(isinstance(release, dict) and set(release) == expected
            and release["manifestFile"] == path
            and ("publisher" not in app or release["signatureFile"] == path + ".sig"),
            "Use the native release files for the exact application ID")


def validate_manifest(raw, manifest, app, signature):
    require(isinstance(manifest, dict) and set(manifest) == {
        "schemaVersion", "format", "layoutVersion", "appId", "version", "revision", "bundles"},
        "Unexpected native manifest fields")
    # One byte representation also excludes duplicate JSON keys, floats, escaped
    # keys and parser disagreements between Python and the Qt client.
    expected = json.dumps(manifest, sort_keys=True, separators=(",", ":"), allow_nan=False).encode() + b"\n"
    require(raw == expected, "Expected canonical native manifest bytes")
    version = manifest["version"]
    require(type(manifest["schemaVersion"]) is int and manifest["schemaVersion"] == 2
            and type(manifest["layoutVersion"]) is int and manifest["layoutVersion"] == 1
            and manifest["format"] == "native-bundle" and manifest["appId"] == app["appId"]
            and re.fullmatch(r"(0|[1-9][0-9]{0,8})(\.(0|[1-9][0-9]{0,8})){2}", version)
            and isinstance(manifest["revision"], str)
            and re.fullmatch(r"[a-f0-9]{40}", manifest["revision"]), "Invalid native release identity")
    bundles = manifest["bundles"]
    require(isinstance(bundles, dict) and bundles and set(bundles) <= ARCHES, "Unsupported native architecture")
    publisher = app.get("publisher")
    fields = {"asset", "sha256", "size", "installedSize", "os", "abi", "entry"}
    if publisher:
        fields.add("signature")
    for arch, bundle in bundles.items():
        name = f"{app['appId']}-{version}-linux-{arch}.tar"
        require(isinstance(bundle, dict) and set(bundle) == fields
                and bundle["os"] == "linux" and bundle["abi"] == PROFILE
                and bundle["entry"] == "bin/app" and bundle["asset"] == name and len(name) <= 240,
                "Unexpected native layout, ABI or asset")
        require(type(bundle["size"]) is int and type(bundle["installedSize"]) is int
                and 0 < bundle["installedSize"] <= bundle["size"] - 2048
                and bundle["size"] <= MAX_BYTES and bundle["size"] % 512 == 0,
                "Invalid native archive size")
        require(isinstance(bundle["sha256"], str) and re.fullmatch(r"[a-f0-9]{64}", bundle["sha256"]),
                "Invalid native archive digest")
        if publisher:
            signature_bytes(bundle["signature"])
    if publisher:
        require(signature, "Missing native manifest signature")
        verify_signature(raw, signature, publisher)
    else:
        require(not signature, "Unpinned native signature")


def check_ustar(payload, arch, installed):
    """Check the same narrow wire format as Settings without unpacking files."""
    needed = {"bin/app", "share/icon.png"}
    seen = set()
    offset = total = 0
    while offset + 512 <= len(payload) and payload[offset]:
        header = payload[offset:offset + 512]
        name = header[:100].split(b"\0", 1)[0].decode("ascii")
        require(name in needed or (re.fullmatch(r"licenses/[A-Za-z0-9][A-Za-z0-9._-]{0,79}", name)
                and ".." not in name), "Unexpected archive path")
        require(name not in seen and len(seen) < 18, "Duplicate or excessive archive entries")
        seen.add(name)
        require(re.fullmatch(rb"[0-7]{11}", header[124:135]), "Invalid USTAR size")
        size = int(header[124:135], 8)
        item = tarfile.TarInfo(name)
        item.size, item.mode = size, 0o755 if name == "bin/app" else 0o644
        require(header == item.tobuf(format=tarfile.USTAR_FORMAT), "Non-canonical USTAR record")
        offset += 512
        end = offset + size
        padded = (end + 511) & ~511
        require(size and padded <= len(payload) and not any(payload[end:padded]), "Invalid file bounds or padding")
        if name == "bin/app":
            require(size >= 64 and payload[offset:offset + 7] == b"\x7fELF\x02\x01\x01"
                    and struct.unpack_from("<HH", payload, offset + 16) == (3, {"x86_64": 62, "aarch64": 183}[arch]),
                    "Expected a 64-bit PIE for the selected architecture")
        elif name == "share/icon.png":
            require(33 <= size <= 512 * 1024 and payload[offset:offset + 8] == b"\x89PNG\r\n\x1a\n"
                    and payload[offset + 12:offset + 16] == b"IHDR"
                    and all(0 < n <= 1024 for n in struct.unpack_from(">II", payload, offset + 16)),
                    "Invalid market icon")
        else:
            require(size <= 1024 * 1024, "License is too large")
        offset = padded
        total += size
    require(needed <= seen and len(seen) >= 3 and installed == total and len(payload) - offset >= 1024
            and not any(memoryview(payload)[offset:]), "Invalid native layout, installed size or trailer")


def verify_asset(data, arch, bundle, publisher):
    require(len(data) == bundle["size"] and hashlib.sha256(data).hexdigest() == bundle["sha256"],
            "Native asset size or digest mismatch")
    if publisher:
        verify_signature(data, signature_bytes(bundle["signature"]), publisher)
    check_ustar(data, arch, bundle["installedSize"])


def verify_assets(folder, manifest, publisher):
    """Review the exact public downloads without running or installing them."""
    for arch, bundle in manifest["bundles"].items():
        asset = folder / bundle["asset"]
        require(asset.is_file() and not asset.is_symlink() and asset.stat().st_size == bundle["size"],
                "Missing or mismatched native asset")
        verify_asset(asset.read_bytes(), arch, bundle, publisher)
