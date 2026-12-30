import base64
import copy
import hashlib
import json
import io
import os
import re
import struct
import sys
import tarfile
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import build_catalog
import native_bundle
import native_public


def encoded(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode() + b"\n"


def package(arch):
    # Only the wire header is relevant here. This synthetic file is never executed.
    cpu = {"x86_64": 62, "aarch64": 183}[arch]
    elf = b"\x7fELF\x02\x01\x01".ljust(16, b"\0") + struct.pack("<HH", 3, cpu) + bytes(44)
    image = b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR" + struct.pack(">II", 1, 1) + bytes(9)
    records = {"bin/app": elf, "share/icon.png": image, "licenses/LICENSE": b"fixture"}
    result = io.BytesIO()
    with tarfile.open(fileobj=result, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for name, content in records.items():
            item = tarfile.TarInfo(name)
            item.size = len(content)
            item.mode = 0o755 if name == "bin/app" else 0o644
            tar.addfile(item, io.BytesIO(content))
    return result.getvalue(), sum(map(len, records.values()))


class NativeBundles(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for sub in ("apps", "widgets", "releases"):
            (self.root / sub).mkdir()
        current = patch.object(build_catalog, "ROOT", self.root)
        current.start()
        self.addCleanup(current.stop)
        self.app = {"appId": "org.example.Meter", "key": "meter", "format": "native-bundle",
                    "repository": "Example/Meter", "manifest": "native-release.json",
                    "name": {"en": "Meter"}, "description": {"en": "Process viewer"},
                    "release": {"version": "1.2.3", "tag": "v1.2.3",
                                "manifestFile": "releases/org.example.Meter.native-release.json"}}
        self.payloads = {}
        self.path = self.root / self.app["release"]["manifestFile"]
        self.entry = self.root / "apps/org.example.Meter.json"
        self.data = {"appId": self.app["appId"], "format": self.app["format"],
                     "revision": "a" * 40, "layoutVersion": 1, "version": "1.2.3",
                     "schemaVersion": 2, "bundles": {}}
        for arch in ("x86_64", "aarch64"):
            asset = f"org.example.Meter-1.2.3-linux-{arch}.tar"
            self.payloads[arch], installed = package(arch)
            self.data["bundles"][arch] = {
                "entry": "bin/app", "asset": asset, "os": "linux",
                "abi": "glibc-2.34-qt-6.8", "size": len(self.payloads[arch]), "installedSize": installed,
                "sha256": hashlib.sha256(self.payloads[arch]).hexdigest()}
            (self.root / asset).write_bytes(self.payloads[arch])

    def load(self, obj=None, raw=None):
        self.entry.write_bytes(encoded(self.app))
        self.path.write_bytes(encoded(self.data if obj is None else obj) if raw is None else raw)
        return build_catalog.release_data(build_catalog.load_apps()[0])

    def test_preserves_bytes_and_mixed_formats(self):
        legacy = dict(self.app, appId="org.example.Other", key="other", format="flatpak",
                      manifest="flatpak-release.json", release=None)
        (self.root / "apps/org.example.Other.json").write_bytes(encoded(legacy))
        release = self.load()
        self.assertEqual(base64.b64decode(release["manifest"]), encoded(self.data))
        self.assertEqual([app["format"] for app in build_catalog.load_apps()], ["native-bundle", "flatpak"])
        native_bundle.verify_assets(self.root, self.data, None)
        asset = self.root / self.data["bundles"]["aarch64"]["asset"]
        asset.write_bytes(b"x" * len(self.payloads["aarch64"]))
        with self.assertRaises(ValueError):
            native_bundle.verify_assets(self.root, self.data, None)
        self.app["release"] = None
        self.assertIsNone(self.load())

    def test_rejects_confusing_descriptors_and_versions(self):
        for key, wrong in (("layoutVersion", True), ("schemaVersion", 2.0), ("format", "flatpak"),
                           ("revision", "main"), ("script", "install"), ("bundles", {}),
                           ("bundles", {"arm64": {}}), ("version", "1.2.3-preview")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.load({**self.data, key: wrong})
        for key, wrong in (("os", "windows"), ("abi", "musl"), ("entry", "../../bin/app"),
                           ("asset", "org.example.Meter-1.2.3-linux-aarch64.tar"), ("asset", "/etc/passwd"),
                           ("size", False), ("size", 33554944), ("size", 9876), ("installedSize", -1),
                           ("installedSize", 10240), ("sha256", "z"*64), ("command", "post-install"),
                           ("signature", "YWJj")):
            changed = copy.deepcopy(self.data)
            changed["bundles"]["x86_64"][key] = wrong
            with self.subTest(key=key, wrong=wrong), self.assertRaises(ValueError):
                self.load(changed)
        raw = encoded(self.data)
        for other in (raw[0:1] + b'"layoutVersion":0,' + raw[1:], raw.rstrip(), raw+b" "):
            with self.assertRaises(ValueError):
                self.load(raw=other)
        self.app["postInstall"] = "untrusted"
        with self.assertRaises(ValueError):
            self.load()

    def test_publisher_cannot_be_ignored(self):
        self.app["publisher"] = {"fingerprint": "A"*40, "publicKey": "YWJj"}
        with self.assertRaises(ValueError):
            self.load()
        self.app["release"]["signatureFile"] = self.app["release"]["manifestFile"] + ".sig"
        Path(str(self.path)+".sig").write_bytes(b"not a real signature")
        with self.assertRaises(ValueError):
            self.load()
        for value in self.data["bundles"].values():
            value["signature"] = "YWJj"
        with self.assertRaises(ValueError):
            self.load()

    def test_known_publisher_verification(self):
        # Public, already signed catalog fixture. This checks gpgv and uses no private keys.
        root = Path(__file__).resolve().parents[1]
        source = root / "releases/org.nextks.calendar.flatpak-release.json"
        signature = Path(str(source) + ".sig").read_bytes()
        publisher = json.loads((root / "apps/org.nextks.calendar.json").read_bytes())["publisher"]
        native_bundle.verify_signature(source.read_bytes(), signature, publisher)
        with self.assertRaises(ValueError):
            native_bundle.verify_signature(source.read_bytes() + b"x", signature, publisher)

    def test_isolated_publisher_signatures_and_corruption(self):
        # Disposable, unrelated test identity. Never touches the real release keyring.
        home = self.root / "fixture-key"
        home.mkdir(mode=0o700)

        def gpg(*options, data=b""):
            return subprocess.run(["gpg", "--homedir", str(home), "--batch", "--no-options",
                                   "--pinentry-mode", "loopback", "--passphrase", "", *options],
                                  input=data, capture_output=True, check=True, timeout=25).stdout

        sq = os.environ.get("NATIVE_TEST_SQ")
        if sq:
            # Optional socket-free fixture generator. The verifier is always gpgv.
            def run(*args, data=b""):
                return subprocess.run([sq, "--batch", "--home", "none", *args], input=data,
                                      capture_output=True, check=True, timeout=25).stdout
            key = home / "private"
            run("key", "generate", "--own-key", "--userid", "Fixture <native@example.invalid>",
                "--without-password", "--profile", "rfc4880", "--output", key, "--rev-cert", home / "rev")
            cert = run("keyring", "filter", "--experimental", "--to-cert", key)
            fingerprint = re.search(rb"Fingerprint:\s+([A-F0-9]{40})", run("inspect", data=cert))[1].decode()
            public_key = run("packet", "dearmor", data=cert)

            def sign(payload):
                return run("sign", "--binary", "--signer-file", key, "--signature-file", "-", data=payload)
        else:
            gpg("--quick-generate-key", "Fixture <fixture@example.invalid>", "ed25519", "sign", "1d")
            fingerprint = next(row.split(":")[9] for row in gpg("--with-colons", "--list-keys").decode().splitlines()
                               if row.startswith("fpr:"))
            public_key = gpg("--export")

            def sign(payload):
                return gpg("--detach-sign", "--digest-algo", "SHA256", "--output", "-", data=payload)

        self.app["publisher"] = {"fingerprint": fingerprint, "publicKey": base64.b64encode(public_key).decode()}
        self.app["release"]["signatureFile"] = self.app["release"]["manifestFile"] + ".sig"
        for arch, item in self.data["bundles"].items():
            item["signature"] = base64.b64encode(sign(self.payloads[arch])).decode()
        Path(str(self.path)+".sig").write_bytes(sign(encoded(self.data)))
        self.assertTrue(self.load()["signature"])
        native_bundle.verify_assets(self.root, self.data, self.app["publisher"])
        self.app["publisher"]["fingerprint"] = "B"*40
        with self.assertRaises(ValueError):
            self.load()
        self.app["publisher"]["fingerprint"] = fingerprint
        self.data["bundles"]["x86_64"]["signature"] = base64.b64encode(sign(b"wrong")).decode()
        with self.assertRaises(ValueError):
            self.load()
        with self.assertRaises(ValueError):
            native_bundle.verify_assets(self.root, self.data, self.app["publisher"])

    def test_layout_bounds_and_native_release_origin(self):
        release = self.load()
        upstream = {"native-release.json": encoded(self.data)}
        upstream.update({b["asset"]: (self.root / b["asset"]).read_bytes() for b in self.data["bundles"].values()})
        url = f"https://github.com/{self.app['repository']}/releases/download/v1.2.3/"
        assets = [{"name": name, "size": len(data), "digest": "sha256:" + hashlib.sha256(data).hexdigest(),
                   "state": "uploaded", "browser_download_url": url + name} for name, data in upstream.items()]
        description = dict(draft=False, prerelease=False, tag_name="v1.2.3", assets=assets)
        obj = dict(type="commit", sha=self.data["revision"])

        def fetch(endpoint, limit, attachment=False):
            if attachment:
                self.assertTrue(endpoint.startswith(url))
                data = upstream[endpoint.removeprefix(url)]
                self.assertLessEqual(len(data), limit)
                return data
            self.assertTrue(endpoint.startswith("https://api.github.com/repos/Example/Meter/"))
            return encoded({"object": obj} if "/git/" in endpoint else description)

        with patch.object(native_public, "download", side_effect=fetch):
            native_public.check_public(self.app, release)
            for field in ("draft", "prerelease"):
                description[field] = True
                with self.assertRaises(ValueError):
                    native_public.check_public(self.app, release)
                description[field] = False
            obj["sha"] = "c" * 40
            with self.assertRaises(ValueError):
                native_public.check_public(self.app, release)
            obj["sha"] = self.data["revision"]
            for field, replacement in (("browser_download_url", "https://example.invalid/fake"),
                                       ("size", 2), ("digest", "sha256:" + "0" * 64)):
                original = assets[1][field]
                assets[1][field] = replacement
                with self.assertRaises(ValueError):
                    native_public.check_public(self.app, release)
                assets[1][field] = original
        for endpoint in ("file:///tmp/x", "https://example.invalid/foo", "https://user@github.com/foo",
                         "https://github.com:80/a/b", "https://github.com/asset?id=1"):
            with self.assertRaises(ValueError):
                native_public.download(endpoint, 100, attachment=True)
        bundle = self.data["bundles"]["x86_64"]
        data = self.payloads["x86_64"]
        for corrupted in (data[:100] + b"x" + data[101:], data[:-1] + b"!", data[:1024] + data):
            with self.assertRaises(ValueError):
                native_bundle.check_ustar(corrupted, "x86_64", bundle["installedSize"])
        with self.assertRaises(ValueError):
            native_bundle.check_ustar(data, "aarch64", bundle["installedSize"])
        with self.assertRaises(ValueError):
            native_bundle.check_ustar(data, "x86_64", bundle["installedSize"] + 1)

    def test_assembly_needs_public_verification(self):
        self.load()
        where = self.root / "output" / "catalog.json"
        argv = ["build_catalog.py", "--sequence", "7", "--revision", "1" * 40, "--output", str(where)]
        with patch.object(sys, "argv", argv), patch.object(sys, "stderr", io.StringIO()):
            with self.assertRaises(SystemExit):
                build_catalog.main()
        self.assertFalse(where.exists())
        with patch.object(sys, "argv", argv + ["--verify-native-releases"]), \
                patch.object(native_public, "check_public") as check:
            build_catalog.main()
            check.assert_called_once()
        self.assertEqual(json.loads(where.read_bytes())["apps"][0]["format"], "native-bundle")
