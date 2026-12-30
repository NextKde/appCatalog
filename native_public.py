"""Verify public native releases before signing. No secrets or asset execution."""
import base64
import hashlib
from http.client import HTTPSConnection
import json
import re
import time
from urllib.parse import urlsplit

from native_bundle import require, verify_asset


def download(url, maximum, attachment=False):
    """Allow only a fixed public URL followed by GitHub's asset CDN, without credentials."""
    deadline = time.monotonic() + 90
    for count in range(4):
        parts = urlsplit(url)
        hosts = ({"release-assets.githubusercontent.com", "objects.githubusercontent.com"}
                 if count else {"github.com" if attachment else "api.github.com"})
        require(parts.scheme == "https" and parts.netloc in hosts and not parts.fragment
                and parts.path.startswith("/") and not parts.path.startswith("//")
                and (count or not parts.query), "Unexpected origin or URL")
        conn = HTTPSConnection(parts.netloc, timeout=12)
        try:
            path = parts.path + ("?" + parts.query if parts.query else "")
            conn.request("GET", path, headers={"User-Agent": "NextKde-Release-Check", "Accept-Encoding": "identity"})
            response = conn.getresponse()
            if response.status in (301, 302, 303, 307, 308):
                require(attachment, "GitHub repository redirects are not allowed")
                url = response.getheader("Location", "")
                continue
            require(response.status == 200 and response.getheader("Content-Encoding", "identity") == "identity",
                    "Could not read a public release file")
            length = response.getheader("Content-Length")
            require(length is None or 0 < int(length) <= maximum, "Release file too large")
            data = bytearray()
            while True:
                require(time.monotonic() < deadline, "Release request timed out")
                chunk = response.read1(min(64 * 1024, maximum + 1 - len(data)))
                if not chunk:
                    break
                data.extend(chunk)
                require(len(data) <= maximum, "Release file exceeds approved length")
            require(data and (length is None or int(length) == len(data)), "Incomplete release data")
            return bytes(data)
        finally:
            conn.close()
    raise ValueError("Too many native release redirects")


def check_public(app, selection):
    """Call only after build_catalog validates the entry and signed manifest."""
    repo = app["repository"]
    require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.-]+", repo)
            and ".." not in repo and not repo.endswith("/."), "Invalid repository")
    manifest = base64.b64decode(selection["manifest"], validate=True)
    doc = json.loads(manifest)
    tag = selection["tag"]
    require(tag == "v" + doc["version"], "Release tag differs from manifest")
    api = "https://api.github.com/repos/" + repo + "/"

    def metadata(suffix):
        return json.loads(download(api + suffix, 2 * 1024 * 1024))

    release = metadata("releases/tags/" + tag)
    require(release["draft"] is False and release["prerelease"] is False and release["tag_name"] == tag,
            "Native apps require a stable public release")
    obj = metadata("git/ref/tags/" + tag)["object"]
    for _ in range(4):
        if obj["type"] != "tag":
            break
        require(re.fullmatch("[0-9a-f]{40}", obj["sha"]), "Invalid tag object")
        obj = metadata("git/tags/" + obj["sha"])["object"]
    require(obj["type"] == "commit" and obj["sha"] == doc["revision"], "Native tag points to a different revision")

    def asset(name, size):
        url = f"https://github.com/{repo}/releases/download/{tag}/{name}"
        items = [item for item in release["assets"] if item["name"] == name]
        require(len(items) == 1 and items[0]["state"] == "uploaded"
                and items[0]["browser_download_url"] == url and items[0]["size"] == size,
                "Missing or unexpected public asset")
        data = download(url, size, attachment=True)
        require(len(data) == size and items[0]["digest"] == "sha256:" + hashlib.sha256(data).hexdigest(),
                "GitHub attachment digest differs from downloaded bytes")
        return data

    require(asset("native-release.json", len(manifest)) == manifest, "Upstream manifest differs from catalog")
    if app.get("publisher"):
        sig = base64.b64decode(selection["signature"], validate=True)
        require(asset("native-release.json.sig", len(sig)) == sig, "Different upstream manifest signature")
    for arch, bundle in doc["bundles"].items():
        verify_asset(asset(bundle["asset"], bundle["size"]), arch, bundle, app.get("publisher"))
        print("Verified native release", repo, tag, doc["revision"], arch, bundle["sha256"])
