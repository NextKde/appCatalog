"""Fetch only the pinned public KMusic run. No signing credentials or release writes."""
import hashlib
import http.client
import json
import os
from pathlib import Path
import sys
from urllib.parse import urlsplit

LOCK = json.loads(Path(__file__).with_name("lock.json").read_bytes())
API = "https://api.github.com/repos/NextKde/NkMusic/actions/"
RUN = 53143715433
REVISION = "35f9f7f94ecc527bed03910489f00fd91d1bba0d"
REPO = 1427086772


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_run(data):
    expected = dict(id=RUN, workflow_id=435441323, event="push", head_branch="main",
                    path=".github/workflows/flatpak.yml", head_sha=REVISION, run_attempt=1,
                    status="completed", conclusion="success")
    require(all(data[key] == value for key, value in expected.items()), "Unexpected workflow run")
    for key in ("repository", "head_repository"):
        require(data[key]["id"] == REPO and data[key]["full_name"] == "NextKde/NkMusic",
                "Unexpected source repository")


def check_artifact(data, pin):
    run = data["workflow_run"]
    require(run["id"] == RUN and run["head_sha"] == REVISION and run["head_branch"] == "main"
            and run["repository_id"] == run["head_repository_id"] == REPO, "Wrong run or fork")
    require(data["id"] == pin["id"] and data["name"] == pin["name"] and data["expired"] is False
            and data["size_in_bytes"] == pin["size"] and data["digest"] == "sha256:" + pin["sha256"],
            "Unapproved artifact metadata")


def fetch(path, token, limit, archive=False):
    # Only the first request to the hardcoded API gets the repository token.
    # Never include signed URLs, response bodies or exception messages in logs.
    url = API + path
    for hop in range(4):
        target = urlsplit(url)
        host = target.hostname or ""
        if not hop:
            require(host == "api.github.com", "Invalid API host")
        else:
            require(archive and host.endswith((".blob.core.windows.net", ".actions.githubusercontent.com",
                                              ".githubusercontent.com")), "Invalid artifact redirect")
        require(target.scheme == "https" and target.port in (None, 443) and target.username is None
                and target.password is None and not target.fragment, "Unsafe redirect")
        headers = {"User-Agent": "NextKde-KMusic-provenance", "Accept": "application/vnd.github+json"}
        if not hop:
            headers["Authorization"] = "Bearer " + token
        conn = http.client.HTTPSConnection(host, timeout=90)
        try:
            conn.request("GET", target.path + ("?" + target.query if target.query else ""), headers=headers)
            response = conn.getresponse()
            if response.status in (301, 302, 303, 307, 308):
                url = response.getheader("Location", "")
                continue
            if response.status != 200:
                raise ValueError(f"{path}: HTTP {response.status} at {'asset' if hop else 'API'}")
            data = response.read(limit + 1)
            require(0 < len(data) <= limit, "Invalid response length")
            return data
        finally:
            conn.close()
    raise ValueError("Too many redirects")


def main():
    require(sys.argv[1:] in ([], ["bundles"]), "Unexpected mode")
    token = os.environ.pop("GH_TOKEN")
    root = Path(os.environ["RUNNER_TEMP"]) / "kmusic-033-input"
    root.mkdir(mode=0o700)
    check_run(json.loads(fetch(f"runs/{RUN}", token, 1024 * 1024)))
    print(f"Verified NextKde/NkMusic push on main, {REVISION}, run {RUN} attempt 1", flush=True)
    artifacts = json.loads(fetch(f"runs/{RUN}/artifacts", token, 1024 * 1024))["artifacts"]
    pins = [LOCK["architectures"][arch][kind] for kind in ("ostree", "flatpak")
            for arch in ("x86_64", "aarch64")]
    require(len(artifacts) == len(pins) == 4, "Wrong artifact count")
    for pin in pins:
        record, = [a for a in artifacts if a["id"] == pin["id"]]
        check_artifact(record, pin)
    print("All four artifact identities, origins, sizes and digests match", flush=True)
    for pin in pins:
        if sys.argv[1:] and pin["name"].startswith("kmusic-ostree-"):
            continue
        ident = pin["id"]
        data = fetch(f"artifacts/{ident}/zip", token, pin["size"], archive=True)
        require(len(data) == pin["size"] and hashlib.sha256(data).hexdigest() == pin["sha256"],
                "Unexpected archive bytes")
        with (root / f"{ident}.zip").open("xb") as out:
            out.write(data)
        print(f"Verified archive {ident} SHA-256 {pin['sha256']}", flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        # Only locally generated diagnostics can reach the Actions log.
        message = str(error) if type(error) is ValueError and str(error).startswith(("artifacts/", "runs/")) else type(error).__name__
        sys.exit("Artifact verification failed: " + message)
