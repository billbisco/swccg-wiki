# Settings of the live wiki

Copies of the files that configure https://swccg.com/wiki. The server is the original; these copies let the wiki be rebuilt
and show when the server has changed. The code is the same as on the server. Comments are shortened, and passwords, keys,
server addresses and the data volume's number are left out.

| File here | On the server | What it does |
| --- | --- | --- |
| `LocalSettings.php` | `/opt/swccg-wiki/LocalSettings.php` | MediaWiki's main settings: address, database, skins; loads the files below in order |
| `flaggedrevs-settings.php` | `/opt/swccg-wiki/` | Reviewed revisions: who can edit, review and accept |
| `../../authoring/extra-settings.php` | `/opt/swccg-wiki/` | Everything else: extensions, uploads, sessions, rate limits, site sign-in, Recent Changes |
| `caching-settings.php` | `/opt/swccg-wiki/` | Page cache and message cache; loaded after the others |
| `sso-settings.php` | `/opt/swccg-wiki/` | The secret for the site sign-in (blank here) |
| `../../wiki/SwccgChrome.php`, `../../chrome/` | `/opt/swccg-wiki/` | Shared header, footer and search box |
| `../../wiki/extensions/SwccgSso/` | `/opt/swccg-wiki/extensions/` | The site sign-in extension |
| `swccg-wiki-logo.png` | `/opt/swccg-wiki/logo/` | Logo |
| `docker-compose.yml`, `docker-compose.localsettings.yml` | `/opt/swccg-wiki/` | The wiki and its database as containers. Always use both files together |
| `apache-wiki-prefix.conf` | `/opt/swccg-wiki/` | Makes `/wiki/` work inside the wiki container |
| `php-ini/` | inside the wiki image | PHP cache sizes and session rules |
| `robots.txt` | `/var/www/swccg.com/robots.txt` | Rules for crawlers, whole site. `/opt/swccg-wiki/robots.txt` is an old copy that nothing serves |
| `env.example` | `/opt/swccg-wiki/.env` | Names of the database passwords |

`gemp-xml-upload.php` is an older extract; the same block is in `extra-settings.php`.

## Not in this folder

- The wiki image `swccg/mediawiki:1.43.15-php8.3.38-cache1-names4`. It is built on the server and holds two things that
  are in no public file: the extension `SWCCGAccountNames`, which `extra-settings.php` loads, and changes to four MediaWiki
  files (`UserNameUtils`, `MediaWikiTitleCodec`, `Title`, `User`). Without the image, a rebuilt wiki does not start.
  The recipe for the image is in the private operations repository, folder `wiki-image`; `build.sh` there makes the same image.
- FlaggedRevs, which comes from mediawiki.org (the REL1_43 version).
- nginx, the passwords and the database. They are in the private backup.

- Two sections of `extra-settings.php`. The saved copy has only their hashes, in lines that begin with `# private section`. The
  sections are in the private operations repository, folder `wiki-settings`.

## Change a setting

1. Change the file on the server, keeping a dated `.bak` beside it. PHP picks the change up within 60 seconds.
2. Make the same change here. Leave out names, private remarks and secret values.
3. `python3 ops/wiki-config/check_drift.py --write`, then commit the file and `manifest.json` together.
4. A section that must stay private: put it between `# >>> name` and `# <<< name` on the server and save it in the private
   repository. Here add a line `# private section <hash>`; `check_drift.py --hash <live file>` prints the hash.

Write into the existing file on the server instead of replacing it: a container keeps reading the old file when a mounted
file is swapped for a new one, until it is recreated.

## Restore

1. Copy the files to the places in the table. Build the wiki image, and put FlaggedRevs in `extensions/FlaggedRevs`.
2. From the private backup, fill in `.env` (mode 0600), the three `SET-ON-THE-SERVER` values in `LocalSettings.php` and the one
   in `sso-settings.php` (both owned by root and group www-data, mode 0640).
3. In `extra-settings.php`, replace `<docker-gateway-ip>` with the gateway of the wiki's docker network. In
   `docker-compose.localsettings.yml`, replace `<volume>`.
4. Put the private sections at the end of `extra-settings.php`. Check each PHP file with `php -l`, then
   `docker compose -f docker-compose.yml -f docker-compose.localsettings.yml up -d`. With only the first file the wiki starts
   without its settings.
5. Restore the database, then run `check_drift.py`. It should end with "0 differ, 0 could not be read".

## The daily check

`check_drift.py` compares the live files with `manifest.json` and prints file names and line counts only. It changes nothing.
`ops/systemd/swccg-settings-drift.timer` runs it every day on the server; a difference sends a phone alert.
