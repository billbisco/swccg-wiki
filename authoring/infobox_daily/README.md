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

What to do after a report: for species and characteristics, regenerate with `../characteristics/infobox.py` and publish the
buckets named; for card addresses, run `../card_links/card_links.py --fix`.

On the server `ops/systemd/swccg-infobox-daily.timer` runs it every day at 13:20 UTC and sends a phone alert unless all is in
order.
