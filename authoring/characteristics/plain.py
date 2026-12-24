'''Final wording for generated characteristic and species pages (swccg-guild/work#1754, 24 December 2026).
page.py and spage.py pass their output through this, so a regenerated page keeps the short lead: the shared rule and the
table explanation live once on the hubs (Characteristic, Species), not on every page.'''
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'boilerplate'))
import a7
def plain(title, text):
    return a7.transform(title, text)
