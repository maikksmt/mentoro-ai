#!/bin/bash
# Builds the small Latin files of JetBrains Mono from the complete ones next to them.
#
# Never add Lexend or Source Sans 3 here: their licences reserve the font name, so a
# version changed by us could not keep it (static/fonts/README.md).
#
#   pip install fonttools==4.69.1 brotli==1.2.1
#   scripts/subset_fonts.sh           write static/fonts/*/*-latin.woff2
#   scripts/subset_fonts.sh --check   only compare; fails if a file differs
#
# With these versions the result is the same byte for byte. Neither package is
# needed to run the site. The characters are those of the first unicode-range
# in assets/css/base.css: change both together.
set -euo pipefail
cd "$(dirname "$0")/../static/fonts"

CHARACTERS="U+0000-017F,U+02C6,U+02DA,U+02DC,U+2000-206F,U+2074,U+20AC,U+2122,U+2190-2193,U+2212,U+2215,U+2713,U+FEFF,U+FFFD"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

subset() { # <complete file without ending> <OpenType features to keep>
    pyftsubset "$1.woff2" --unicodes="$CHARACTERS" --layout-features="$2" --no-hinting \
        --no-recalc-timestamp --name-IDs='*' --flavor=woff2 --output-file="$work/font.woff2"
    if [ "$check" = --check ]; then
        cmp "$work/font.woff2" "$1-latin.woff2"
    else
        cp "$work/font.woff2" "$1-latin.woff2"
    fi
}

check="${1:-}"
# No ligatures: code has to look the way it is typed.
for weight in Regular SemiBold; do
    subset "jetbrains/JetBrainsMono-$weight" ccmp,locl
done
echo "Latin subsets: done"
