# Decipher strategy authors

- `links.py`: links the byline of a card's `|strategy=` text to the author's page (visible text unchanged).
- `groups.json`: author -> cards they wrote for; each card with its first printing first, then the later pages that repeat the text.
- `check.py`: on a wiki dump, checks that every byline is linked and that each author page lists each card **once**, by its first printing (Bill, 24 December 2026).
