"""One fixed KMusic handoff. This file never executes the application or downloads code."""
import base64
import configparser
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess as sp
import sys
import tarfile
import tempfile
import zipfile

import gi
gi.require_version("Flatpak", "1.0")
gi.require_version("OSTree", "1.0")
from gi.repository import Flatpak, Gio, GLib, OSTree


ROOT = Path(__file__).resolve().parents[2]
TEMP = Path(os.environ["RUNNER_TEMP"]).resolve()
INPUT = TEMP / "kmusic-034-input"
WORK = TEMP / "kmusic-034-work"
FINAL = TEMP / "kmusic-034-signed"
KEY = ROOT / "catalog-public.gpg"
PRIMARY = "3751DC833ED4BC7E797A9766ADF7411B531A56B4"
APP = "org.nextkde.KMusic"
ARCHES = ("x86_64", "aarch64")
VERSION = "0.3.4"
REVISION = "97d684fdb0f177e5f727c2f10736d53e767c50dd"
MANIFEST = "flatpak-release.json"
HEADER = dict(schemaVersion=2, appId=APP, version=VERSION, revision=REVISION)


def check(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read(path, limit=512 * 1024):
    info = path.lstat()
    check(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and 0 < info.st_size <= limit, "Unexpected file")
    return path.read_bytes()


# Signed catalog-17 (0.3.3) metadata, prior to granting the single palette name.
BASE_METADATA = {
    "x86_64": "69bc66382981d62f5d71bc661571766838b124edaff7bc0150461605acbbb9f3",
    "aarch64": "4dfc6b06f81cad6bf643758a648f221f1a57c4c6b745e39cc8583525ffab0e91",
}
SCOPES = ("Context", "Session Bus Policy", "System Bus Policy", "Environment")
PALETTE_NAME = "org.nextkde.WallpaperPalette1"


def permissions(raw):
    check(0 < len(raw) <= 65536 and b"\0" not in raw, "Invalid metadata bytes")
    config = configparser.ConfigParser(interpolation=None, delimiters=("=",), strict=True)
    config.optionxform = str
    config.read_string(raw.decode("utf-8"))
    allowed = {"Application", "Build", "Extension org.nextkde.KMusic.Debug", *SCOPES}
    check(not config.defaults() and set(config.sections()) <= allowed and "Context" in config,
          "Unexpected metadata groups")
    result = {key: dict(config[key]) if key in config else {} for key in SCOPES}
    for key, value in result["Context"].items():
        fields = [s for s in value.split(";") if s]
        check(all("\\" not in s and s.strip() == s and "\n" not in s for s in fields),
              "Invalid Context permission encoding")
        result["Context"][key] = sorted(set(fields))
    return result


def previous_metadata(arch):
    plan = json.loads(read(ROOT / "releases" / f"{APP}.flatpak-release.json"))
    entry = plan["bundles"][arch]
    raw = base64.b64decode(entry["metadata"], validate=True)
    check(plan["appId"] == APP and plan["version"] == "0.3.3"
          and plan["revision"] == "35f9f7f94ecc527bed03910489f00fd91d1bba0d"
          and digest(raw) == entry["metadataSha256"] == BASE_METADATA[arch], "Wrong permissions baseline")
    return raw


def verify_permissions(arch, raw, *, previous=False):
    target = permissions(previous_metadata(arch))
    check(PALETTE_NAME not in target["Session Bus Policy"], "Unexpected old palette grant")
    if not previous:
        target["Session Bus Policy"][PALETTE_NAME] = "talk"
    check(permissions(raw) == target, "Unapproved effective Flatpak permissions")
    return target


def policy():
    raw = read(Path(__file__).with_name("lock.json"))
    check(digest(raw) == "8d6bf684aa7a7bb56c5fbb77e6b9873ab8143d974ee853008d5257a1246f523c",
          "Release authorization changed")
    lock = json.loads(raw)
    entry = json.loads(read(ROOT / "apps" / f"{APP}.json"))
    check(entry["appId"] == APP and entry["status"] == "active" and entry["format"] == "flatpak"
          and entry["repository"] == lock["repository"] == "NextKde/NkMusic"
          and entry["manifest"] == MANIFEST and entry["release"]["version"] == "0.3.3",
          "Unexpected catalog baseline")
    check(lock["appId"] == APP and lock["version"] == VERSION and lock["revision"] == REVISION
          and set(lock["architectures"]) == set(ARCHES), "Unexpected source")
    check(read(ROOT / "catalog-fingerprint.txt").decode().strip() == entry["publisher"]["fingerprint"]
          == lock["fingerprint"] == PRIMARY and digest(read(KEY)) ==
          "b787e745332613288928929d4091038700fe83165aa361f8502ad5d20d8e8429"
          and base64.b64decode(entry["publisher"]["publicKey"], validate=True) == read(KEY),
          "Catalog and publisher keys must both match the approved public key")
    return lock["architectures"]


def run(*args, **options):
    return sp.run(args, check=True, timeout=120, stdout=sp.PIPE, **options).stdout


def zip_members(pin, allowed):
    raw = read(INPUT / f"{pin['id']}.zip", pin["size"])
    check(len(raw) == pin["size"] and digest(raw) == pin["sha256"], "Archive digest or length mismatch")
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        members = archive.infolist()
        check(len(members) == len(allowed) and {m.filename for m in members} == set(allowed), "Unknown ZIP entries")
        for item in members:
            check(item.orig_filename == item.filename and stat.S_ISREG(item.external_attr >> 16)
                  and not (item.flag_bits & 1) and 0 < item.file_size <= allowed[item.filename], "Bad ZIP entry")
        return {m.filename: archive.read(m) for m in members}


def safe_member(member, seen):
    path = PurePosixPath(member.name)
    check(path.parts and path.parts[0] == "kmusic-repo" and str(path) == member.name
          and ".." not in path.parts and "\\" not in member.name and path not in seen
          and member.type in (tarfile.REGTYPE, tarfile.DIRTYPE) and not member.linkname
          and not member.mode & 0o7000 and 0 <= member.size <= 48 * 1024**2
          and len(seen) < 1000, "Unsafe or duplicate TAR member")
    seen.add(path)


def archive_repo(arch, pin, dest):
    raw = zip_members(pin["ostree"], {"kmusic-ostree.tar": 64 * 1024**2})["kmusic-ostree.tar"]
    check(digest(raw) == pin["tarSha256"], "Wrong tar")
    run("ostree", f"--repo={dest}", "init", "--mode=archive-z2")
    seen = set()
    ref = f"app/{APP}/{arch}/stable"
    found = False
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as tar:
        for item in tar:
            safe_member(item, seen)
            # Only materialize content-addressed objects. Never trust a config, hooks or refs from a tar.
            if item.isdir():
                continue
            name = item.name.removeprefix("kmusic-repo/")
            if name.startswith("objects/"):
                check(re.fullmatch(r"objects/[0-9a-f]{2}/[0-9a-f]{62}\.(filez|dirtree|dirmeta|commit)", name),
                      "Unexpected OSTree object")
                path = dest / name
                path.parent.mkdir(exist_ok=True)
                with path.open("xb") as out:
                    out.write(tar.extractfile(item).read())
            elif name == "refs/heads/" + ref:
                check(tar.extractfile(item).read() == (pin["commit"] + "\n").encode(), "Reference changed")
                found = True
    check(found, "Missing app reference")
    run("ostree", f"--repo={dest}", "refs", "--create=" + ref, pin["commit"])
    check_repo(dest, arch, pin)
    print(arch, "archived OSTree fsck, commit and metadata verified", pin["commit"], flush=True)


def commit_file(path, commit):
    return path / "objects" / commit[:2] / (commit[2:] + ".commit")


def check_repo(path, arch, pin):
    repo = ["ostree", f"--repo={path}"]
    run(*repo, "fsck", "--quiet")
    ref = f"app/{APP}/{arch}/stable"
    check(run(*repo, "rev-parse", ref).decode().strip() == pin["commit"]
          and digest(read(commit_file(path, pin["commit"]))) == pin["commit"]
          and digest(run(*repo, "cat", ref, "/metadata")) == pin["metadataSha256"], "Unexpected OSTree content")


def asset(arch):
    return f"{APP}-{VERSION}-{arch}.flatpak"


def inspect(path, arch, pin, signed):
    blob = read(path, 8 * 1024**2)
    sha = digest(blob)
    check((sha != pin["testBundleSha256"]) == signed, "Wrong bundle stage")
    bundle = Flatpak.BundleRef.new(Gio.File.new_for_path(str(path)))
    metadata = bytes(bundle.get_metadata().get_data())
    ref = f"app/{APP}/{arch}/stable"
    check(bundle.format_ref() == ref and bundle.get_commit() == pin["commit"]
          and not bundle.get_origin() and not bundle.get_runtime_repo_url()
          and bundle.get_installed_size() == pin["installedSize"]
          and digest(metadata) == pin["metadataSha256"], "Invalid bundle identity, origin, size or metadata")
    verify_permissions(arch, metadata)
    print(arch, "verified metadata against catalog-17, sole new permission", PALETTE_NAME + "=talk", flush=True)
    return dict(asset=asset(arch), ref=ref, commit=pin["commit"], sha256=sha, size=len(blob),
                metadata=base64.b64encode(metadata).decode(), metadataSha256=digest(metadata),
                installedSize=bundle.get_installed_size(), runtime={"ref": f"runtime/org.kde.Platform/{arch}/6.11"},
                requiredExtensions=[])


def import_bundle(path, repo):
    run("ostree", f"--repo={repo}", "init", "--mode=archive-z2")
    run("flatpak", "build-import-bundle", repo, path)


def prepare(pins, full):
    WORK.mkdir(mode=0o700)
    for arch in ARCHES:
        pin = pins[arch]
        folder = WORK / arch
        folder.mkdir()
        if full:
            archive_repo(arch, pin, folder / "archive")
        inputs = zip_members(pin["flatpak"], {MANIFEST: 8192, asset(arch): 8 * 1024**2})
        check(digest(inputs[MANIFEST]) == pin["manifestSha256"], "Wrong test manifest")
        bundle = folder / asset(arch)
        bundle.write_bytes(inputs[asset(arch)])
        plan = inspect(bundle, arch, pin, False)
        check(json.loads(inputs[MANIFEST]) == dict(HEADER, bundles={arch: plan}), "Wrong test plan")
        # Reconstruct only the exact application commit in an empty repository, without Debug or archive config.
        repo = folder / "repo"
        import_bundle(bundle, repo)
        check_repo(repo, arch, pin)
        check(not Path(str(commit_file(repo, pin["commit"])) + "meta").exists(), "Unexpected input signatures")
        print(arch, "original test manifest and bundle match authorized commit and metadata", flush=True)


def publisher_signature(file):
    status = run("gpgv", "--keyring", KEY, "--status-fd=1", str(file) + ".sig", file).decode()
    good = [line.split()[-1] for line in status.splitlines() if line.startswith("[GNUPG:] VALIDSIG ")]
    check(good == [PRIMARY], "Invalid publisher signature")


def open_repo(path):
    repo = OSTree.Repo.new(Gio.File.new_for_path(str(path)))
    repo.open()
    return repo


def signed_commit(repo, commit):
    with tempfile.TemporaryDirectory(dir=TEMP) as empty:
        proof = repo.verify_commit_ext(commit, Gio.File.new_for_path(empty), Gio.File.new_for_path(str(KEY)))
        check(proof.count_all() == 1, "A single publisher signature is required")
        attrs = proof.get_all(0).unpack()
        check(attrs[:5] == (True, False, False, False, False) and attrs[12] == PRIMARY,
              "Untrusted, expired or revoked commit signature")
    print("Authenticated OSTree commit", commit, PRIMARY, flush=True)


def verify_bundle(path, arch, pin):
    plan = inspect(path, arch, pin, True)
    with tempfile.TemporaryDirectory(dir=TEMP) as tmp:
        dest = Path(tmp) / "verify"
        import_bundle(path, dest)
        check_repo(dest, arch, pin)
        signed_commit(open_repo(dest), pin["commit"])
    return plan


def signed_plan(pins):
    return dict(HEADER, bundles={a: verify_bundle(FINAL / asset(a), a, pins[a]) for a in ARCHES})


def validate(pins):
    check({f.name for f in FINAL.iterdir()} == {MANIFEST, MANIFEST + ".sig", *map(asset, ARCHES)},
          "Extra or missing release files")
    path = FINAL / MANIFEST
    content = read(path)
    read(FINAL / (MANIFEST + ".sig"), 65536)
    publisher_signature(path)
    check(content == serialize(signed_plan(pins)), "Signed manifest does not describe the exact packages")
    for f in sorted(FINAL.iterdir()):
        print(digest(read(f, 8 * 1024**2)), f.name, flush=True)


def serialize(value):
    return (json.dumps(value, indent=2) + "\n").encode()


def verify_previous():
    # Test the signature attachment path without signing: reuse ONLY v0.3.3's
    # public signature over its original immutable commit, in a temporary repo.
    original = ROOT / "releases" / f"{APP}.flatpak-release.json"
    publisher_signature(original)
    plan = json.loads(read(original))
    arch = os.uname().machine
    check(arch in ARCHES, "Unexpected test architecture")
    old = plan["bundles"][arch]
    bundle = TEMP / "old.flatpak"
    check(plan["version"] == "0.3.3" and digest(read(bundle, 8 * 1024**2)) == old["sha256"],
          "Wrong compatibility fixture")
    with tempfile.TemporaryDirectory(dir=TEMP) as tmp:
        dest = Path(tmp) / "verify"
        import_bundle(bundle, dest)
        check_repo(dest, arch, old)
        repo = open_repo(dest)
        commit = old["commit"]
        signed_commit(repo, commit)
        _, meta = repo.read_commit_detached_metadata(commit)
        sig, = meta.unpack()["ostree.gpgsigs"]
        repo.write_commit_detached_metadata(commit, None)
        repo.append_gpg_signature(commit, GLib.Bytes.new(bytes(sig)))
        signed_commit(repo, commit)
        raw = commit_file(dest, commit)
        Path(str(raw) + ".sig").write_bytes(bytes(sig))
        publisher_signature(raw)
        Path(str(raw) + ".sig").unlink()
        roundtrip = Path(tmp) / "roundtrip.flatpak"
        run("flatpak", "build-bundle", "--arch=" + arch, dest, roundtrip, APP, "stable")
        target = Path(tmp) / "roundtrip"
        import_bundle(roundtrip, target)
        check_repo(target, arch, old)
        signed_commit(open_repo(target), commit)
        print("Public 0.3.3 signature survived attachment, export and re-import", flush=True)


def offline():
    devices = {line.split(":")[0].strip() for line in Path("/proc/self/net/dev").read_text().splitlines()[2:]}
    check(os.geteuid() != 0 and devices == {"lo"}
          and not any(os.getenv(k) for k in ("GH_TOKEN", "GITHUB_TOKEN", "CATALOG_SIGNING_PRIVATE_KEY")),
          "Signing process must be unprivileged and offline")


def sign(pins):
    offline()
    FINAL.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(prefix="kmusic-key-", dir=TEMP) as home:
        gpg = ["gpg", "--no-options", "--homedir", home, "--batch", "--no-tty",
               "--no-auto-key-retrieve", "--disable-dirmngr"]
        try:
            secret, password = sys.stdin.buffer.read(128 * 1024).split(b"\0")
            check(secret.startswith(b"-----BEGIN PGP PRIVATE KEY BLOCK-----"), "Missing authorized key")
            run(*gpg, "--import", input=secret, stderr=sp.DEVNULL)
            del secret
            rows = run(*gpg, "--with-colons", "--list-secret-keys", stderr=sp.DEVNULL).decode().splitlines()
            primaries = [rows[i + 1].split(":")[9] for i, row in enumerate(rows) if row.startswith("sec:")]
            check(primaries == [PRIMARY], "Wrong or ambiguous signing identity")

            def detached(file):
                return run(*gpg, "--local-user", PRIMARY, "--digest-algo", "SHA256",
                           "--pinentry-mode", "loopback", "--passphrase-fd", "0", "--output", "-",
                           "--detach-sign", file, input=password + b"\n", stderr=sp.DEVNULL)

            for arch in ARCHES:
                pin = pins[arch]
                repo = WORK / arch / "repo"
                check_repo(repo, arch, pin)
                commit = pin["commit"]
                signed = detached(commit_file(repo, commit))
                target = open_repo(repo)
                target.append_gpg_signature(commit, GLib.Bytes.new(signed))
                signed_commit(target, commit)
                run("flatpak", "build-bundle", "--arch=" + arch, repo, FINAL / asset(arch), APP, "stable")
            # The final plan is computed from both signed exports after re-import and signature verification.
            content = serialize(signed_plan(pins))
            path = FINAL / MANIFEST
            path.write_bytes(content)
            (FINAL / (MANIFEST + ".sig")).write_bytes(detached(path))
            del password
            publisher_signature(path)
        finally:
            run("gpgconf", "--homedir", home, "--kill", "all", stderr=sp.DEVNULL)


def installed(pins, expected):
    arch = os.uname().machine
    old = {
        "x86_64": "da76f549353db1e265bec7e3cccb05dd564439d914cf6e9f1ea6095f521e8299",
        "aarch64": "9e6990ad2417e3692f29acf362dc040284ce520186d6764c6403496102fa6c0e",
    }
    check(arch in ARCHES and expected in (pins[arch]["commit"], old[arch]),
          "Unknown installation")
    user = Flatpak.Installation.new_user()
    ref = user.get_installed_ref(Flatpak.RefKind.APP, APP, arch, "stable", None)
    remote = user.get_remote_by_name(ref.get_origin(), None)
    check(ref.get_commit() == expected and remote.get_gpg_verify() and not remote.get_url(),
          "Wrong installed identity, implicit origin or missing signature enforcement")
    signed_commit(open_repo(Path(user.get_path().get_path()) / "repo"), expected)
    effective = run("/usr/bin/flatpak", "--user", "info", "--show-permissions", APP)
    verify_permissions(arch, effective, previous=expected == old[arch])
    print(arch, "verified installed --show-permissions for", expected, flush=True)


if __name__ == "__main__":
    os.umask(0o077)
    pins = policy()
    if sys.argv[1:] == ["preflight"]:
        prepare(pins, full=True)
    elif sys.argv[1:] == ["offline-test"]:
        offline()
        verify_previous()
    elif sys.argv[1:] == ["previous"]:
        verify_previous()
    elif sys.argv[1:] == ["stage"]:
        prepare(pins, full=False)
    elif sys.argv[1:] == ["sign"]:
        sign(pins)
    elif sys.argv[1:2] == ["installed"] and len(sys.argv) == 3:
        installed(pins, sys.argv[2])
    elif sys.argv[1:] == ["verify"]:
        validate(pins)
    else:
        raise SystemExit("Unknown operation")
