# Capacity and permanent pilot rows

`capacity.py <outdir>` reads the game text of every starship and vehicle version page and writes the infobox data behind
`Template:Card capacity/data`. `capacity_lint.py` compares the live wiki with it. `crosscheck.py` compares it with GEMP and
the Players Committee card data. Inputs: `CH_DATA`, made by `../characteristics/dump_wk.py`.
