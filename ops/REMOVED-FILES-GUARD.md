# Daily check: is a removed file still public?

`removed_files_guard.py`, started by `swccg-removed-files-guard.timer` at 11:40 UTC, after the nightly backup.

**Why:** the nightly backup never publishes a file that is on the removal list, but it never deletes either. A copy made *before* the
file was listed stayed public until somebody looked. This check compares everything that is public now with the whole list, every
day, so a new entry also finds old copies.

## What it does

1. **Learns the wiki's files.** It reads each file in the wiki's folder of images once and keeps three numbers: the SHA-1 (as in
   the removal list), the number of the same content in Git, and the number that Git has when the file is stored with LFS. Git's number is not
   the SHA-1 of the content. A row stays when the file is gone from the wiki, so the numbers of a removed file are known afterwards.
2. **Lists what is public.** A fresh clone of the newest `main` of both repositories, without file contents, in a temporary folder. The small
   clone in `/opt/swccg-ops/repos/swccg-wiki` is not used: most folders are missing there.
3. **Compares**, by content (whatever the copy is called), by name, by the backup's record of a title (`preservation/projections/`, named after the title's
   SHA-256) and in the backup's lists of names (`INDEX.tsv`, `USAGE.tsv`, `DUPLICATES.tsv`).

It changes nothing in the repositories, on the wiki or in the list.

## What it says

- **Phone alert**, two counts, copies of removed files and places that only name one. No name, title or checksum. It comes each day while there is a copy, and
  for mere names when there are more than the day before.
- **Journal** (`journalctl -u swccg-removed-files-guard`): the same counts.
- **Details:** `/var/lib/swccg-ops/removed-files-guard/found.tsv`, for root only: repository, path, why (`content`, `name`, `record`, `row`), SHA-1.
- **"NOT CHECKED"** and an alert when the check could not be made: the list is missing, empty or far shorter than before, a repository cannot be fetched, or there
  are far fewer files than the last time. Too few files never counts as clean. After an intended big removal delete `counts.json` in the same folder.

## What to do with a finding

Keep a private copy first (removal rules, ai-team-skills `shared/swccg-wiki/removal-requests.md`), then take the paths off `main`. Never copy a line of `found.tsv` into a public
place or a ticket. Old commits need the history rewrite; this check looks at the newest state of `main` only, not at old commits, other branches or tags.

## Files removed before this check began

Their contents are not on the wiki any more, so only their names are compared, unless they are learned once from a private copy:

    python3 ops/removed_files_guard.py --learn <folder, or Git repository with the contents>

The journal says how many removed files are known by name only. A file that was uploaded and removed between two runs is one of these too.

## Install

    cp ops/systemd/swccg-removed-files-guard.* /etc/systemd/system/ && systemctl daemon-reload
    systemctl enable --now swccg-removed-files-guard.timer

Tests with made-up files: `python3 -m unittest ops/tests/test_removed_files_guard.py`.
