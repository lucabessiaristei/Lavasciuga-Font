#!/bin/sh
# Builds the variable font, the static fonts and the webfont from the flattened source.
# Needs: pip install fontmake axisregistry brotli
set -e
cd "$(dirname "$0")/.."
SOURCE=sources/Lavasciuga-variable-flat.glyphs
FILTERS="--filter FlattenComponentsFilter --filter DecomposeTransformedComponentsFilter"
mkdir -p fonts/variable fonts/ttf fonts/webfonts

fontmake -g "$SOURCE" -o variable $FILTERS --output-path "fonts/variable/Lavasciuga[wght].ttf"
fontmake -g "$SOURCE" -i -o ttf $FILTERS --output-dir fonts/ttf
python3 scripts-lib/finish_build.py fonts/variable/*.ttf fonts/ttf/*.ttf
fonttools ttLib.woff2 compress -o "fonts/webfonts/Lavasciuga[wght].woff2" "fonts/variable/Lavasciuga[wght].ttf"
rm -rf master_ufo instance_ufo
