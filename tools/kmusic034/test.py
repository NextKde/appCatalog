"""Negative fixtures only. No secret, network or application launch needed."""
import configparser
import copy
from pathlib import Path
import runpy
import tarfile
import unittest

HERE = Path(__file__).resolve().parent
verify = runpy.run_path(str(HERE / "release.py"))
fetch = runpy.run_path(str(HERE / "fetch.py"))


class Guards(unittest.TestCase):
    def test_effective_grants(self):
        compare = verify["verify_permissions"]
        for arch in verify["ARCHES"]:
            old = verify["previous_metadata"](arch)
            reference = compare(arch, old, previous=True)
            after = old.replace(b"[Session Bus Policy]\n",
                                b"[Session Bus Policy]\norg.nextkde.WallpaperPalette1=talk\n")
            after = after.replace(b"shared=network;ipc;", b"shared=ipc;network;")
            new = compare(arch, after)
            new["Session Bus Policy"].pop("org.nextkde.WallpaperPalette1")
            self.assertEqual(new, reference)
            for n, raw in enumerate((
                old,
                after + b"\n[System Bus Policy]\norg.kde.KWin=talk\n",
                after.replace(b"=dri;", b"=all;"),
                after.replace(b"=xdg-music:ro;", b"=host;"),
                after.replace(b"=x11;", b"=x11;system-bus;"),
                after.replace(b"=x11;", b"="),
                after.replace(b"1=talk", b"1=own"),
                after.replace(b"1=talk", b"1=talk\norg.kde.KWin=talk"),
                after.replace(b"=ipc;network", b"=ipc;network;foo"),
                after + b"\n[Extra Data]\nuri=forbidden",
                after.replace(b"QT_QPA_PLATFORMTHEME=", b"LD_PRELOAD="),
                after + b"\n[Environment]\nLD_PRELOAD=dummy\n",
                after + b"\0",
                after.replace(b"org.nextkde.WallpaperPalette1=", b"org.nextkde.*="),
            )):
                with self.subTest(arch=arch, case=n), self.assertRaises((ValueError, configparser.Error)):
                    compare(arch, raw)

    def test_tars(self):
        accept = verify["safe_member"]
        good = tarfile.TarInfo("kmusic-repo/objects/aa/candidate")
        accept(good, set())
        for name in ("/tmp/data", "../tmp", "kmusic-repo/../x", "kmusic-repo//bad", "kmusic-repo/./obj",
                     "kmusic-repo/x\\y", "other-root/x"):
            with self.assertRaises(ValueError):
                accept(tarfile.TarInfo(name), set())
        with self.assertRaises(ValueError):
            accept(good, {Path(good.name)})
        for kind in (tarfile.LNKTYPE, tarfile.SYMTYPE, tarfile.CHRTYPE, tarfile.FIFOTYPE):
            bad = copy.copy(good)
            bad.type = kind
            with self.assertRaises(ValueError):
                accept(bad, set())
        for field, value in (("mode", 0o4755), ("size", 2**30)):
            bad = copy.copy(good)
            setattr(bad, field, value)
            with self.assertRaises(ValueError):
                accept(bad, set())

    def test_original_main_run(self):
        repo = {"id": fetch["REPO"], "full_name": "NextKde/NkMusic"}
        data = dict(id=fetch["RUN"], workflow_id=435441323, head_sha=fetch["REVISION"],
                    head_branch="main", path=".github/workflows/flatpak.yml", event="push",
                    status="completed", conclusion="success", run_attempt=1,
                    repository=repo, head_repository=repo)
        check = fetch["check_run"]
        check(data)
        for key, bad in (("id", 52742102598), ("head_sha", "0" * 40), ("head_branch", "other"),
                         ("event", "pull_request"), ("run_attempt", 2), ("conclusion", "cancelled"),
                         ("workflow_id", 1), ("path", ".github/workflows/other.yml")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                check({**data, key: bad})
        for key in ("repository", "head_repository"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                check({**data, key: {**repo, "id": 1}})

    def test_identity(self):
        pin = verify["policy"]()["x86_64"]["ostree"]
        run = dict(id=fetch["RUN"], head_sha=fetch["REVISION"], head_branch="main",
                   repository_id=fetch["REPO"], head_repository_id=fetch["REPO"])
        data = dict(id=pin["id"], name=pin["name"], size_in_bytes=pin["size"],
                    digest="sha256:" + pin["sha256"], expired=False, workflow_run=run)
        fetch["check_artifact"](data, pin)
        for field in run:
            with self.assertRaises(ValueError):
                fetch["check_artifact"](dict(data, workflow_run={**run, field: "unexpected"}), pin)
        for field in ("id", "name", "digest", "expired", "size_in_bytes"):
            with self.assertRaises(ValueError):
                fetch["check_artifact"]({**data, field: "unexpected"}, pin)

    def test_unsigned_not_publishable(self):
        pin = verify["policy"]()["x86_64"]
        with self.assertRaises(ValueError):
            verify["zip_members"](dict(pin["flatpak"], sha256="0" * 64), {})
        with self.assertRaises(ValueError):
            verify["zip_members"](pin["flatpak"], {"unexpected": 1024})


if __name__ == "__main__":
    unittest.main()
