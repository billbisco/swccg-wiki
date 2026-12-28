# Wiki dark mode (swccg-guild/work#1523)

Readers pick **Light / Dark / Auto** with the switch at the top right of every wiki page. Default is Light. Auto follows the device's dark-mode setting.

## How it works

- **Switch:** top of [MediaWiki:Common.js](https://swccg.com/wiki/MediaWiki:Common.js). The choice is stored in MediaWiki's own client-preferences cookie `wikimwclientpreferences` as `skin-theme-clientpref-day|night|os`, using the same classes as Vector 2022 and Minerva. The switch puts the matching class on `<html>`. For Auto it adds `skin-theme-clientpref-night` while the device asks for dark.
- **Styles:** the end of [MediaWiki:Common.css](https://swccg.com/wiki/MediaWiki:Common.css), after the `/* ===== Dark mode (swccg-guild/work#1523)` marker. Every rule there is scoped to `html.skin-theme-clientpref-night`, so Light is untouched. The only exceptions are two small contrast fixes at the very end, which apply to both themes.
  - **Generated part:** `darkmode_gen.py` reads MediaWiki's own style modules (legacy Vector, OOUI, Codex, diff, history, Recent changes, FlaggedRevs and so on) plus Common.css above the marker. For every rule that sets a colour, it writes the same selector under the dark class with a mapped dark colour. Rules that use Codex design tokens (`var(--token, #fallback)`) are handled by setting the tokens once on `<html>`.
  - **Hand part:** `darkmode_extra.css` covers inline `style=` colours in templates and on the Main Page (Versions navigators' grey, Featured mystery, Help wanted, Errata highlight, MissingData, Documentation), the switch styles, and the image conventions.
- **Images:** card scans, photos and set images are never recoloured. If a transparent line-art image disappears on dark, give it class `swccg-lineart` (or MediaWiki's `notheme`) to put a light card behind it. `skin-invert` inverts an image on dark (only for black-on-transparent diagrams).

## Updating

After changing Common.css above the marker, or after a MediaWiki upgrade:

```
python3 tools/darkmode_gen.py > dark.css      # prints generated rules + darkmode_extra.css
```

Then replace everything after the marker's header comment in MediaWiki:Common.css with `dark.css`. The edit needs an interface-admin account. Site CSS is cached for about 5 minutes.

## Checks

- `python3 tools/darkmode_colour_report.py`: lists inline colours in templates and on the Main Page that dark mode doesn't cover. It exits 1 if there are any. Run it after template work, and add a hand rule (or use a class) for anything it lists.
- `python3 tools/darkmode_verify.py <outdir>`: runs axe colour-contrast in Light and Dark on the representative pages and takes screenshots. It needs Playwright and `npm install axe-core`.

## Known limits

- **Brief light flash for Dark/Auto.** The theme class is set by Common.js, which runs after the page has drawn. To remove the flash, the wiki's chrome extension should add `skin-theme-clientpref-day` to `<html>` (OutputPage `addHtmlClasses`) for the legacy Vector skin. MediaWiki's own inline head script then applies the cookie before first paint. That's a one-line server change; see #1523.
- **Mobile:** the wiki serves legacy Vector to phones too (desktop viewport), so the same switch and styles apply.
