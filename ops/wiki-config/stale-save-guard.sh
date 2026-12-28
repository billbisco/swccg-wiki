#!/bin/bash
# install.sh install | mode log|true|false | rollback | status    stale-save guard of the live wiki. No restart; PHP reads a change within 60 s.
# Keep it next to guard.php, the block it installs (the same block as in authoring/extra-settings.php).
# install puts guard.php in, or replaces an older block. mode: saves without a base are noted, refused or allowed.
set -euo pipefail
D=$(cd "$(dirname "$0")" && pwd); F=${F:-/opt/swccg-wiki/extra-settings.php}; C=${C:-swccg_wiki}; M=swccg-stale-save-guard
N=$(mktemp); trap 'rm -f "$N"' EXIT; strip() { sed "/^# >>> $M/,/^# <<< $M/d" "$F"; }
put() {                                             # checked first; then written into the same file (the container mounts it by inode)
  docker exec -i "$C" php -l < "$N"; B="$F.bak-staleguard-$(date -u +%Y%m%d%H%M%S)"; cp -p "$F" "$B"; cat "$N" > "$F"; echo "done; backup $B"; }
case "${1:-status}" in
install)  { strip | sed -e :a -e '/^\n*$/{$d;N;ba' -e '}'; cat "$D/guard.php"; } > "$N"; put ;;
rollback) strip > "$N"; put ;;
mode) case "${2:-}" in log) v="'log'" ;; true|false) v=$2 ;; *) echo "mode log|true|false"; exit 2 ;; esac
  [ "$(grep -c '^$wgSwccgRequireEditBase = ' "$F")" = 1 ] || { echo "guard not installed"; exit 1; }
  sed "s/^\$wgSwccgRequireEditBase = .*/\$wgSwccgRequireEditBase = $v;/" "$F" > "$N"; put ;;
status) grep -E "^# [><]{3} $M|^\\\$wgSwccgRequireEditBase = " "$F" || echo "not installed" ;;
esac
