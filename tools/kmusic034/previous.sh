#!/usr/bin/env bash
set -euo pipefail
arch=$(uname -m)
case "$arch" in
  x86_64)
    size=2290688
    sha=59e824212a95ff06f70e5fd0670d351205a456dfa7aa6a6ce1dddd1cb9e87174
    ;;
  aarch64)
    size=2174656
    sha=cb6bd0f8bea69dd65f61acdd23c3e5077d990df9f68f4c316ed43c274f89745d
    ;;
  *) exit 2 ;;
esac
curl -fsSL --proto '=https' --proto-redir '=https' --retry 3 --max-time 90 --max-filesize "$size" \
  "https://github.com/NextKde/NkMusic/releases/download/v0.3.3/org.nextkde.KMusic-0.3.3-$arch.flatpak" \
  -o "$RUNNER_TEMP/old.flatpak"
echo "$sha  $RUNNER_TEMP/old.flatpak" | sha256sum -c -
