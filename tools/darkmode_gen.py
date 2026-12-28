#!/usr/bin/env python3
"""darkmode_gen.py: generate dark-mode override CSS for wiki.swccg.com (swccg-guild/work#1523).

Reads core MediaWiki style modules (corecss.json) and MediaWiki:Common.css, finds every rule that sets a
colour, and writes an override for the same selector under the dark-theme class with a mapped dark colour.
Light mode is untouched: every output rule is scoped to html.skin-theme-clientpref-night (and to
html.skin-theme-clientpref-os inside @media (prefers-color-scheme: dark)).
"""
import colorsys, json, re, sys
import tinycss2

NIGHT = "html.skin-theme-clientpref-night"
OS = "html.skin-theme-clientpref-os"

NAMED = {"white": "#ffffff", "black": "#000000", "gray": "#808080", "grey": "#808080", "silver": "#c0c0c0",
         "red": "#ff0000", "green": "#008000", "blue": "#0000ff", "yellow": "#ffff00", "navy": "#000080",
         "maroon": "#800000", "orange": "#ffa500", "purple": "#800080", "teal": "#008080",
         "whitesmoke": "#f5f5f5", "gainsboro": "#dcdcdc", "lightgray": "#d3d3d3", "lightgrey": "#d3d3d3",
         "darkgray": "#a9a9a9", "darkgrey": "#a9a9a9", "dimgray": "#696969", "lightyellow": "#ffffe0",
         "ivory": "#fffff0", "beige": "#f5f5dc", "aliceblue": "#f0f8ff", "lavender": "#e6e6fa",
         "linen": "#faf0e6", "honeydew": "#f0fff0", "mintcream": "#f5fffa", "snow": "#fffafa",
         "ghostwhite": "#f8f8ff", "seashell": "#fff5ee", "oldlace": "#fdf5e6", "floralwhite": "#fffaf0",
         "cornsilk": "#fff8dc", "lemonchiffon": "#fffacd", "lightblue": "#add8e6", "lightcyan": "#e0ffff",
         "pink": "#ffc0cb", "mistyrose": "#ffe4e1", "darkred": "#8b0000", "darkgreen": "#006400",
         "darkblue": "#00008b"}

COLOR_RE = re.compile(r"#[0-9a-fA-F]{8}\b|#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3,4}\b|rgba?\([^)]*\)|\b(" + "|".join(NAMED) + r")\b", re.I)


def parse(c):
    c = c.strip().lower()
    if c in NAMED:
        c = NAMED[c]
    a = 1.0
    if c.startswith("#"):
        h = c[1:]
        if len(h) in (3, 4):
            h = "".join(x * 2 for x in h)
        r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
        if len(h) == 8:
            a = int(h[6:8], 16) / 255
    else:
        nums = re.findall(r"[\d.]+%?", c)
        if len(nums) < 3:
            return None
        def ch(x):
            return float(x[:-1]) * 2.55 if x.endswith("%") else float(x)
        r, g, b = (ch(x) for x in nums[:3])
        if len(nums) > 3:
            a = float(nums[3][:-1]) / 100 if nums[3].endswith("%") else float(nums[3])
    return r / 255, g / 255, b / 255, a


def fmt(r, g, b, a):
    r, g, b = (max(0, min(255, round(x * 255))) for x in (r, g, b))
    if a >= 0.999:
        return "#%02x%02x%02x" % (r, g, b)
    return "rgba(%d,%d,%d,%.3g)" % (r, g, b, a)


def lum(r, g, b):
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def remap(c, role):
    p = parse(c)
    if not p:
        return None
    r, g, b, a = p
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    if role == "bg":
        if l < 0.55:          # already dark (e.g. blue primary button, dark overlay): keep
            return None
        l2 = 0.105 + (1 - l) * 0.55
        s2 = s * 0.55
    elif role == "text":
        if l > 0.6:           # light text (on a coloured button): keep
            return None
        l2 = 0.90 - l * 0.55
        s2 = min(1, s * 0.9)
        if s > 0.4:            # saturated text (links, red links, diff markers): keep hue, lift
            l2 = max(l2, 0.72)
    else:  # border
        if l < 0.45:
            return None
        l2 = 0.17 + (1 - l) * 0.55
        s2 = s * 0.5
    r2, g2, b2 = colorsys.hls_to_rgb(h, l2, s2)
    return fmt(r2, g2, b2, a)


ROLE = {
    "color": "text", "caret-color": "text", "fill": "text", "-webkit-text-fill-color": "text",
    "background": "bg", "background-color": "bg",
    "border": "border", "border-color": "border", "border-top": "border", "border-bottom": "border",
    "border-left": "border", "border-right": "border", "border-top-color": "border",
    "border-bottom-color": "border", "border-left-color": "border", "border-right-color": "border",
    "outline": "border", "outline-color": "border", "column-rule": "border", "column-rule-color": "border",
    "box-shadow": "border", "text-decoration-color": "text",
}


TOKENS = {}
VAR_RE = re.compile(r"var\(\s*(--[\w-]+)\s*,\s*([^()]*(?:\([^()]*\))?[^()]*)\)")


def convert_value(prop, value):
    role = ROLE.get(prop)
    if not role:
        return None
    if "var(--" in value:
        for name, fb in VAR_RE.findall(value):
            fb = fb.strip()
            if COLOR_RE.fullmatch(fb) and name not in TOKENS:
                r2 = ("bg" if name.startswith("--background-color") else "border" if name.startswith(("--border-color", "--box-shadow", "--outline-color")) else "text" if name.startswith("--color") else role)
                if name in ("--color-inverted", "--color-inverted-fixed", "--color-inverted-primary"):
                    continue
                n = remap(fb, r2)
                if n:
                    TOKENS[name] = n
        return None
    if "url(" in value or "gradient(" in value:
        # icons / gradients: only touch an explicit trailing colour of a background shorthand
        if prop == "background":
            m = COLOR_RE.search(re.sub(r"url\([^)]*\)", "", re.sub(r"[a-z-]*gradient\(.*\)", "", value)))
            if m:
                new = remap(m.group(0), "bg")
                return ("background-color", new) if new else None
        return None
    changed = False
    def sub(m):
        nonlocal changed
        n = remap(m.group(0), role)
        if n:
            changed = True
            return n
        return m.group(0)
    out = COLOR_RE.sub(sub, value)
    if not changed:
        return None
    if prop == "background":
        cols = COLOR_RE.findall(out) and [m.group(0) for m in COLOR_RE.finditer(out)]
        return ("background-color", cols[0]) if cols else None
    return (prop, out)


def prefix(sel, root):
    out = []
    for s in sel.split(","):
        s = s.strip()
        if not s:
            continue
        if re.match(r"^html\b", s):
            s = root + s[4:]
        elif s.startswith(":root"):
            s = root + s[5:]
        else:
            s = root + " " + s
        out.append(s)
    return ",".join(out)


def rules(css, media=None):
    out = []
    for node in tinycss2.parse_stylesheet(css, skip_comments=True, skip_whitespace=True):
        if node.type == "at-rule":
            kw = node.lower_at_keyword
            if kw == "media" and node.content is not None:
                cond = tinycss2.serialize(node.prelude).strip()
                if "print" in cond and "screen" not in cond:
                    continue
                inner = tinycss2.serialize(node.content)
                out += rules(inner, cond if not media else media + " and " + cond)
            elif kw == "supports" and node.content is not None:
                out += rules(tinycss2.serialize(node.content), media)
            continue
        if node.type != "qualified-rule":
            continue
        sel = tinycss2.serialize(node.prelude).strip()
        if "::selection" in sel or "@" in sel:
            continue
        decls = []
        for d in tinycss2.parse_declaration_list(node.content, skip_comments=True, skip_whitespace=True):
            if d.type != "declaration":
                continue
            prop = d.lower_name
            val = tinycss2.serialize(d.value).strip()
            conv = convert_value(prop, val)
            if conv:
                decls.append("%s:%s%s" % (conv[0], conv[1], " !important" if d.important else ""))
        if decls:
            out.append((media, sel, decls))
    return out


def emit(rs, root):
    by_media = {}
    for media, sel, decls in rs:
        by_media.setdefault(media, []).append("%s{%s}" % (prefix(sel, root), ";".join(decls)))
    parts = []
    for media, lines in by_media.items():
        body = "\n".join(lines)
        parts.append(body if media is None else "@media %s{\n%s\n}" % (media, body))
    return "\n".join(parts)


MODULES = """skins.vector.styles.legacy ext.cite.styles ext.flaggedRevs.basic ext.flaggedRevs.advanced
mediawiki.codex.messagebox.styles mediawiki.diff.styles mediawiki.interface.helpers.styles mediawiki.special
mediawiki.special.changeslist mediawiki.special.changeslist.legend mediawiki.special.changeslist.enhanced
mediawiki.rcfilters.filters.ui mediawiki.rcfilters.filters.base.styles mediawiki.rcfilters.highlightCircles.seenunseen.styles
oojs-ui-core.styles oojs-ui-widgets.styles ext.wikiEditor mediawiki.htmlform.styles mediawiki.htmlform.ooui.styles
codex-styles mediawiki.widgets.DateInputWidget.styles mediawiki.searchSuggest mediawiki.page.gallery.styles
mediawiki.action.edit.styles mediawiki.special.preferences.styles.ooui mediawiki.special.userlogin.common.styles
mediawiki.notification mediawiki.action.history.styles mediawiki.special.search.styles mediawiki.ui.button
mediawiki.ui.input ext.abuseFilter mediawiki.content.json mediawiki.action.view.filepage mediawiki.pager.styles
mediawiki.debug mediawiki.skinning.interface mediawiki.skinning.content.parsoid mediawiki.page.preview""".split()
BASE = "https://swccg.com/wiki/"
MARKER = "/* ===== Dark mode (swccg-guild/work#1523)"


def fetch(url):
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": "swccg-wiki darkmode_gen (swccg-guild/work#1523)"})
    return urllib.request.urlopen(req, timeout=60).read().decode("utf-8", "replace")


if __name__ == "__main__":
    # Usage: darkmode_gen.py [extra.css] > dark.css   (prints the block to put after the marker in MediaWiki:Common.css)
    import os
    extra = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "darkmode_extra.css")
    src = ""
    for m in MODULES:
        src += "\n" + fetch(BASE + "load.php?lang=en&modules=%s&only=styles&skin=vector" % m)
    common = fetch(BASE + "index.php?title=MediaWiki:Common.css&action=raw")
    src += "\n" + common.split(MARKER)[0]
    rs = rules(src)
    # de-duplicate identical (media, selector, decls)
    seen, uniq = set(), []
    for r in rs:
        k = (r[0], r[1], tuple(r[2]))
        if k not in seen:
            seen.add(k)
            uniq.append(r)
    print(len(rs), "rules,", len(uniq), "unique", file=sys.stderr)
    tok = NIGHT + "{color-scheme:dark;" + ";".join("%s:%s" % kv for kv in sorted(TOKENS.items())) + "}"
    print(len(TOKENS), "tokens", file=sys.stderr)
    night = tok + "\n" + emit(uniq, NIGHT)
    print(len(night), "chars night block", file=sys.stderr)
    block = night + "\n" + open(extra).read()
    # Automatic (#1524): the same rules for html.skin-theme-clientpref-os while the device asks for dark,
    # so Auto needs no JavaScript and draws dark from the first paint.
    os_block = "/* Auto: same rules while the device is in dark mode */\n@media (prefers-color-scheme: dark){\n" + block.replace(NIGHT, OS) + "\n}\n"
    sys.stdout.write(block + "\n" + os_block)
