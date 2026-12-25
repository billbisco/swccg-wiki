#!/bin/bash
# Nightly wiki backup wrapper: /usr/local/sbin/swccg-backup-run.sh (swccg-backup.service).
# Both job clones live on the 100 GB volume and are cloned fresh (no old contents, index files
# only) before every run. A long-lived clone grew several GB a night on the root disk, and since
# work#625 a night can hold tens of thousands of versions, which must not land there either.
# The clone in /opt/swccg-ops/repos/swccg-wiki only supplies the program and the archive worker.
set -uo pipefail
V=/mnt/HC_Volume_107153504
OPS=/opt/swccg-ops/repos/swccg-wiki
KEYS=/opt/swccg-ops/keys
mountpoint -q "$V" || { echo "ERROR: $V not mounted; refusing to run (would write to root disk)"; exit 1; }
free_gb() { df --output=avail -BG "$1" | tail -1 | tr -dc 0-9; }
[ "$(free_gb "$V")" -ge 6 ] || { echo "ERROR: less than 6 GB free on $V; nothing was changed"; exit 1; }

fresh() { # repository name, deploy key, index files...
  local name="$1" key="$2" repo="$V/swccg-ops/repos/$3"; shift 3
  local new="$repo.new"
  rm -rf "$new"
  if git clone -q --depth 1 --filter=blob:none --sparse "https://github.com/billbisco/$name.git" "$new" \
     && git -C "$new" sparse-checkout set --no-cone "$@" \
     && git -C "$new" remote set-url origin "git@github.com:billbisco/$name.git" \
     && git -C "$new" config core.sshCommand "ssh -i $KEYS/$key -o IdentitiesOnly=yes -o UserKnownHostsFile=$KEYS/known_hosts -o StrictHostKeyChecking=yes" \
     && git -C "$new" config gc.auto 0 && git -C "$new" config maintenance.auto false; then
    rm -rf "$repo" && mv "$new" "$repo"
    echo "fresh $name clone: $(du -sh "$repo/.git" | cut -f1)"
  else
    rm -rf "$new"; echo "ERROR: fresh clone of $name failed"; return 1
  fi
}
fresh swccg-wiki-files swccg-wiki-files-20261210 swccg-wiki-files \
  /files/INDEX.tsv /files/USAGE.tsv /files/DUPLICATES.tsv /README.md || exit 1
fresh swccg-wiki swccg-wiki-rebuilt-20261212 swccg-wiki-backup /pages/INDEX.tsv || exit 1

/usr/bin/python3 -B "$OPS/ops/nightly_backup.py" "$V/swccg-ops/repos/swccg-wiki-backup" "$V/swccg-ops/repos/swccg-wiki-files" "$@"
rc=$?
rm -rf "$V/work/swccg-preservation-backup/readback"
echo "after the run: root free $(free_gb /) GB, volume free $(free_gb "$V") GB"
exit $rc
