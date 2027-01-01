#!/usr/bin/env bash
set -euo pipefail
# This script consumes the key and passphrase on stdin only in the protected job.
# Enter a networkless namespace and drop privilege BEFORE importing the key.
test "$RUNNER_ENVIRONMENT" = github-hosted
test "$GITHUB_REPOSITORY" = NextKde/appCatalog
case "$1" in
  sign)
    test "$GITHUB_EVENT_NAME" = workflow_dispatch
    test "$GITHUB_REF" = refs/heads/main
    test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
    test -z "$(git status --porcelain)"
    ;;
  offline-test) ;;
  *) exit 2 ;;
esac
umask 077
ulimit -c 0
sudo -n unshare --net -- setpriv --reuid="$(id -u)" --regid="$(id -g)" --clear-groups --no-new-privs \
  env -i "RUNNER_TEMP=$RUNNER_TEMP" "HOME=$RUNNER_TEMP" PATH=/usr/bin:/bin LANG=C.UTF-8 \
  /usr/bin/python3 -I tools/kmusic033/release.py "$1"
