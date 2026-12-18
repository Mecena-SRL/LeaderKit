#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Toglie LeaderKit da questo Mac: l'effetto tra i template di Fusion (ogni versione), lo script 0.x e la
# ricevuta dell'installer. I clip gia' sulle timeline, i preset utente e le immagini di Genera restano.
#   --dry-run   elenca e non toglie nulla
# Solo per i test: LEADERKIT_ROOT, LEADERKIT_YES=1 (nessuna domanda), LEADERKIT_NO_SUDO=1.
ROOT="${LEADERKIT_ROOT:-}"
SUDO=sudo
[[ "${LEADERKIT_NO_SUDO:-0}" == 1 ]] && SUDO=
DRY=0
[[ "${1:-}" == "--dry-run" ]] && DRY=1
FUSION="Library/Application Support/Blackmagic Design/DaVinci Resolve/Fusion"
shopt -s nullglob nocaseglob
FOUND=()
for f in "$ROOT/$FUSION" "$HOME/$FUSION"; do
  for x in "$f/Templates/"LeaderKit*.drfx "$f/Templates/Edit/Generators/LeaderKit" "$f/Scripts/Utility/LeaderKit.py" \
           "$f/LeaderKit/leaderkit" "$f/LeaderKit/presets" "$f/LeaderKit/VERSION"; do
    [[ -e "$x" ]] && FOUND+=("$x")
  done
done
[[ -e "$ROOT/Library/Application Support/LeaderKit" ]] && FOUND+=("$ROOT/Library/Application Support/LeaderKit")
shopt -u nullglob nocaseglob
if [[ ${#FOUND[@]} -eq 0 ]]; then
  echo "LeaderKit non e' installato."
  exit 0
fi
echo "Da togliere:"
printf '  %s\n' "${FOUND[@]}"
[[ $DRY == 1 ]] && exit 0
if [[ "${LEADERKIT_YES:-0}" != 1 ]]; then
  read -r -p "Procedo? [s/N] " a
  [[ "$a" == [sS]* ]] || { echo "Annullato."; exit 1; }
fi
for x in "${FOUND[@]}"; do
  if [[ "$x" == "$HOME"/* ]]; then rm -rf "$x"; else $SUDO rm -rf "$x"; fi
done
[[ -z "$ROOT" ]] && $SUDO pkgutil --forget it.mecena.leaderkit.pkg >/dev/null 2>&1
echo "LeaderKit rimosso. Riavvia DaVinci Resolve."
