# SWCCG Wiki

Preservation copy of [wiki.swccg.com](https://wiki.swccg.com).

The live wiki is the encyclopedia people read. This repository is a public backup of its wikitext so the site can be rebuilt if the server or domain goes away, and so history is not trapped on one VPS.

## License

Fan encyclopedia. Respective rights belong to their owners.

Star Wars, Star Wars Customizable Card Game, card names, card text, and related marks remain with Lucasfilm Ltd., Disney, Decipher, and/or the Players Committee. This project claims none of those rights. Original arrangement, generators, and documentation in this repository may be copied to preserve and rebuild the encyclopedia.

See `LICENSE` and `NOTICE`.

## Layout

| Path | What it is |
| --- | --- |
| `pages/` | Encyclopedia wikitext (the backup) |
| `tools/dump_live.py` | Pulls current article text from wiki.swccg.com |
| `tools/word_copies.py` | Compares the card words on set pages and in errata tables with the card pages; read only |
| `.github/workflows/sync-from-live.yml` | Nightly at 08:17 UTC / 04:17 America/Caracas (and on-demand) dump → commit |
| `chrome/` | Shared site header/footer |
| `encyclopedia/` | Championship 60 transcribes (sheet emails redacted) |
| `authoring/` | Generators and apply helpers used to *build* the live wiki |

Card scans, PDFs, and other `File:` uploads live on the wiki and in the sibling backup [billbisco/swccg-wiki-files](https://github.com/billbisco/swccg-wiki-files). Dump them with `python tools/dump_images.py --out path/to/swccg-wiki-files/files`. GEMP importable decklists (XML/text uploads) are backed up too, and `files/USAGE.tsv` maps every file to the article(s) that use it. Extract rasters and dest-note dumps stay off GitHub.

## Update GitHub from the live wiki

```text
python tools/dump_live.py
```

Pulls current article text from [wiki.swccg.com](https://wiki.swccg.com) into `pages/` and writes `pages/INDEX.tsv` (`title<TAB>path`). A GitHub Action does the same every night (08:17 UTC / 04:17 America/Caracas) and on **Actions → Sync from live wiki → Run workflow**.

Title index only (no wikitext rewrite):

```text
python tools/dump_live.py --titles-only
```

After a leftover dest (or any apply TSV) has landed on the live wiki and passed QA, dump **only those titles** and commit:

```text
python tools/sync_delta.py --from-tsv path/to/event-xerox-delta.tsv --push
```

`sync_delta.py` pushes by default (`--no-push` to leave a local commit). It needs a GitHub token in `GH_TOKEN`. Do not dump the whole encyclopedia after every pair. The nightly Action `.github/workflows/sync-from-live.yml` is the full page-text backstop; `swccg-backup.timer` on the VPS is the incremental page and image backup. See `ops/UNPUSHED-WORK-GUARD.md`.

## Rebuild a wiki from this repo

1. Install MediaWiki (FlaggedRevs optional; the live site uses it).
2. Import wikitext from `pages/INDEX.tsv`:

```bash
python tools/import_pages.py
```

That prints MediaWiki `edit` commands driven by the index. The same TSV is what `authoring/apply-tsv.sh` consumes on a box that already has MediaWiki.

3. Copy `chrome/` into the site skin/header as on wiki.swccg.com.
4. Import images from [billbisco/swccg-wiki-files](https://github.com/billbisco/swccg-wiki-files) (`importImages.php` using `INDEX.tsv`).

See [billbisco/swccg-site](https://github.com/billbisco/swccg-site) for how GEMP, wiki, holotable, and files fit together.
