#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# LeaderKit @VERSION@ per DaVinci Resolve su Linux: installer per l'utente corrente, senza sudo.
#   sh LeaderKit-@VERSION@-linux.run               installa e toglie le versioni vecchie
#   sh LeaderKit-@VERSION@-linux.run --uninstall   toglie LeaderKit
# Timeline, preset utente e immagini create da Genera (~/.leaderkit) restano.
set -eu
FUSION="${XDG_DATA_HOME:-$HOME/.local/share}/DaVinciResolve/Fusion"

clean() {
  rm -f "$FUSION/Templates/"[Ll]eader[Kk]it*.drfx "$FUSION/Scripts/Utility/LeaderKit.py" "$FUSION/LeaderKit/VERSION"
  rm -rf "$FUSION/Templates/Edit/Generators/LeaderKit" "$FUSION/LeaderKit/leaderkit" "$FUSION/LeaderKit/presets"
}

case "${1:-}" in
  "") ;;
  --uninstall) clean; echo "LeaderKit rimosso. Riavvia DaVinci Resolve."; exit 0 ;;
  *) echo "Opzione sconosciuta: $1" >&2; exit 2 ;;
esac

mkdir -p "$FUSION/Templates"
# prima si estrae e si controlla, poi si tolgono le versioni vecchie: un file rovinato non lascia senza LeaderKit
TMP="$(mktemp "$FUSION/Templates/.lk.XXXXXX")"
trap 'rm -f "$TMP"' EXIT
sed '1,/^__LEADERKIT_DRFX__$/d' "$0" | base64 -d > "$TMP"
echo "@SHA256@  $TMP" | sha256sum -c - >/dev/null 2>&1 || { echo "File rovinato: scaricalo di nuovo." >&2; exit 1; }
chmod 644 "$TMP"
clean
mv "$TMP" "$FUSION/Templates/LeaderKit.drfx"
echo "LeaderKit @VERSION@ installato. Riavvia DaVinci Resolve: Effetti > Generators > LeaderKit."
exit 0
__LEADERKIT_DRFX__
