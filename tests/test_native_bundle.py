import base64
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import build_catalog
import native_bundle


def encoded(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode() + b"\n"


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
        self.payload = b"test-only digest fixture".ljust(10240, b"\x00")
        self.path = self.root / self.app["release"]["manifestFile"]
        self.entry = self.root / "apps/org.example.Meter.json"
        self.data = {"appId": self.app["appId"], "format": self.app["format"],
                     "revision": "a" * 40, "layoutVersion": 1, "version": "1.2.3",
                     "schemaVersion": 2, "bundles": {}}
        for arch in ("x86_64", "aarch64"):
            asset = f"org.example.Meter-1.2.3-linux-{arch}.tar"
            self.data["bundles"][arch] = {
                "entry": "bin/app", "asset": asset, "os": "linux",
                "abi": "glibc-2.34-qt-6.8", "size": len(self.payload), "installedSize": 1024,
                "sha256": hashlib.sha256(self.payload).hexdigest()}
            (self.root / asset).write_bytes(self.payload)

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
        asset.write_bytes(b"x" * len(self.payload))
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

        gpg("--quick-generate-key", "Fixture <fixture@example.invalid>", "ed25519", "sign", "1d")
        fingerprint = next(row.split(":")[9] for row in gpg("--with-colons", "--list-keys").decode().splitlines()
                           if row.startswith("fpr:"))
        self.app["publisher"] = {"fingerprint": fingerprint, "publicKey": base64.b64encode(gpg("--export")).decode()}
        self.app["release"]["signatureFile"] = self.app["release"]["manifestFile"] + ".sig"

        def sign(payload):
            return gpg("--detach-sign", "--digest-algo", "SHA256", "--output", "-", data=payload)

        signature = base64.b64encode(sign(self.payload)).decode()
        for item in self.data["bundles"].values():
            item["signature"] = signature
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
