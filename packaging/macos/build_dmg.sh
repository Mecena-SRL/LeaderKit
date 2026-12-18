#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Costruisce dist/LeaderKit-<versione>.dmg (solo macOS: pkgbuild, productbuild, hdiutil):
#   Installa LeaderKit.pkg      copia il .drfx nei template di Fusion dell'utente e toglie le versioni vecchie
#   Disinstalla LeaderKit.command
#   Guida LeaderKit.md
#   ./packaging/macos/build_dmg.sh
set -euo pipefail
export COPYFILE_DISABLE=1   # niente file ._ nel pacchetto
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
HERE="$ROOT/packaging/macos"
VERSION="$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import leaderkit; print(leaderkit.__version__)' "$ROOT/src")"
BUILD="$ROOT/build/installer"
DIST="$ROOT/dist"
rm -rf "$BUILD" && mkdir -p "$BUILD/root/Library/Application Support/LeaderKit" "$BUILD/resources" "$BUILD/dmg" "$DIST"

echo "1/4 generatori"
python3 "$ROOT/tools/build_fx.py" >/dev/null
cp "$DIST/LeaderKit-$VERSION.drfx" "$BUILD/root/Library/Application Support/LeaderKit/LeaderKit.drfx"

echo "2/4 pacchetto"
chmod +x "$HERE/scripts/postinstall"   # senza il bit di esecuzione l'installer non lo lancia
pkgbuild --root "$BUILD/root" --install-location / --identifier it.mecena.leaderkit.pkg --version "$VERSION" \
         --scripts "$HERE/scripts" "$BUILD/LeaderKit-component.pkg" > "$BUILD/pkgbuild.log"
cp "$HERE/resources/"*.html "$BUILD/resources/"
cp "$ROOT/LICENSE" "$BUILD/resources/license.txt"
# la versione sta solo in src/leaderkit/__init__.py: la si sostituisce nelle pagine e nella distribuzione
for f in "$BUILD/resources/"*.html; do sed -i '' "s/@VERSION@/$VERSION/g" "$f"; done
sed -e "s/@VERSION@/$VERSION/g" "$HERE/distribution.xml" > "$BUILD/distribution.xml"
productbuild --distribution "$BUILD/distribution.xml" --resources "$BUILD/resources" \
             --package-path "$BUILD" "$BUILD/dmg/Installa LeaderKit.pkg" > "$BUILD/productbuild.log"

echo "3/4 disinstallatore e guida"
cp "$HERE/Disinstalla LeaderKit.command" "$BUILD/dmg/"
chmod +x "$BUILD/dmg/Disinstalla LeaderKit.command"   # il Finder lo apre solo se eseguibile
cp "$ROOT/docs/guida.md" "$BUILD/dmg/Guida LeaderKit.md"
xattr -c "$BUILD/dmg/"* 2>/dev/null || true

echo "4/4 disco"
DMG="$DIST/LeaderKit-$VERSION.dmg"
rm -f "$DMG"
hdiutil create -quiet -volname "LeaderKit $VERSION" -srcfolder "$BUILD/dmg" -fs HFS+ -format UDZO "$DMG"
hdiutil verify -quiet "$DMG"
echo "Creato: $DMG"
