#!/usr/bin/env bash
# Run only on clean native hosted runners. No signing secrets in this job.
set -euo pipefail
test "$RUNNER_ENVIRONMENT" = github-hosted
test "$(uname -m)" = "$ARCH"
ulimit -c 0
sudo apt-get -o Acquire::Retries=2 update
sudo apt-get install -y --no-install-recommends flatpak ostree gnupg python3-gi gir1.2-flatpak-1.0 \
  gir1.2-ostree-1.0 xvfb xauth xdotool dbus-x11 libgl1-mesa-dri meson ninja-build pkg-config \
  bison libcap-dev libarchive-dev libglib2.0-dev libcurl4-openssl-dev libxml2-dev libzstd-dev \
  libfuse3-dev fuse3 libxau-dev libostree-dev libjson-glib-dev libappstream-dev libgdk-pixbuf-2.0-dev \
  libseccomp-dev libgpgme-dev python3-pyparsing xdg-dbus-proxy gettext libflatpak-dev

# Old runner packages can crash releasing explicit GBytes keys. Use an upstream
# release containing flatpak/flatpak@95b70b7. Never silently omit --gpg-file.
cd "$RUNNER_TEMP"
curl -fsSL --proto '=https' --retry 2 --max-time 90 --max-filesize 1366064 \
  https://github.com/flatpak/flatpak/releases/download/1.18.6/flatpak-1.18.6.tar.xz -o source.tar.xz
echo 'a822afacfc3a36196dbf7fa567f8d366114779564146903fceef0805b5147a14  source.tar.xz' | sha256sum -c -
tar -xf source.tar.xz
cd flatpak-1.18.6
bwrap=2a76602a8c71f36c1527cf9fc3417d9149822e0c
grep -Fx "revision = $bwrap" subprojects/bubblewrap.wrap
git init -q subprojects/bubblewrap
git -C subprojects/bubblewrap fetch -q --depth=1 https://github.com/containers/bubblewrap.git "$bwrap"
git -C subprojects/bubblewrap checkout -q --detach "$bwrap"
test "$(git -C subprojects/bubblewrap rev-parse HEAD)" = "$bwrap"
prefix="$RUNNER_TEMP/fp"
meson setup out --prefix="$prefix" --libdir=lib --wrap-mode=nodownload -Dauto_features=disabled \
  -Dsystem_helper=disabled -Dsystem_dbus_proxy=/usr/bin/xdg-dbus-proxy -Dtests=false -Dlibzstd=enabled
meson compile -C out -j 3
meson install --no-rebuild -C out
export LD_LIBRARY_PATH="$prefix/lib"
test "$("$prefix/bin/flatpak" --version)" = 'Flatpak 1.18.6'
# Exercise the same explicit-key transaction cleanup as Stable Settings.
cat > "$RUNNER_TEMP/probe.c" <<'C'
#include <flatpak.h>
int main(void) {
    GFile *root = g_file_new_for_path("probe");
    FlatpakInstallation *user = flatpak_installation_new_for_path(root, TRUE, NULL, NULL);
    FlatpakTransaction *txn = user ? flatpak_transaction_new_for_installation(user, NULL, NULL) : NULL;
    GFile *file = g_file_new_for_path("not-installed.flatpak");
    GBytes *key = g_bytes_new_static("cleanup-probe", 13);
    gboolean added = txn && flatpak_transaction_add_install_bundle(txn, file, key, NULL);
    g_bytes_unref(key);
    g_clear_object(&txn);
    g_clear_object(&user);
    g_object_unref(file);
    g_object_unref(root);
    return !added;
}
C
cc "$RUNNER_TEMP/probe.c" -o "$RUNNER_TEMP/check-cleanup" -L"$prefix/lib" $(pkg-config --cflags --libs flatpak)
ldd "$RUNNER_TEMP/check-cleanup" | grep -F "libflatpak.so.0 => $prefix/lib/"
"$RUNNER_TEMP/check-cleanup"
echo "Explicit-key transaction cleanup passed on $ARCH"
