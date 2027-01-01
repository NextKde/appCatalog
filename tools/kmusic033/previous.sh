#!/usr/bin/env bash
set -euo pipefail
arch=$(uname -m)
case "$arch" in
  x86_64)
    size=2285592
    sha=7ab0f350245c0a4d41b78c466e1d102771882e059564178959803abacbca9bb0
    ;;
  aarch64)
    size=2168632
    sha=8749c33004f373abfe28a497fb04461e8cf81a5c41e27026d0468cfcfbac3277
    ;;
  *) exit 2 ;;
esac
curl -fsSL --proto '=https' --proto-redir '=https' --retry 3 --max-time 90 --max-filesize "$size" \
  "https://github.com/NextKde/NkMusic/releases/download/v0.3.2/org.nextkde.KMusic-0.3.2-$arch.flatpak" \
  -o "$RUNNER_TEMP/old.flatpak"
echo "$sha  $RUNNER_TEMP/old.flatpak" | sha256sum -c -
