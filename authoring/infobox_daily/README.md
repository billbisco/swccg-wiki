# Daily check of generated infobox data

`infobox_daily.py` reads every card article, signed out, and runs the checks listed in `checks.txt`:

- **Species and characteristics**: the data behind the infobox rows equals what the card articles give now.
- **Capacity and permanent pilots**, **Card groups**: the same for the starship, vehicle, weapon, device and creature rows.
- **Error lists of the wiki** (`../error_lists/error_lists.py`): reference errors, doubled template fields, missing templates,
  categories without a page, pages without a category, double and broken redirects. The lists are kept empty, so each title in
  the report is new. It also reports when more than 200 missing pages are linked.
- **Card addresses used by GEMP**: every card GEMP can show has a `Card:<id>` address that opens the right article.

```
python3 infobox_daily.py --gemp <swccg-gemp folder>
```

It takes 10 to 15 minutes, sends at most one request a second and cannot edit. Exit 0: in order. 1: drift. 2: a check could not
run, so nothing is known; run it again before acting. To add a check, add a line to `checks.txt`.

## Who keeps the data up to date

`refresh.py` writes the same data again every night, as the last part of `ops/wiki-decks/run.sh` (about 07:00 UTC). A new, renamed
or corrected card page so gets its infobox rows, groups and `Card:` address without anybody remembering it. It writes only what
differs, and nothing at all when the change looks too big; then a message goes to the phone.

```
python3 refresh.py --gemp /opt/gemp-swccg --dry      # on the server: what would be written
python3 refresh.py --gemp /opt/gemp-swccg            # write it now
```

So a report of the daily check is about what a person must do:
- **no page X (species)**: make the page, as the other species pages are, and add it to [Species](https://swccg.com/wiki/Species).
- **lore without a decision**: see `../groups/README.md`.
- **UNDECIDED** card id: see `../card_links/README.md`.
- **differs**: the page was made after the nightly run, or that run failed: `infobox-refresh.log` in `/mnt/HC_Volume_107153504/wiki-decks`.
- **Error lists**: repair the pages named.

On the server `ops/systemd/swccg-infobox-daily.timer` runs it every day at 13:20 UTC and sends a phone alert unless all is in
order.
