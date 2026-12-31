#!/usr/bin/env bash
# Only on an isolated native hosted VM. Use the same four files that would be published.
set -euo pipefail
test "$RUNNER_ENVIRONMENT" = github-hosted
test "$ARCH" = "$(uname -m)"
app=org.nextkde.KMusic
key="$PWD/catalog-public.gpg"
dir="$RUNNER_TEMP/kmusic-032-signed"
bundle="$dir/$app-0.3.2-$ARCH.flatpak"
fp() { LD_LIBRARY_PATH="$RUNNER_TEMP/fp/lib" "$RUNNER_TEMP/fp/bin/flatpak" --user "$@"; }
test "$("$RUNNER_TEMP/fp/bin/flatpak" --default-arch)" = "$ARCH"
test ! -e "$HOME/.var/app/$app"
installed_apps="$(fp list --app --columns=application)"
if grep -Fxq "$app" <<< "$installed_apps"; then exit 1; fi
fp remote-add --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
fp install --noninteractive --assumeyes flathub org.kde.Platform//6.11
marker="$HOME/.var/app/$app/data/reinstall-test"
deploy() {
    local path="$1" plan="$2"
    local digest commit
    digest=$(jq -er --arg a "$ARCH" '.bundles[$a].sha256' "$plan")
    commit=$(jq -er --arg a "$ARCH" '.bundles[$a].commit' "$plan")
    test "$(sha256sum "$path" | cut -d' ' -f1)" = "$digest"
    fp install --noninteractive --assumeyes --no-deps --bundle --gpg-file="$key" "$path"
    test "$(fp info --show-commit "$app")" = "$commit"
    test "$(fp info --show-ref "$app")" = "app/$app/$ARCH/stable"
    /usr/bin/python3 -I tools/kmusic032/release.py installed "$commit"
    echo "Installed and verified $ARCH $commit from SHA-256 $digest"
}
if [[ "$ARCH" = x86_64 ]]; then
    # 0.3.0 has only x86_64. Exercise a real signed update without removing the old app first.
    /usr/bin/python3 -I tools/kmusic032/release.py previous
    deploy "$RUNNER_TEMP/old.flatpak" "releases/$app.flatpak-release.json"
    if [[ "${1:-}" = baseline ]]; then
        fp uninstall --assumeyes --noninteractive "$app"
        echo "Verified the previously published signed 0.3.0 with the exact public key"
        exit 0
    fi
fi
test "$#" = 0
mkdir -p "$(dirname "$marker")"
printf 'disposable-fixture\n' > "$marker"
deploy "$bundle" "$dir/flatpak-release.json"
grep -Fx disposable-fixture "$marker"
files="$(fp info --show-location "$app")/files"
test -s "$files/share/applications/$app.desktop"
python3 -I - "$files/bin/kmusic" "$ARCH" <<'PY'
import struct, sys
with open(sys.argv[1], 'rb') as stream:
    header = stream.read(20)
if header[:6] != b'\x7fELF\x02\x01' or struct.unpack_from('<H', header, 18)[0] != {'x86_64': 62, 'aarch64': 183}[sys.argv[2]]:
    raise SystemExit("ELF architecture mismatch")
PY
fp run --unshare=network --nofilesystem=xdg-music --env=QT_QPA_PLATFORM=xcb \
    --env=QT_QUICK_BACKEND=software "$app" &
pid=$!
trap '"$RUNNER_TEMP/fp/bin/flatpak" kill "$app" || true; wait "$pid" || true' EXIT
timeout 60 xdotool search --sync --onlyvisible --name '^KMusic$'
sleep 3
kill -0 "$pid"
xdotool search --onlyvisible --name '^KMusic$'
"$RUNNER_TEMP/fp/bin/flatpak" kill "$app"
wait "$pid" || true
trap - EXIT
fp uninstall --assumeyes --noninteractive "$app"
grep -Fx disposable-fixture "$marker"
deploy "$bundle" "$dir/flatpak-release.json"
fp uninstall --assumeyes --noninteractive "$app"
grep -Fx disposable-fixture "$marker"
fp info org.kde.Platform//6.11 >/dev/null
echo "Native $ARCH desktop entry, offline Qt window, reinstall and retained data passed."
