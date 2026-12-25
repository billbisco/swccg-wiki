# Boilerplate cleanup (swccg-guild/work#1754)

Rules that cut or shorten sentences bots repeated on hundreds of wiki articles. Each module has a pure, idempotent `transform(title, text)`.

| Module | Pages |
| --- | --- |
| `a1.py`, `a1z.py` | Virtual Modern cards |
| `a2.py` | Decipher-era cards, errata slips and cards |
| `a3.py` | Virtual Legacy and Virtual Original cards |
| `a4.py` | Decklists |
| `a5.py`, `a5x.py` | Tournaments and tournament report leads |
| `a6.py` | People |
| `a7.py` | Species, characteristics, personas, formats, set hubs, magazines (also used by `authoring/characteristics/plain.py`) |

- `guard.py`: `losses(old, new)` lists refs, links, URLs, table rows, categories, templates and headings an edit would drop. Every loss needs a reason.
- The opening of each `|errata_history=` bullet, through its date and first ref, is read by `tools/navgen`: do not reword it.
- A batch script that creates pages should run its output through the matching module.
- `authoring/style_lint.py` flags the same sentences as `METHOD`.

`private_refs.py` removes private tracker names and ticket numbers from Talk, File and user pages. Edit summaries must not carry them either.
