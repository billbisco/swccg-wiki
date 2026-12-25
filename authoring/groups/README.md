# Card groups (blaster, snub fighter, Red Squadron, ...)

A group is a word other cards and rules use for a kind of weapon, device, starship, vehicle or creature. These scripts decide
which card versions are in which group, and write the [Card groups](https://swccg.com/wiki/Card_groups) pages and the
infobox data behind `Template:Card group/data`.

- `weapons/`: weapons and devices. `groups.py` holds the rules, `groups_decisions.json` the judgment calls (written by
  `mkdec.py`), `build.py` the pages, `merge_groups.py` the infobox data and the hub for both halves.
- `ships/src/`: starships, vehicles and creatures. `sgroups.py` holds the rules, `gpages.py` and `gout.py` the output,
  `glint.py` its checks, `known_diffs.json` the explained differences from GEMP.
- `weapons/FORMAT.md`: the shared format.

After a card batch, a page move or a change to a card's text (inputs from `../characteristics/dump_wk.py` and `fetch.py`):

```
export CH_DATA=<inputs> GEMP=<swccg-gemp checkout>
python3 groups_lint.py                                      # says what differs on the wiki
cd ships/src && python3 gout.py ../out --live && python3 glint.py ../out && cd ../../weapons
python3 build.py && python3 merge_groups.py merged          # then publish the pages and buckets that differ
```
