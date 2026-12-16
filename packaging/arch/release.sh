#!/usr/bin/env bash
# Run as an unprivileged Arch user in an empty output directory.
set -euo pipefail
: "${VERSION:?}"
here=$(dirname "$(realpath "$0")")
cp "$here"/{PKGBUILD,open-inphic.desktop} .
archive="open-inphic-driver-v$VERSION.tar.gz"
url="https://github.com/BruceZhang1993/open-inphic-driver/archive/refs/tags/v$VERSION.tar.gz"
curl -fLsS --retry 3 "$url" -o "$archive"
sed -i -e "s/^pkgver=.*/pkgver=$VERSION/" -e 's/^pkgrel=.*/pkgrel=1/' \
    -e '/^_commit=/d' -e 's/\$_commit/\$pkgver/g' \
    -e "s|^source=.*|source=(\"$archive::$url\"|" \
    -e '/^sha256sums=/,/^.*)$/d' PKGBUILD
makepkg -g >> PKGBUILD
export PYTHONNOUSERSITE=1
makepkg --printsrcinfo > .SRCINFO
makepkg --clean
tar czf "open-inphic-driver-$VERSION-aur.tar.gz" PKGBUILD .SRCINFO open-inphic.desktop
