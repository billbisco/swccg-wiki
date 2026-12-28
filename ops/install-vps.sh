#!/bin/bash
# Install / repair the swccg-ops jobs on the wiki VPS. Idempotent. Run as root.
# Needs: deploy keys in /opt/swccg-ops/keys/{swccg-wiki,swccg-wiki-files} added (write access)
# to the matching GitHub repos, and keys/known_hosts with github.com's ED25519 key.
set -euo pipefail
OPS=/opt/swccg-ops
K=$OPS/keys
R=$OPS/repos
mkdir -p "$R" /var/lib/swccg-ops

ssh_for() { echo "ssh -i $K/$1 -o IdentitiesOnly=yes -o UserKnownHostsFile=$K/known_hosts -o StrictHostKeyChecking=yes"; }

# swccg-wiki: a small clone (~100 MB); a full one takes 13 GB. The folders are those of server/small_clone.sh.
if [ ! -d "$R/swccg-wiki/.git" ]; then
  git clone -q --depth 1 --filter=blob:none --no-checkout --branch main https://github.com/billbisco/swccg-wiki.git "$R/swccg-wiki"
  git -C "$R/swccg-wiki" sparse-checkout set --cone --sparse-index \
    $(sed -n 's/^FOLDERS="\(.*\)"$/\1/p' "$(dirname "$0")/server/small_clone.sh")
  git -C "$R/swccg-wiki" checkout -q main
  git -C "$R/swccg-wiki" config gc.auto 300
  git -C "$R/swccg-wiki" config maintenance.strategy gc
fi
git -C "$R/swccg-wiki" remote set-url origin git@github.com:billbisco/swccg-wiki.git
git -C "$R/swccg-wiki" config core.sshCommand "$(ssh_for swccg-wiki)"

# swccg-wiki-files: ~4 GB on GitHub, so a blobless sparse clone holding only the index files;
# new files are added with `git add --sparse`.
if [ ! -d "$R/swccg-wiki-files/.git" ]; then
  git clone -q --filter=blob:none --sparse https://github.com/billbisco/swccg-wiki-files.git "$R/swccg-wiki-files"
  git -C "$R/swccg-wiki-files" sparse-checkout set --no-cone /files/INDEX.tsv /files/USAGE.tsv /files/DUPLICATES.tsv /README.md
fi
git -C "$R/swccg-wiki-files" remote set-url origin git@github.com:billbisco/swccg-wiki-files.git
git -C "$R/swccg-wiki-files" config core.sshCommand "$(ssh_for swccg-wiki-files)"

cat > /etc/systemd/system/swccg-wayback.service <<EOF
[Unit]
Description=swccg Wayback Machine save queue (ops/wayback_worker.py)
After=network-online.target
[Service]
Type=oneshot
Nice=10
IOSchedulingClass=idle
TimeoutStartSec=15min
ExecStart=/usr/bin/python3 $R/swccg-wiki/ops/wayback_worker.py $R/swccg-wiki --minutes 10
EOF
cat > /etc/systemd/system/swccg-wayback.timer <<EOF
[Unit]
Description=Run the swccg Wayback queue every 15 minutes
[Timer]
OnBootSec=5min
OnUnitInactiveSec=15min
[Install]
WantedBy=timers.target
EOF
cat > /etc/systemd/system/swccg-backup.service <<EOF
[Unit]
Description=swccg nightly wiki backup to GitHub (ops/nightly_backup.py)
After=network-online.target
[Service]
Type=oneshot
Nice=10
IOSchedulingClass=idle
TimeoutStartSec=3h
ExecStart=/usr/bin/python3 $R/swccg-wiki/ops/nightly_backup.py $R/swccg-wiki $R/swccg-wiki-files
EOF
cat > /etc/systemd/system/swccg-backup.timer <<EOF
[Unit]
Description=swccg nightly wiki backup (07:15 UTC = 03:15 Caracas)
[Timer]
OnCalendar=*-*-* 07:15:00 UTC
Persistent=true
[Install]
WantedBy=timers.target
EOF
systemctl daemon-reload
systemctl enable --now swccg-wayback.timer swccg-backup.timer
systemctl list-timers --no-pager 'swccg-*'
