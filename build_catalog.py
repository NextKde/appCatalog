#!/usr/bin/env python3
"""Validate submissions and assemble a catalog. Signing is a separate maintainer step."""
import argparse
import base64
import datetime as dt
import json
from pathlib import Path
import re
import hashlib
import struct
import subprocess

import native_bundle

ROOT = Path(__file__).resolve().parent

def validate_locales(value, maximum):
    if not isinstance(value, dict) or not 1 <= len(value) <= 32 or not value.get("en"):
        raise ValueError("Localized fields require an English fallback and at most 32 locales")
    for locale, text in value.items():
        if not re.fullmatch(r"[a-z]{2,3}(-[A-Za-z0-9]{2,8})*", locale):
            raise ValueError("Invalid locale tag")
        if not isinstance(text, str) or not text.strip() or len(text) > maximum:
            raise ValueError("Invalid localized text length")
        if any(ord(c) < 32 or 127 <= ord(c) <= 159 for c in text):
            raise ValueError("Localized text must not contain control characters")

def local_file(name, prefix, maximum):
    if not isinstance(name, str) or not re.fullmatch(prefix + r"/[A-Za-z0-9][A-Za-z0-9._-]+", name) or ".." in name:
        raise ValueError("Invalid repository asset path")
    path = ROOT / name
    if path.is_symlink() or path.parent.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(ROOT.resolve()):
        raise ValueError("Repository assets must be regular local files")
    data = path.read_bytes()
    if not data or len(data) > maximum:
        raise ValueError("Repository asset size is invalid")
    return data

def validate_widget_manifest(manifest):
    if set(manifest) != {'schemaVersion', 'appId', 'version', 'package'}:
        raise ValueError('Expected only schemaVersion, appId, version and package')
    package = manifest['package']
    if not isinstance(package, dict) or set(package) != {'asset', 'size', 'sha256'}:
        raise ValueError('Expected only asset, size and sha256 in widget package')
    if not isinstance(package["asset"], str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,140}\.(tar\.gz|tgz|zip|koswidget)', package['asset']):
        raise ValueError('Invalid widget archive filename')
    if type(package['size']) is not int or not 1 <= package['size'] <= 32 * 1024**2:
        raise ValueError('Expected a widget archive of 1 byte to 32 MiB')
    if not isinstance(package["sha256"], str) or not re.fullmatch(r'[0-9a-f]{64}', package['sha256']):
        raise ValueError('Invalid widget SHA-256')
    if any(int(n) >= 2**64 for n in manifest['version'].split('-')[0].split('.')):
        raise ValueError('Widget version exceeds the client limit')


def validate_flatpak_manifest(manifest, app):
    if not re.fullmatch(r'[0-9a-f]{40}', manifest.get('revision', '')):
        raise ValueError('Invalid Flatpak revision')
    bundles = manifest.get("bundles")
    if not isinstance(bundles, dict) or not 1 <= len(bundles) <= 16:
        raise ValueError("Missing package architectures")
    for arch, bundle in bundles.items():
        if not re.fullmatch(r"[a-zA-Z0-9_]+", arch) or bundle.get("ref") != f"app/{app['appId']}/{arch}/stable":
            raise ValueError("Invalid Flatpak reference")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*\.flatpak", bundle.get("asset", "")):
            raise ValueError("Invalid GitHub Release package filename")
        for field in ("sha256", "commit", "metadataSha256"):
            if not re.fullmatch(r"[0-9a-f]{64}", bundle.get(field, "")):
                raise ValueError("Missing package digest or commit")
        for field in ("size", "installedSize"):
            if type(bundle.get(field)) is not int or not 0 <= bundle[field] <= 2 * 1024**3 or (field == "size" and not bundle[field]):
                raise ValueError("Invalid package size")
        metadata = base64.b64decode(bundle.get("metadata", ""), validate=True)
        if not metadata or hashlib.sha256(metadata).hexdigest() != bundle["metadataSha256"]:
            raise ValueError("Metadata digest mismatch")
        refs = [bundle.get("runtime")] + bundle.get("requiredExtensions", [None])
        if not isinstance(bundle.get("requiredExtensions"), list) or len(refs) > 129:
            raise ValueError("Missing runtime/extension plan")
        for reference in refs:
            if not isinstance(reference, dict) or not re.fullmatch(r"runtime/[A-Za-z0-9.\-]+/[A-Za-z0-9_\-]+/[A-Za-z0-9_.\-]+", reference.get("ref", "")):
                raise ValueError("Invalid runtime reference")


def release_data(app):
    release = app.get("release")
    if release is None:
        return None
    version = release.get("version", "")
    if not re.fullmatch(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(-[0-9A-Za-z.-]+)?", version) or len(version) > 100 or release.get("tag") != "v" + version:
        raise ValueError("Invalid approved version/tag")
    data = local_file(release.get("manifestFile"), "releases", 256 * 1024)
    manifest = json.loads(data)
    if (not isinstance(manifest, dict) or manifest.get("schemaVersion") != 2
            or manifest.get("appId") != app["appId"] or manifest.get("version") != version):
        raise ValueError("Manifest must match the approved application/version")
    signature = local_file(release["signatureFile"], "releases", 65536) if release.get("signatureFile") else b""
    if app.get("publisher") and not signature:
        raise ValueError("Pinned developer key requires its manifest signature")
    if app["format"] == "native-bundle":
        native_bundle.validate_manifest(data, manifest, app, signature)
    elif app["format"] == "qml-widget":
        validate_widget_manifest(manifest)
    else:
        validate_flatpak_manifest(manifest, app)
    return {"version": version, "tag": release["tag"], "manifest": base64.b64encode(data).decode(), "signature": base64.b64encode(signature).decode()}

def icon_data(app):
    name = app.get("icon")
    if name is None:
        return None
    if name != "icons/" + app["appId"] + ".png":
        raise ValueError("Use icons/<appId>.png")
    data = local_file(name, "icons", 512 * 1024)
    if len(data) < 33 or data[:8] != bytes.fromhex("89504e470d0a1a0a") or data[12:16] != b"IHDR" or not all(0 < n <= 1024 for n in struct.unpack(">II", data[16:24])):
        raise ValueError("Use a PNG icon no larger than 1024 x 1024 and 512 KiB")
    return {"sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}

def load_entries(directory, allowed_formats):
    apps, ids, keys = [], set(), set()
    for path in sorted((ROOT / directory).glob("*.json")):
        raw = local_file(f"{directory}/{path.name}", directory, 128 * 1024)
        app = json.loads(raw)
        app_id, key = app["appId"], app["key"]
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*(\.[A-Za-z][A-Za-z0-9_-]*){2,}", app_id) or len(app_id) > 200:
            raise ValueError(f"Invalid appId: {path.name}")
        if path.name != app_id + ".json" or app_id in ids or key in keys:
            raise ValueError(f"Duplicate identity or wrong filename: {path.name}")
        if not re.fullmatch(r"[a-z][a-z0-9-]{0,63}", key):
            raise ValueError("Invalid application key")
        repo = app["repository"]
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.-]+", repo) or ".." in repo or len(repo) > 200:
            raise ValueError("Use a GitHub owner/repository, not a URL")
        if app["format"] not in allowed_formats:
            raise ValueError(f"{directory}/{path.name} requires format {allowed_formats}")
        if app["format"] == "qml-widget":
            if len(app_id) > 192 or any(len(part) > 63 or part.endswith('-') or '_' in part for part in app_id.split('.')):
                raise ValueError(f"Invalid widget package ID: {app_id}")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,180}\.json", app["manifest"]):
            raise ValueError("Invalid release manifest filename")
        validate_locales(app.get("name"), 120)
        validate_locales(app.get("description"), 600)
        if app.get("status", "active") not in ("active", "withdrawn", "revoked"):
            raise ValueError("Invalid entry status")
        if "publisher" in app:
            publisher = app["publisher"]
            if not isinstance(publisher, dict) or not publisher:
                raise ValueError("Invalid optional publisher")
            if not re.fullmatch(r"[0-9A-F]{40}([0-9A-F]{24})?", publisher["fingerprint"]):
                raise ValueError("Use the full primary key fingerprint")
            key_bytes = base64.b64decode(publisher["publicKey"], validate=True)
            if not key_bytes or len(publisher["publicKey"]) > 65536:
                raise ValueError("Invalid exported public key")
        forbidden = {"command", "installCommand", "script", "installRoot", "executable"}.intersection(app)
        if forbidden:
            raise ValueError(f"Catalogs cannot supply commands: {forbidden}")
        if "release" not in app:
            raise ValueError("Specify an approved release or explicit null for unavailable packages")
        if app["format"] == "native-bundle":
            native_bundle.validate_entry(app)
        release_data(app)
        icon_data(app)
        ids.add(app_id); keys.add(key); apps.append(app)
    if len(apps) > 1000:
        raise ValueError("Too many entries")
    return apps

def load_apps():
    return load_entries("apps", ("flatpak", "native-bundle"))


def load_widgets():
    return load_entries("widgets", ("qml-widget",))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--verify-native-releases", action="store_true",
                        help="Check public GitHub tags, original manifests and archives for active native pins")
    parser.add_argument("--check-native-assets", type=Path,
                        help="Directory of the downloaded native archives to verify in --check mode")
    parser.add_argument("--source-id", default="nextkde")
    parser.add_argument("--sequence", type=int)
    parser.add_argument("--valid-days", type=int, default=30)
    parser.add_argument("--output", type=Path, default=ROOT / "dist/catalog.json")
    parser.add_argument("--repository", default="NextKde/appCatalog")
    parser.add_argument("--revision", help="Full catalog Git commit containing the reviewed icons")
    args = parser.parse_args()
    catalogs = {"apps": load_apps(), "widgets": load_widgets()}
    selected = [a for a in catalogs["apps"] if a["format"] == "native-bundle" and a["release"]
                and a.get("status", "active") == "active"]
    if selected and not args.check and not args.verify_native_releases:
        parser.error("Catalog assembly with active native releases requires --verify-native-releases")
    if args.verify_native_releases:
        from native_public import check_public
        for app in selected:
            check_public(app, release_data(app))
    if args.check_native_assets:
        if not args.check:
            parser.error("--check-native-assets requires --check")
        if not selected:
            parser.error("No approved native assets to check")
        for app in selected:
            data = base64.b64decode(release_data(app)["manifest"])
            native_bundle.verify_assets(args.check_native_assets, json.loads(data), app.get("publisher"))
    if args.check:
        # Validate the fully encoded size without requiring a checkout or writing files.
        if args.sequence is None:
            args.sequence = 9007199254740991
        if args.revision is None:
            args.revision = "0" * 40
    if not re.fullmatch(r"[a-z][a-z0-9-]{0,63}", args.source_id):
        parser.error("Invalid source ID")
    if args.sequence is None or not 1 <= args.sequence <= 9007199254740991 or not 1 <= args.valid_days <= 90:
        parser.error("A positive increasing sequence and 1–90 valid days are required")
    revision = args.revision or subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    if not re.fullmatch(r"[0-9a-f]{40}", revision) or not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", args.repository) or ".." in args.repository:
        parser.error("Use a GitHub repository and full immutable Git commit")
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    outputs = {"apps": args.output, "widgets": args.output.with_name("widgets.json")}
    if outputs["apps"] == outputs["widgets"]:
        parser.error("Reserve widgets.json for the plugin catalog")
    payloads = {}
    for kind, apps in catalogs.items():
        for app in apps:
            app["release"] = release_data(app)
            icon = icon_data(app)
            if icon is not None:
                icon["url"] = f"https://raw.githubusercontent.com/{args.repository}/{revision}/{app['icon']}"
                app["icon"] = icon
        catalog = {"schemaVersion": 2, "sourceId": args.source_id, "sequence": args.sequence,
                   "issuedAt": now.isoformat().replace("+00:00", "Z"),
                   "expiresAt": (now + dt.timedelta(days=args.valid_days)).isoformat().replace("+00:00", "Z"),
                   kind: apps}
        data = (json.dumps(catalog, ensure_ascii=False, indent=2) + "\n").encode()
        if len(data) > 4 * 1024 * 1024:
            raise ValueError("Catalog exceeds the client limit")
        payloads[kind] = data
    if args.check:
        print(f"Validated {len(catalogs['apps'])} applications and {len(catalogs['widgets'])} widgets")
        return
    args.output.parent.mkdir(parents=True, exist_ok=True)
    for kind, path in outputs.items():
        path.write_bytes(payloads[kind])

if __name__ == "__main__":
    main()
