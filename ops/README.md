# ops — unattended jobs on the wiki VPS

Both run on the VPS (`gemp`) from `/opt/swccg-ops/repos/swccg-wiki/ops`, under systemd timers
(`systemctl list-timers 'swccg-*'`). They push with per-repo GitHub deploy keys in
`/opt/swccg-ops/keys/` (write access to one repo each; revoke under the repo's
Settings → Deploy keys). Logs: `journalctl -u swccg-wayback` / `journalctl -u swccg-backup`.

**Deploy key for `swccg-wiki-files` (2026-12-10):** the public files repo was deleted and re-created (Quirin Fürgut history rewrite, swccg-guild/work#1616). The old key `/opt/swccg-ops/keys/swccg-wiki-files` could not be re-added (GitHub: "key is already in use"). The nightly backup now uses the new write deploy key `/opt/swccg-ops/keys/swccg-wiki-files-20261210`, set in `/usr/local/sbin/swccg-backup-run.sh` (SSHCMD), and it is listed on GitHub as "swccg-ops VPS (2026-12-10)". The old key file is kept untouched. `ops/install-vps.sh` still points at the old key name.

| Job | Timer | What it does |
| --- | --- | --- |
| `wayback_worker.py` | systemd timer, one run at a time | Saves URLs from `wayback/queue.txt` to archive.org one at a time, confirms captures, then **verifies** each capture against its source (fetches the `id_` URL; sha256 for files, page text for HTML) and records `status: verified` + `capture` in `wayback/done.json`. Pending confirm polls at most 40 jobs whose `last` is within 2 hours (newest first) and stops that walk on connection refused / 429 so new submits still run. For verified `https://swccg.com/snapshots/…` URLs it **deletes** the staging file only when a wiki article or File page already cites a Wayback URL of that snapshot path (log: `DELETED-after-wayback.log`). Submit pace tunes itself per run (`wayback_pace.py`, #1375): +2 submits after a clean full run, halved after a refusal / 429 / Retry-After / auth stop, within `WAYBACK_PACE_MIN`..`WAYBACK_PACE_MAX` (3..40); state in the control directory's `pace-state.json` and `pace-log.jsonl`, one `PACE` journal line per run. |
| `nightly_backup.py` | 07:15 UTC daily | Backs up every page edited/created/moved and every file uploaded since the last run (anyone's edits) to `swccg-wiki` `pages/` and `swccg-wiki-files` `files/`. Never deletes old copies. |
| `backup_batch.py`, `backup_privacy.py` | part of the job above | Since 25 Dec 2026 (swccg-guild/work#625). One commit, push and readback for up to 1,000 tasks; newest files and edits first; at most 90 minutes and 1 GB of files a run. Titles and files on two root-only lists in `/etc/swccg-ops` (`ia-removal-denylist.tsv`, `backup-hold-titles.txt`) never go to the public repositories; without the lists the job stops. **When a photo or page removal starts, put its titles on the hold list; take them off when the ticket is closed.** The job ends as failed only when its summary names a `problems` entry. Wrapper: `ops/swccg-backup-run.sh`. |
| `removed_files_guard.py` | 11:40 UTC daily | Read only. Compares the newest state of both public repositories with the removal list, by content and by name, and sends an alert with counts only. See [REMOVED-FILES-GUARD.md](REMOVED-FILES-GUARD.md). |

Setup/repair: `ops/install-vps.sh` (idempotent; run as root on the VPS).

## Wayback queue: what a bot does (2026-10-20)

1. Add the live URL (or the swccg.com snapshot URL for Cloudflare hosts) to `wayback/queue.txt`, commit, push.
2. Read `wayback/done.json` on a later pull. `status: verified` means the worker fetched the capture's `id_` URL and it matched the source (`verify.method` `sha256` for files, `text` with `verify.text_match` for HTML). That counts as opened and checked: cite `capture` on the wiki article. For a `swccg.com/snapshots/` URL the worker deletes the VPS staging file only after a wiki article or File page already cites that Wayback URL.
3. `unverified` has a `verify.reason` (Cloudflare page, file differs, text differs, source could not be fetched): look at it before citing. `ok` = loaded, not verified yet (the worker verifies these each run, newest first). `pending`/`retry`/`failed` as before. Do not delete unverified or uncaptured snapshot files.

No Wayback access is needed from the bot's own machine.

## Persistent preservation owner and failures (Story #407)

All producers add approved public URLs to the existing queue. They do not run
independent Save Page Now fallbacks on their own PCs or accounts. The worker
holds an OS advisory lock for its full run and keeps its circuit, acknowledged-job
journal and health outside the Git working tree. Git resets cannot erase a pause.

The default control directory is `~/.local/state/swccg-wayback`, for the operating
system account running the existing service. `WAYBACK_CONTROL_DIR` can point to
an explicitly coordinated directory. Every instance must use the same account
and directory. A filesystem lock does **not** coordinate other hosts, users, or
programs that ignore this owner; those clients must enqueue work here.

* A rejected credential pauses authenticated submissions; the worker never
  automatically retries anonymously. Subsequent timer starts make no Archive.org
  request with the same rejected credential, except one authenticated
  user-status check at most every 6 hours (last check time persisted in the
  control file as `auth_recheck_at`; shared cooldowns and a longer
  `Retry-After` hold it back). HTTP 200 moves to half_open, so the existing
  one verified canary then returns to healthy. 401, 403 or no answer stays
  blocked. An authorized credential change also allows one recovery canary.
  Each check logs one `AUTH-RECHECK` line, never the keys (swccg-guild/work#407,
  13 Dec 2026). The opaque credential fingerprint stays only in
  the private control file, never health, Git, logs or reports.
* Provider throttling, service failures and transport errors open a persistent
  circuit. `Retry-After` is honored; otherwise the conservative starting pause is
  15 minutes, doubling on repeated failures up to 24 hours. These are local safety
  choices, not a claimed official Archive.org allowance. A later timer invocation
  exits without network work while the cooldown remains active.
* Recovery submits at most one canary, retaining its job identity across runs.
  A submission acknowledgment or HTTP200 cannot close the circuit; the existing
  strict replay/content verifier must mark that canary verified first. Source
  failures remain distinct from a provider/account failure.
  The accepted canary is reconciled once per run even after the ordinary2h
  pending-confirm window. After24h without a verified outcome, one final bounded
  reconciliation leaves it in `probe_blocked` owned repair, preserving its job
  ID/capture rather than silently stranding or replacing it. Further timer runs
  make no Archive.org requests for that unresolved probe. An independent checked
  receipt can be synced into the ledger to release the repair state; do not delete
  control files or invent a verification result. A provider/auth pause during a
  probe retains the same accepted identity for later reconciliation.
* Accepted jobs and partial ledger updates are checkpointed atomically before
  waiting. After interruption they are reconciled against the fresh Git ledger.
  A different newer receipt causes a guarded stop, never an overwrite. Unknown
  request outcomes before an acknowledgment are still subject to SPN2's existing
  `if_not_archived_within` behavior; this does not claim transactional exactly-once
  delivery across an HTTP connection failure.

`control.json` and `pending-updates.json` are private runtime state, not repository
files. `health.json` exposes the actual mode, pause reason, next eligible attempt,
ledger counts, oldest pending activity and last newly verified progress.
`repair.json` records a deduplicated open/recovered incident, owning account and
repair issue407. Service exit0 is explicitly **not** proof of a new capture.
No new notification destination, systemd unit, credential or timer is installed.
The combined worker defers its Archive.org submission, status and replay traffic
while paused, including availability lookups. Independent backups, registration,
health reading and Wiki publication are unaffected. A separately owned bounded
read-only archive-verification lane may continue; this worker does not promise
preservation progress while its authentication circuit is blocked.

Read health without contacting Git or Archive.org:

```sh
python3 ops/wayback_worker.py /path/to/job/repo --health
```

Do not delete the control directory to bypass throttling. A corrupt control or
conflicting pending-job journal fails closed and needs reconciliation. Capture
verification and the existing snapshot citation/age/delete checks are unchanged.
Content publication and independent backup may continue under the approved
publication policy while external preservation remains pending; a queue or a
healthy process is never a verified archive receipt.

Offline regressions run with fixture credentials and loopback-only sockets:

```sh
python3 ops/tests/run_offline.py --temp-root /path/to/isolated/test-temp
```

A plain `python3 -m unittest discover -s ops/tests` is equally offline: every worker test
module imports `ops/tests/offline_guard.py` first (fixture credentials, never the server keys file;
loopback-only sockets; synthetic account status). It is safe to run on the VPS: it never reaches
archive.org or reads the live control directory.

This lock protects the archive owner, not another service's Git index. The
installer historically points the nightly backup and archive jobs at the same
checkout; deployments must verify their working-copy isolation/coordination
separately. Do not infer that this change serializes unrelated backup writers.

Rollback of the verify change: `/opt/swccg-backups/wayback-worker-<date>/rollback.sh` on the VPS (pins the previous worker with a systemd drop-in and maps verified/unverified back to ok), or revert the merge commit on GitHub.

## Archive.org copies of our own files (`ia_item_backup.py`, `swccg-ia-backup`)

Since 25 Dec 2026 (swccg-guild/work#1359) every run uploads first and deletes afterwards. archive.org keeps both in one task queue, and refused deletions used to end the run before the first upload.

- **Order of uploads:** files archive.org has never had, then changed files, then earlier versions; the oldest first.
- **Deletions:** 4 minutes at the end of a run, removals first. After a refusal they wait 15 minutes to 1 hour (removals) or 30 minutes to 6 hours (files that are gone from the wiki). A removal that is not done after 24 hours sends one phone alert a day.
- **When a deletion counts:** archive.org only queues it and can hold it back for hours. `deleted_*` counts files the item no longer lists; a removed file must also no longer download. `asked_*` are requests it took, `waiting_*` everything not done yet (`deletions.json`). A deletion that is still open is asked for again.
- **Removal list:** `/etc/swccg-ops/ia-removal-denylist.tsv` is read again before every upload. Without it nothing is sent or deleted.
- **How much is only on our server:** the `IA-LEFT` line of each run, or `status-images.json` and `history.jsonl` in `/root/.local/state/swccg-ia-items`.

## Archive Droid stall guards (24 Dec 2026, swccg-guild/work#1359)

From 15 to 24 Dec one URL (`x.com/Khalman`) opened the provider-wide circuit on
almost every healthy run: ~80% of runs ended in cooldown, promotion sat at
`cap=0`, and verified captures fell to ~30 a day. The worker now guards against
each part of that:

- **Per-URL pushback.** An unknown "limit" answer to one submit while the account
  still shows free sessions and captures, or a repeat 5xx/limit from a URL that
  already met pushback in the last 7 days, holds only that URL (1, 2, 4, then 7
  days; journal `PER-URL-LIMIT`). A second unknown limit in the same run, any 429
  and account limits still open the circuit. Every refused attempt is written to
  the row (`tries`, `last`), so it is not "stale" again on the next run. This also
  covers an HTTP 5xx on the submit itself (until 24 Dec evening that opened
  the circuit before the row was written). The
  provider's short `status_ext` code is logged with the event.
- **Canaries.** Half-open probes prefer swccg.com pages and snapshots over raw
  `/wiki/images/` and raw GitHub files. A canary whose own capture comes back
  retry/unverified is inconclusive: another source is tried after 2 minutes, up
  to 3 in a row, before the 15-minute wait.
- **Priority lane.** Up to 200 approved objects that nothing has promoted yet get
  room in the owner cohort: tickets listed in
  `<control>/registry/priority-tickets.json` (`{"schema_version": 1, "tickets": [1565]}`)
  first, then approvals older than 7 days (`WAYBACK_PRIORITY_AGE_DAYS`). Up to 5
  of them per healthy run (`WAYBACK_PRIORITY_PER_RUN`) are staged and queued even
  when the queue buffer holds ordinary promotion at 0 (journal
  `promotion: ... priority=N/M staged=K`). A launch-critical object whose attempt
  failed (`needs_attention`) is tried again after 24 h, one per run. The buffer counts only URLs the walk may
  submit (not banned or held by a per-URL limit).
- **File-page item linker.** The denylist is read once per plan (re-reading it for
  each of 55,000 rows took ~107 s, more than the 90 s budget), and each run handles
  at least 3 pages while it has any budget.
- **Stall alarm.** At the end of every run `wayback_health_alert.py` sends a phone
  alert through `/usr/local/sbin/swccg-ntfy-send` (the #1264 down-alert channel)
  when fewer than 30 captures were verified in 24 h while work waits
  (`WAYBACK_ALERT_VERIFIED_MIN`), more than 60% of the last 6 h was spent in cooldown
  (`WAYBACK_ALERT_COOLDOWN_PCT`), one URL met 3+ circuit openings in 6 h, or
  priority work waited 24 h with nothing promoted. Each alert repeats at most every
  12 h and sends a "cleared" note. State: `<control>/alert-history.json`.
- **Stop one bad URL by hand:** drop a settle request in `<control>/settle-inbox/`
  (`{"schema": 1, "ticket": N, "updates": {url: {"reason": ..., "evidence": ...}}}`);
  never edit `queue.txt` or `done.json`.

## GEMP VPS: always bound `docker logs` (Approved 2026-12-08, #1495)

On 6 Dec and 8 Dec 2026 a `docker logs` client that never finished (left behind by an agent's orphaned `bash -c ... | cut` pipeline) made `dockerd` spin one CPU core at 100% for hours ([#1495](https://github.com/swccg-guild/work/issues/1495)).

- **Every `docker logs` call must be bounded:** `timeout 20 docker logs --tail N <container>`. Always give `--tail N` (or `--since`), and always wrap it in `timeout`.
- **Never** run a bare `docker logs <container>`, and never put `docker logs` in a pipeline that can be orphaned (for example `bash -c '... docker logs ... | cut ...'`). Run it in the foreground and check it returned.
- Bound `docker exec` too (`timeout 60 docker exec <container> ...`).
- **Guard already running:** `/usr/local/sbin/docker-logs-reaper` runs every 5 minutes from `docker-logs-reaper.timer` on gemp. It kills `docker logs` clients older than 10 minutes that are not following (`-f`/`--follow`), and never touches dockerd, containerd or containers. Kills are logged with pid, age and args: `journalctl -t docker-logs-reaper`. Check only: `docker-logs-reaper --dry-run`.
- Docker log rotation (json-file max-size 10m) is prepared in `/etc/docker/daemon.json.proposed-rotation-10m` for the next planned restart (`/etc/docker/README-log-rotation-proposed.md`); not applied.

## Keeping the server's main disk free (#1855)

Three pieces, none installed by a merge. All steps run as root on gemp, after `/opt/swccg-ops/repos/swccg-wiki` has the merge.

| Piece | When | What it does |
|---|---|---|
| `server/image_cleanup.py` | Sundays 10:20 UTC | Deletes Docker images that have no name and that no container uses, repeated until none is left. Never with force, never during a deploy or a build, nothing younger than two hours. It also removes containers of failed builds that never started. Limits the build cache to 3 GB once `docker-buildx` is there. Log: `/var/log/swccg-image-cleanup.log`. Named images stay the business of the monthly `swccg-docker-prune`. |
| `server/compress_rotated.py` | daily 03:30 UTC | Compresses `access.log.1` and `error.log.1` of nginx. Do **not** remove `delaycompress` instead: `flood-alert`, `swccg-flooddrop-add` and the operations export read uncompressed `.1` files after the rotation. |
| `systemd/logrotate-longban.conf` | with logrotate | Lets logrotate write in `/etc/swccg-longban`; without it `longban.log` is never rotated and `logrotate.service` fails every night. |

Image clean-up: look at the list first. **The first `--apply` deletes everything that has piled up; run it only once that is approved.** The timer deletes too.

```
cd /opt/swccg-ops/repos/swccg-wiki/ops
install -m 755 server/image_cleanup.py /usr/local/sbin/swccg-image-cleanup
swccg-image-cleanup                    # shows, deletes nothing
install -m 644 systemd/swccg-image-cleanup.{service,timer} /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now swccg-image-cleanup.timer
# undo: systemctl disable --now swccg-image-cleanup.timer
```

Log compression:

```
cd /opt/swccg-ops/repos/swccg-wiki/ops
install -m 755 server/compress_rotated.py /usr/local/sbin/swccg-compress-rotated
swccg-compress-rotated                 # shows, changes nothing
install -m 644 systemd/swccg-compress-rotated.{service,timer} /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now swccg-compress-rotated.timer
# undo: systemctl disable --now swccg-compress-rotated.timer; nothing needs unpacking, logrotate handles both forms
```

longban.log (no log moves and the longban program stays as it is):

```
install -D -m 644 /opt/swccg-ops/repos/swccg-wiki/ops/systemd/logrotate-longban.conf \
  /etc/systemd/system/logrotate.service.d/swccg-longban.conf
systemctl daemon-reload && systemctl start logrotate.service   # rotates only what is due
systemctl is-failed logrotate.service; ls -l /etc/swccg-longban/longban.log*
# undo: rm /etc/systemd/system/logrotate.service.d/swccg-longban.conf && systemctl daemon-reload
```

### The working copy the jobs run from (#625)

`/opt/swccg-ops/repos/swccg-wiki` was a full clone: 13 GB on the main disk. Every backup commit came into it too, although no job reads `pages/` or `preservation/` there. `server/small_clone.sh` puts a small clone at the same path: last commit only, file contents when they are needed, and only the folders the jobs use (`ops`, `tools`, `chrome`, `wiki`, `tests`, the files directly in `authoring/`, and five folders under it). About 100 MB to begin with; `done.json` lets it grow to about half a gigabyte before Git's own clean-up brings it back. **A new job that needs another folder: add it to `FOLDERS` in the script and run `git sparse-checkout add <folder>` in the clone.**

Run it as root when `claude-625-chain` has ended and no backup is going. It checks both, holds the timers, waits for running jobs and never stops one. At the end the timers run again, also after a failure.

```
cp /opt/swccg-ops/repos/swccg-wiki/ops/server/small_clone.sh /root/    # a copy: the clone itself is moved
systemctl is-active claude-625-chain swccg-backup                       # both must say inactive
bash /root/small_clone.sh prepare      # clones beside the old one, about 100 MB; nothing else changes
bash /root/small_clone.sh switch       # waits up to 70 minutes for the archive.org backup job

# look at it
du -sh /opt/swccg-ops/repos/*          # swccg-wiki about 100 MB, swccg-wiki.full 13 GB
systemctl list-timers 'swccg-*' 'archive-droid-*'
journalctl -u swccg-wayback -n 30      # after its next run: "pushed N updates"
systemctl start swccg-settings-drift swccg-infobox-daily && systemctl is-failed swccg-settings-drift swccg-infobox-daily

# way back, at any time before delete-old
bash /root/small_clone.sh back

# only after a Wayback run has pushed and a nightly backup has ended well (07:15 UTC): frees 13 GB
bash /root/small_clone.sh delete-old
```

`delete-old` first keeps the files that Git does not know in `/opt/swccg-ops/repos/swccg-wiki.untracked.tgz`. After it, `prepare` can still make a new small clone, for example when this one has grown. A full clone can be had from GitHub at any time.

### Memory limits for the background jobs

The server has 7.6 GB of memory, and on 26 December 2026 its 4 GB of swap were nearly always full. Install the limits **after** the switch to the small clone above: with the big one, Git alone takes more than the Wayback limit and every run would crawl.

```
cd /opt/swccg-ops/repos/swccg-wiki/ops/systemd
for u in swccg-wayback swccg-backup swccg-ia-backup; do
  install -D -m 644 $u-memory.conf /etc/systemd/system/$u.service.d/memory.conf
done
systemctl daemon-reload                # counts from the next start of each job
systemctl show swccg-wayback swccg-backup swccg-ia-backup -p Id -p MemoryHigh -p OOMScoreAdjust
# a day later: do the runs still end, and how much did they take?
journalctl -u swccg-wayback -u swccg-backup -u swccg-ia-backup --since -1d | grep "memory peak" | tail -20
# undo: rm /etc/systemd/system/swccg-{wayback,backup,ia-backup}.service.d/memory.conf && systemctl daemon-reload
```

### Staging sleeps when nobody tests

The staging wiki, its sign-in and their two databases held about 570 MB of swap on 26 December 2026. Its log, which begins on 25 December, shows nearly only our own test programs. `server/staging.sh` stops and starts all four together; data, thumbnails and settings stay. While it sleeps, `https://test.swccg.com/wiki/` answers with an error. GEMP's Test is not affected.

```
cd /opt/swccg-ops/repos/swccg-wiki/ops
install -m 755 server/staging.sh /usr/local/sbin/swccg-staging
install -m 644 systemd/swccg-staging-tidy.{service,timer} /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now swccg-staging-tidy.timer
swccg-staging sleep
swccg-staging wake        # before a test; one command, it says when the wiki answers
swccg-staging sleep       # after it
# undo: swccg-staging wake; systemctl disable --now swccg-staging-tidy.timer
```

The hourly job that blanks IP addresses older than 30 days skips databases that sleep. So `wake` starts it, and the timer wakes a sleeping staging once a week just for that.

## Where the wiki's data lives on gemp (moved 2026-12-08, #1504)

Everything the live and staging wiki keep on disk is on gemp's 200 GB Hetzner volume (`/mnt/HC_Volume_107153504`, `/dev/sdb`), bind-mounted back onto the old paths by `/etc/fstab` (`bind,nofail,x-systemd.requires-mounts-for=...`). Containers, compose files and nginx did not change; the paths are the same, only the disk under them moved ([swccg-guild/work#1504](https://github.com/swccg-guild/work/issues/1504)).

| Path the containers and scripts use | Real folder on the volume |
|---|---|
| `/var/lib/docker/volumes/swccg-wiki_wiki_db/_data` (live wiki MariaDB) | `/mnt/HC_Volume_107153504/swccg-wiki/db` |
| `/var/lib/docker/volumes/swccg-wiki_wiki_cache/_data` | `/mnt/HC_Volume_107153504/swccg-wiki/cache` |
| `/var/lib/docker/volumes/swccg-wiki_wiki_images/_data` (uploads, since Oct 2026) | `/mnt/HC_Volume_107153504/wiki_images` |
| `/opt/swccg-wiki` (LocalSettings, compose, extensions, `.env`) | `/mnt/HC_Volume_107153504/swccg-wiki/opt` |
| `/opt/swccg-wiki-staging` | `/mnt/HC_Volume_107153504/swccg-wiki-staging/opt` |
| staging DB, staging cache, staging GEMP DB (`swccg-wiki-staging_staging_{db,cache,gemp_db}`) | `/mnt/HC_Volume_107153504/swccg-wiki-staging/{db,cache,gemp_db}` |

Only the 16 MB staging thumbnail volume (`swccg-wiki-staging_staging_images`) stays on the root disk.

- **Check:** `findmnt /opt/swccg-wiki /var/lib/docker/volumes/swccg-wiki_wiki_db/_data` must show `/dev/sdb[...]`. If the volume is missing after a reboot, do not start `swccg_wiki_db`: its root-disk folder is empty (on purpose, so a stale copy can't take writes; the old root copies were deleted on 2026-12-08). Mount the volume (`mount -a`) and start the containers again.
- **Edit config as before** under `/opt/swccg-wiki`; it writes to the volume. Restart (`docker restart swccg_wiki`) after replacing a bind-mounted file.
- **Backups unchanged:** the nightly B2 job and the GitHub backup use `docker exec` and the API, so they follow the move.
- **Fallback if the volume copy is lost:** the old root-disk copies were **deleted on 2026-12-08 at about 4:43 PM UTC-4, with the OK**, so `rollback.sh` no longer works (it is kept only as a record). The only local fallback is the pre-move full dump `/mnt/HC_Volume_107153504/work/alpha2-wikimove-20261208/wiki-db-all-predump.sql.gz` (taken 2026-12-08 4:35 PM UTC-4, kept), plus the nightly encrypted B2/local database dumps (§ Backups). Restore = load the dump into a new MariaDB data folder on the volume.

## Wiki job queue runner (2026-12-08, swccg-guild/work#1576)

`$wgJobRunRate = 0`, so web requests never run jobs. Two cron runners on the VPS (root crontab, every 5 minutes) do all of it:

`flock -n /run/lock/swccg-wiki-runjobs-N.lock timeout -k 15 330 docker exec -u www-data swccg_wiki nice -n 10 php maintenance/run.php runJobs --maxtime 270`

- `flock -n` stops a slot from overlapping its own previous run. `timeout` is the failsafe for a hung `docker exec` client. `nice -n 10` keeps GEMP and the wiki's web workers ahead of the runner. A runner with no jobs exits at once, so a quiet queue costs nothing.
- Why a backlog appears: editing `Template:Card` (about 14,800 pages transclude it) queues one `refreshLinks` job per page, and each parse takes about 0.3 s. One edit is roughly 12k jobs. Several template edits in a day stack up. This is normal and drains by itself. Batch Template:Card edits when you can.
- Check the queue: `docker exec -u www-data swccg_wiki php maintenance/run.php showJobs --group`. Stuck jobs show as "abandoned".
