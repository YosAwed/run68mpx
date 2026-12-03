#!/bin/bash
set -euo pipefail

if [[ $# -lt 2 || $# -gt 3 ]]; then
    printf 'Usage: %s BUILD_DIR OUTPUT_ZIP [v0.10.0 distribution ZIP]\n' "$0" >&2
    exit 2
fi

source_dir=$(cd -- "$(dirname -- "$0")/.." && pwd)
build_dir=$(cd -- "$1" && pwd)
output_dir=$(cd -- "$(dirname -- "$2")" && pwd)
output_name=$(basename -- "$2")
[[ $output_name == *.zip ]] || exit 2
output="$output_dir/$output_name"
[[ ! -e $output && ! -e $output.sha256 ]] || {
    printf 'Output already exists: %s\n' "$output" >&2
    exit 1
}

work=$(mktemp -d /tmp/run68-package.XXXXXXXX)
trap 'rm -rf -- "$work"' EXIT
package="${output_name%.zip}"
bundled_zip=run68mpx-v0.10.0-macos-arm64.zip
if [[ $# == 3 ]]; then
    cp -- "$3" "$work/$bundled_zip"
else
    curl --fail --silent --show-error --location \
        "https://github.com/YosAwed/run68mpx/releases/download/v0.10.0/$bundled_zip" \
        -o "$work/$bundled_zip"
fi

# MXPLAY.X is portable 68000 code. Reuse the released build only while
# its source is identical, so source changes cannot ship a stale launcher.
(cd "$source_dir" && shasum -a 256 -c <<'CHECKSUM'
e1fdce331a093852ae2ac88b089151547dc39cbdc32e974f933762535931a4ea  guest/mxplay.s
CHECKSUM
)
(cd "$work" && shasum -a 256 -c <<'CHECKSUM'
da31363a8b09acc72b5ba4a30a4e2f87293f428b855c50d3aac766f8418b2d38  run68mpx-v0.10.0-macos-arm64.zip
CHECKSUM
)

cmake --install "$build_dir" --config Release --prefix "$work/$package"
unzip -p "$work/$bundled_zip" "run68mpx-v0.10.0-macos-arm64/MXPLAY.X" \
    > "$work/$package/bin/MXPLAY.X"
cp -- "$source_dir/README.md" "$source_dir/LICENCE" "$work/$package/"
(cd "$work" && zip -q -r "$output" "$package")
(cd "$output_dir" && shasum -a 256 "$output_name" > "$output_name.sha256")
