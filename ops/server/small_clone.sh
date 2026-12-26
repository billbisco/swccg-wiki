#!/bin/bash
# Replaces the full working copy of swccg-wiki on the server (13 GB on the main disk, growing with every
# backup) by a small one at the same path, about 100 MB. swccg-guild/work#625, #1855.
#
#   small_clone.sh prepare      makes the small clone beside the old one; changes nothing else
#   small_clone.sh switch       puts it in place; on any problem the old one stays or comes back
#   small_clone.sh back         puts the old clone in place again
#   small_clone.sh delete-old   deletes the old clone (then there is no "back"; "prepare" can be repeated)
#
# The small clone has the last commit only, fetches file contents when it needs them, and holds only the
# folders below. The jobs use nothing else: the backup writes pages/ and preservation/ in its own clones.
# Run a copy, not the file inside the clone that is being replaced:
#   cp /opt/swccg-ops/repos/swccg-wiki/ops/server/small_clone.sh /root/ && bash /root/small_clone.sh prepare
set -euo pipefail
FOLDERS="ops tools chrome wiki tests authoring/infobox_daily authoring/characteristics authoring/card_links authoring/capacity authoring/groups authoring/error_lists"
REPO=${SMALL_CLONE_REPO:-/opt/swccg-ops/repos/swccg-wiki}
SOURCE=${SMALL_CLONE_SOURCE:-https://github.com/billbisco/swccg-wiki.git}
NEW=$REPO.new OLD=$REPO.full
SYSTEMCTL=${SMALL_CLONE_SYSTEMCTL:-systemctl}
WAIT=${SMALL_CLONE_WAIT:-4200}      # seconds; a run of swccg-ia-backup can take 50 minutes
JOBS="swccg-wayback swccg-ia-backup swccg-backup swccg-settings-drift swccg-infobox-daily archive-droid-now archive-droid-sweep swccg-operations-collector swccg-operations-export"
stopped=""

say() { echo "$(date -u +%T) $*"; }
die() { say "STOP: $*" >&2; exit 1; }
state() { $SYSTEMCTL show -p ActiveState --value "$1"; }

start_timers() { [ -z "$stopped" ] || $SYSTEMCTL start $stopped; [ -z "$stopped" ] || say "timers run again:$stopped"; stopped=""; }

# Stops the timers, never a job: a job that is running ends by itself.
quiet() {
  case "$(state claude-625-chain)" in active|activating) die "claude-625-chain still runs; wait until the queue is empty";; esac
  [ "$(state swccg-backup)" != activating ] || die "a backup run is going; wait until it has ended"
  trap start_timers EXIT
  local job end=$((SECONDS + WAIT))
  for job in $JOBS; do
    if [ "$(state $job.timer)" = active ]; then stopped="$stopped $job.timer"; $SYSTEMCTL stop $job.timer; fi
  done
  for job in $JOBS; do
    while case "$(state $job)" in active|activating|deactivating) true;; *) false;; esac; do
      [ $SECONDS -lt $end ] || die "$job still runs"
      say "waiting for $job"; sleep 10
    done
  done
}

# Everything in the clone is on GitHub, except files Git does not know.
nothing_unsaved() {
  git -C "$1" fetch -q origin main
  [ -z "$(git -C "$1" rev-list -1 origin/main..HEAD)" ] || die "$1 has commits that are not on GitHub"
  [ -z "$(git -C "$1" status --porcelain --untracked-files=no | head -1)" ] || die "$1 has changed files; look at: git -C $1 status"
}

works() { # the clone at $REPO can do what the jobs need
  git -C "$REPO" push -q --dry-run origin HEAD:main \
    && python3 -B "$REPO/ops/wayback_worker.py" "$REPO" --health > /dev/null \
    && python3 -B "$REPO/ops/nightly_backup.py" --help > /dev/null \
    && python3 -B "$REPO/ops/ia_item_backup.py" --help > /dev/null \
    && python3 -B "$REPO/ops/wiki-config/check_drift.py" --saved > /dev/null
}

prepare() {
  [ -d "$REPO/.git" ] || die "no clone at $REPO"
  [ ! -e "$OLD" ] || die "$OLD exists: the switch was already made"
  rm -rf "$NEW"
  git clone -q --depth 1 --filter=blob:none --no-checkout --branch main "$SOURCE" "$NEW"
  git -C "$NEW" sparse-checkout set --cone --sparse-index $FOLDERS
  git -C "$NEW" checkout -q main
  # The same address and key as before.
  git -C "$NEW" remote set-url origin "$(git -C "$REPO" remote get-url origin)"
  local ssh; ssh=$(git -C "$REPO" config --get core.sshCommand || true)
  [ -z "$ssh" ] || git -C "$NEW" config core.sshCommand "$ssh"
  # done.json (14 MB) is stored again with every commit, about 2 MB; joined in a pack it takes next to nothing.
  # Measured: 0.4 GB after some 190 commits, then back to 70 MB.
  git -C "$NEW" config gc.auto 300
  git -C "$NEW" config maintenance.strategy gc
  git -C "$NEW" fetch -q origin main
  say "ready: $NEW, $(du -sh "$NEW" | cut -f1)"
}

switch() {
  [ -d "$NEW/.git" ] || die "run 'prepare' first"
  [ ! -e "$OLD" ] || die "$OLD exists: the switch was already made"
  quiet
  nothing_unsaved "$REPO"
  git -C "$NEW" fetch -q origin main
  git -C "$NEW" reset -q --hard origin/main
  exec 9>>"$REPO/.git/swccg-repository-write.lock"; flock -w 120 9 || die "somebody writes in $REPO"
  mv "$REPO" "$OLD"; mv "$NEW" "$REPO"
  exec 9>&-
  if ! works; then
    mv "$REPO" "$NEW"; mv "$OLD" "$REPO"
    die "the small clone failed a check; the old one is in place again"
  fi
  say "in place: $(du -sh "$REPO" | cut -f1). The old clone is $OLD"
}

back() {
  [ -d "$OLD/.git" ] || die "$OLD is not there"
  quiet
  nothing_unsaved "$REPO"
  rm -rf "$NEW"; mv "$REPO" "$NEW"; mv "$OLD" "$REPO"
  # Its next fetch brings what came meanwhile.
  git -C "$REPO" fetch -q origin main && git -C "$REPO" reset -q --hard origin/main
  say "the old clone is in place again; the small one is $NEW"
}

delete_old() {
  [ -d "$OLD/.git" ] || die "$OLD is not there"
  works || die "the clone in place fails a check; the old one is kept"
  if [ -n "$(git -C "$OLD" ls-files --others --exclude-standard | head -1)" ]; then
    git -C "$OLD" ls-files -z --others --exclude-standard | tar -C "$OLD" -czf "$REPO.untracked.tgz" --null -T -
    say "files Git does not know are kept in $REPO.untracked.tgz"
  fi
  nice -n 19 rm -rf "$OLD"
  say "deleted $OLD"
}

case "${1:-}" in
  prepare) prepare;; switch) switch;; back) back;; delete-old) delete_old;;
  *) sed -n 2,9p "$0"; exit 2;;
esac
