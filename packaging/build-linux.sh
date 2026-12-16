#!/usr/bin/env bash
set -euo pipefail
: "${VERSION:?}"
mkdir -p build/launchers dist
for entry in inphic inphic_gui; do
    launcher="build/launchers/open-${entry/_/-}"
    { echo '#!/usr/bin/python3'; cat "$entry.py"; } > "$launcher"
    chmod 755 "$launcher"
done
for format in deb rpm; do
    nfpm package --config packaging/linux.yaml --packager "$format" --target dist/
done
