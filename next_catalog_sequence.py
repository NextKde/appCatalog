"""Select the next shared catalog sequence for an approved main-branch run."""
import json
import os
import re
import subprocess


def next_sequence(repository, revision):
    def api(path, *flags):
        return json.loads(subprocess.check_output([
            "gh", "api", f"repos/{repository}/{path}", *flags,
        ]))

    # A draft may have no tag yet. A tag can also outlive a failed release.
    highest = 0
    for endpoint, field in (("releases", "tag_name"), ("tags", "name")):
        pages = api(f"{endpoint}?per_page=100", "--paginate", "--slurp")
        for page in pages:
            for item in page:
                match = re.fullmatch(r"catalog-([0-9]+)", item[field])
                if match:
                    highest = max(highest, int(match[1]))

    if api("git/ref/heads/main")["object"]["sha"] != revision:
        raise SystemExit("main changed. Approve the newest run or dispatch it again on main.")
    return highest + 1


if __name__ == "__main__":
    print(next_sequence(os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_SHA"]))
