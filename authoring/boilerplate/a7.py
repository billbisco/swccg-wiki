"""a7 - #1754: boilerplate cut from generated reference pages (species, characteristics, personas, formats, set hubs, teams, magazines).
transform(title, text) -> text. Pure, idempotent. Card pages are left alone."""
import re
REF = r'(?:<ref\b[^>/]*/>|<ref\b[^>/]*>.*?</ref>)'
RS = r'(?:\s?' + REF + r')*'          # a run of refs
DEF = re.compile(r'<ref\s+name\s*=\s*"?([^">/]+?)"?\s*>.*?</ref>', re.S)


def _defs(t):
    return {m[1]: m[0] for m in DEF.finditer(t)}


def _fix_refs(old, new):
    """If a cut removed a ref's definition while the name is still used, put the definition at the first use."""
    od, nd = _defs(old), _defs(new)
    for name, full in od.items():
        if name not in nd:
            pat = re.compile(r'<ref\s+name\s*=\s*"?' + re.escape(name) + r'"?\s*/>')
            new = pat.sub(lambda m: full, new, count=1)
    return new


def _cat(t, *names):
    return any(re.search(r'\[\[Category:' + re.escape(n) + r'\s*[\]|]', t) for n in names)


def _counts(l, d):
    n = l + d
    if n == 1:
        return 'one card, on the ' + ('Light' if l else 'Dark') + ' Side'
    if l and d:
        return f'{n} cards: {l} Light Side and {d} Dark Side'
    side = 'Light' if l else 'Dark'
    return f'{n} cards, {"both" if n == 2 else "all"} {side} Side'


COUNT = re.compile(r"(?:These (\d+) cards \((\d+) Light Side, (\d+) Dark Side\)|This card \((Light|Dark) Side\)) (?:are|is|have|has) (.*?) by their own title, lore or game text, under the rule above\." + RS + r" Each line is one card: [^\n]*\n")


def _lv(m):
    if m[1]:
        return int(m[2]), int(m[3])
    return (1, 0) if m[4] == 'Light' else (0, 1)


# ---------------------------------------------------------------- species
def species(title, t):
    if title == 'Species':
        t = re.sub(r"(\* Only characters have a species: [^\n]*? does not\.)(<ref name=\"ar2023\" />)(?!<ref name=\"gl20\")",
                   lambda m: m[1] + m[2] + GL20, t)
        t = t.replace("Each page gives the rule and every card of that species, generated from card data (115 species, 359 cards).<ref name=\"ar2023\" />",
                      "The game has 115 species on 359 cards. Each species page quotes the words that give a card its species; its Set(s) column gives the first set and any Virtual remakes, not reprints.")
        return t
    m = COUNT.search(t)
    if not m:
        return t
    l, d = _lv(m)
    t = t[:m.start()] + t[m.end():]
    own = []            # a rule of this species only (Corellian, Mandalorian) moves to the lead

    def rules(k):
        for b in k[1].strip().split('\n'):
            if not re.match(r"\* (?:Only characters have a species\. A starship, |A character is an? .*? when the word appears in its title, |Human is not a species, nor is humanoid\.)", b):
                own.append(' ' + b[2:])
        return ''
    t = re.sub(r"== Rules ==\n((?:\* [^\n]*\n)+)\n", rules, t, count=1)
    t = re.sub(r"('''[^\n]*?''') is a species in ''\[\[Star Wars CCG\]\]''\. Species are \[\[Characteristic\|characteristics\]\]: a card or rule that names a species applies to every character of that species\.(" + RS + ")",
               lambda k: f"{k[1]} is a [[species]] in ''[[Star Wars CCG]]''." + (re.search(r'<ref name="ar2023">.*?</ref>', k[2], re.S) or [''])[0] + f" It has {_counts(l, d)}." + ''.join(own), t, count=1)
    return t


GL20 = '<ref name="gl20">[[Media:Decipher Glossary 1998.pdf|Star Wars Customizable Card Game Glossary, Version 2.0]], Decipher (November 1998), p. 35, “characteristics”. Preserved copy: [https://web.archive.org/web/20061215115652id_/http://decipher.com/starwars/rules/pdf/swccgglossary.pdf Internet Archive]. [[Decipher Glossary 2.0|Wiki transcription]].</ref>'


# ---------------------------------------------------------------- characteristics
def characteristic(title, t):
    if title == 'Characteristic':
        t = t.replace("Each page gives the rule and every card with that characteristic, generated from card data.<ref name=\"ar2023\" />",
                      "Each page lists the characters with that characteristic and quotes the words that give it to them. The Set(s) column gives the first set and any Virtual remakes, not reprints.<ref name=\"ar2023\" />")
        if 'if that game text is canceled' not in t:
            t = re.sub(r"(\* Characters can also gain characteristics from other cards, [^\n]*\n)",
                       lambda m: m[1] + "* A character keeps a characteristic from its own game text if that game text is canceled, unless the characteristic was conditional.<ref name=\"ar2023\" />\n", t, count=1)
        return t
    m = COUNT.search(t)
    if m:
        l, d = _lv(m)
        n = l + d
        what = m[5]
        if n == 1:
            q = re.search(r"each Virtual remake that ((?:is|has) [^;\n]*);", m[0])
            s = f"One card, on the {'Light' if l else 'Dark'} Side, {q[1]} by its own title, lore or game text."
        else:
            verb = 'have' if what.startswith('the ') else 'are'
            tail = f": {l} Light Side and {d} Dark Side." if l and d else f", {'both' if n == 2 else 'all'} {'Light' if l else 'Dark'} Side."
            s = f"{n} cards {verb} {what} by their own title, lore or game text{tail}"
        t = t[:m.start()] + s + '\n' + t[m.end():]
    # lead
    t = re.sub(r"(\[\[)#Rules\|characteristic\]\] in ''\[\[Star Wars CCG\]\]''\. [^\n.]*? is on the Players Committee's list of characteristics, the words other cards and rules can refer to: a card that names [^\n]*? affects every character that has the characteristic\.",
               "[[characteristic]] in ''[[Star Wars CCG]]''.", t, count=1)
    # generic rules, all explained on the hub
    t = re.sub(r"\* Only characters have characteristics\. A starship, Effect or other card with \"[^\"\n]*\" in its title or lore is not [^\n.]*?\." + RS + r"\n", '', t)
    t = re.sub(r"\* A character has the characteristic when the word appears in its title, [^\n]*? A non-unique card also has it when [^\n]*? have it\." + RS + r"\n", '', t)
    t = re.sub(r"\* A character can also gain a characteristic from another card(?: \(below\))?\." + RS + r"\n", '', t)
    t = re.sub(r"\* Bold type in lore has no effect on play: a character whose lore names the characteristic without bold still has it\." + RS + r"\n", '', t)
    def gt(k):
        ex = k[1]
        if not ex:
            return ''
        q = re.search(r'\("([^"]*)"\)', ex)
        if q and ('“' + q[1] + '”') in t:      # the table's Notes column already quotes it
            return ''
        return '* ' + ex + (k[2] or '') + '\n'
    t = re.sub(r"\* Game text counts when it describes the card itself(?:\.|: ((?:\[\[[^\]]*\]\]) is [^\n]*?\(\"[^\"\n]*\"\)\.)) (?:A character keeps a characteristic from its own game text|He stays a smuggler) if that game text is canceled, unless the characteristic was conditional\.(" + RS + r")\n", gt, t)
    t = re.sub(r"== Rules ==\n+(?===)", '', t)
    return t


# ---------------------------------------------------------------- personas
PTAIL = (r"The \d+ card pages? of the .*? personas? falls? under \d+ card titles?, listed below in release order \(Decipher cards first, then the Players Committee's Virtual cards\)\.",
         r"The card titles and documented source states are listed below, with Decipher cards before the Players Committee.s Virtual cards\.",
         r"The documented card titles and source states are listed below in release order, with Decipher cards before Virtual cards\.",
         r"Cards and dated image publications (?:of the .*? persona|representing .*?) are listed below, with Decipher printings before the Players Committee.s Virtual cards\.",
         r"The card family and its published image variants are listed below, with Decipher cards before the Players Committee.s Virtual cards\.")


def persona(title, t):
    a = len(re.findall(r"^\|-[^\n]*\n\| ", t, re.M))          # table rows: one per version
    b = len(re.findall(r"^===[^=\n]+===\s*$", t, re.M))        # one heading per card title
    pages_ = set(re.findall(r"^\|-[^\n]*\n\| .*?\|\| \[\[([^\]|]+)", t, re.M))

    def r(m):
        name, kind, ref, tail = m[1], m[2], m[3], m[4]
        for p in PTAIL:
            c = re.match(p, tail)
            if c:
                ver = f"{a} versions" if a != 1 else "one version"
                tl = f"{b} card titles" if b != 1 else "one card title"
                if a != len(pages_):          # several images of one version: no version count
                    return f"'''{name}''' is a {kind} [[persona]] with cards under {tl}.{ref}" + tail[c.end():]
                return f"'''{name}''' is a {kind} [[persona]] with {ver} under {tl}.{ref}" + tail[c.end():]
        return m[0]
    return re.sub(r"'''([^\n]*?)''' is a \[\[persona\]\]: every card that represents this (\w+) counts as the same \w+, whatever its title, and each player may have only one card of a persona on the table at a time\.(" + RS + r") ([^\n]*)",
                  r, t, count=1)


# ---------------------------------------------------------------- formats
DECK = re.compile(r"\{\| class=\"wikitable\"\n! Default deck size on \[\[GEMP\]\]\n\| 60 cards\n\|\}\nThe GEMP format definition sets no deck size, so GEMP uses its default of 60 cards\.")


def formats(title, t):
    t = DECK.sub("The default deck size on [[GEMP]] is 60 cards.", t)
    t = re.sub(r"The (?:GEMP format )?definition sets no deck size, so GEMP uses its default of 60 cards\.", "GEMP uses its default deck size of 60 cards.", t)
    t = t.replace(" used this format, newest first.\n", " used this format.\n")
    t = t.replace(" is recorded in this format yet. Events are added here when their page gives this format.\n", " is recorded in this format.\n")
    t = re.sub(r"^\* '''In use:''' unknown\n", '', t, flags=re.M)
    # display name that only repeats the title
    def dn(m):
        a = m[1].replace('&ndash;', '-').strip()
        if a != m[2].strip():
            return m[0]
        return f"'''{m[1]}'''" + (f" ({m[3].strip()})" if m[3].strip() else '')
    t = re.sub(r"'''([^'\n]*(?:'[^'\n]+)*)''' \(display name '''([^'\n]*(?:'[^'\n]+)*)'''(?:; )?([^()\n]*)\)", dn, t, count=1)
    t = t.replace("is a constructed environment whose legal pool is the printed", "is a constructed format whose card pool is the printed")
    t = re.sub(r"the same environment is <code>[a-z0-9_]+</code> \((set ids [^)\n]*)\)", r"it covers \1", t)
    # original-era Virtual Set pools
    sn = re.search(r"The short name '''(POVS\d+)'''(?: and the reader name '''[^'\n]*''')? (?:redirects? here|is used in GEMP importable deck file names)\.", t)
    if sn:
        t = re.sub(r" ?" + re.escape(sn[0]) + RS, '', t, count=1)
        if f"('''{sn[1]}''')" not in t:
            t = t.replace(f"'''{title}'''", f"'''{title}''' ('''{sn[1]}''')", 1)
    t = re.sub(r"\n+Wiki decklists use this format when the newest original-era virtual card in the list comes from Virtual Set \d+\." + RS, '', t)
    t = re.sub(r"\{\{Hatnote\|This page is printed Decipher cards plus original Virtual Sets? [^\n]*?It is not (?:the post-2014|current) (\[\[Virtual Set \d+\]\])(?: and not a GEMP environment| and not (\[\[Premiere to Virtual Set 3\]\]))?\.\}\}",
               lambda m: "{{Hatnote|For the set released after 2014, see " + m[1] + (". For the 2025 format, see " + m[2] if m[2] else '') + ".}}", t)
    # decklist lead-ins that repeat the heading
    t = re.sub(r"(=== Printed Decipher cards only ===\n)These decks use only printed Decipher cards\. Each is listed with its legal day\.\n+", r"\1", t)
    t = re.sub(r" ?Each is listed with its legal day\.", '', t)
    # statements about what the wiki or its sources lack
    t = re.sub(r"(?:(?<=\n)|(?<=[.>]) )No source (?:gives|links|says) [^\n]*?\." + RS + r"(?= |\n)", '', t)
    t = re.sub(r"(?:(?<=\n)|(?<=[.>]) )No event (?:under|in) (?:the|this) [^\n.]*? (?:is|are) recorded on this wiki\." + RS + r"(?= |\n)", '', t)
    # an Organized play section that only repeats the event in the Tournaments table
    m = re.search(r"== Organized play ==\n+((?:\* \[\[[^\]|]*\]\]\n)+)\n*(?===)", t)
    if m:
        rest = t[:m.start()] + t[m.end():]
        if all(x in rest for x in re.findall(r"\[\[[^\]|]*\]\]", m[1])):
            t = rest
    t = re.sub(r"\n(== (?:History|Events|Organized play|Use) ==)\n+(?=== )", '\n', t)
    return t


# ---------------------------------------------------------------- set hubs
MON = '(?:January|February|March|April|May|June|July|August|September|October|November|December)'
SLIP = r"The Players Committee issued the cards as printed slips: print the sheet, cut out the area beneath the card title, and sleeve the cutout with the original card\."


def sets(title, t):
    # current Virtual Sets
    t = re.sub(r"\n+Current virtual cards are maintained by the Star Wars CCG Players Committee\. Printable slips are published with each set\.\n", '\n', t)
    t = re.sub(r" ?These are not Decipher cards\.(?: Printable slips are published with each update\.)?", '', t)
    t = re.sub(r"('''Virtual Set \d+''') is a Players Committee virtual expansion from the 2014 Reset onward\. It was released (\d+ " + MON + r" \d{4})\.",
               r"\1 is a [[Players Committee]] virtual set of the [[Virtual Modern]] era, released on \2.", t)
    t = re.sub(r"('''Virtual Set \d+''') is a Players Committee virtual expansion from the 2014 Reset onward\.",
               r"\1 is a [[Players Committee]] virtual set of the [[Virtual Modern]] era.", t)
    t = re.sub(r"\bIt was released (\d+ " + MON + r" \d{4})", r"It was released on \1", t)
    t = re.sub(r"(Cards that were published in this set and later blanked or retired by the Players Committee\.) Each keeps its own version history; a card whose GEMP slot was later reused for another card is not part of the new card's family\.", r"\1", t)
    t = re.sub(r"\n{3,}(?=== )", "\n\n", t)
    # original numbered Virtual Sets
    t = re.sub(r"Each of its (\d+) cards is a printed slip that replaces the bottom half of a \[\[Decipher\]\] card\. The slip gives new game text, stats and icons; the title, lore and art stay as printed\.",
               r"Its \1 cards are [[V-slips]] that replace the bottom half of a [[Decipher]] card.", t)
    t = re.sub(r"Its (\d+) cards are printed slips placed over \[\[Decipher\]\] cards\. Some replace only the bottom half, giving new game text, stats and icons\. Others cover the whole card and make a new card; the slip's caption names the Decipher card it covers\.",
               r"Its \1 cards are [[V-slips]] placed over [[Decipher]] cards: some replace the bottom half, and others cover the whole card and make a new one.", t)
    def img(m):
        tail = m[1]
        if 'written out in full' in tail:
            g = "Game text is written out in full; the slips use the shorthand explained at [[Virtual card icons]]."
        else:
            g = "[[Virtual card icons]] explains the icon shorthand of the slips."
        return ("The Card image column shows the Original or Remastered image chosen in [[SWCCG Wiki:Display settings|Display settings]]. "
                "The remastered images are fan reconstructions made in 2026, not Committee products (see [[Typography of Star Wars CCG cards]]). " + g)
    t = re.sub(r"The Card image column shows each card as a full card\. Where both renditions exist, [^\n]*?\(see \[\[Typography of Star Wars CCG cards\]\]\)\. (Game text is [^\n]*)", img, t)
    t = t.replace(", not in the Remaster template shown in the table above", "")
    t = t.replace("Copies on this wiki: the Remaster sheet PDF", "PDF copies: the Remaster sheet")
    t = t.replace(" and the first sheet PDF [[Media:", " and the first sheet [[Media:")
    t = t.replace("Each old slip is a version of its card. ", "")
    t = t.replace(" Every page gives the full text of each version with its source.", "")
    t = t.replace(", copy on this wiki of the official PDF above (byte-identical to the Internet Archive copy)", ", copy of the official PDF above")
    t = t.replace("(same official text date; the file bytes differ from the archived official PDF)", "(same official text date)")
    # Legacy Virtual Blocks
    if re.fullmatch(r'Virtual Block \d', title):
        t = re.sub(r"('''Virtual Block \d''')( \([^)\n]*\))? is a Players Committee '''legacy''' virtual expansion( \([^)\n]*\)| from the late pre-reset period)?\. These cards are no longer valid for competitive play; use the Decipher sets and the current virtual sets \(2014 Reset onward\)\.",
                   lambda m: f"{m[1]}{m[2] or ''} is a [[Players Committee]] virtual set of the [[Virtual Legacy]] era, issued as printable [[V-slips]].", t)
        t = re.sub(r"\n\n" + SLIP + "(" + RS + ")", r"\1", t)
        t = re.sub(r" " + SLIP + "(" + RS + ")", r"\1", t)
        t = re.sub(r"The '''September 2009''' (?:hub Date|date) is the Block '''reorganization''' date, not the first print year of every card\. On 16 September 2009 the Players Committee announced completion of Virtual Set 6: Reflections IV\. The same announcement realigned the existing virtual sets \(Virtual Sets 1–18\) into thematic Virtual Blocks\.(" + RS + r") Constituent cards were originally released across 2002–2009 as Virtual Sets 1–18\.",
                   r"The Players Committee announced the block on 16 September 2009, when it [[2009 Virtual Block Reorganization|regrouped]] Virtual Sets 1–18, first released between 2002 and 2009, into thematic Virtual Blocks.\1", t)
        t = re.sub(r"\n+The combined legacy list is also published as Virtual Master on the Players Committee cardlists\.", '', t)
        t = re.sub(r"\n+Some of these cards were later reused in the current virtual sets \(2014 Reset onward\), usually with updated frames and set icons\.", '', t)
    return t


# ---------------------------------------------------------------- exact edits: title -> [(old, new)]
X = {
 'Premiere - Death Star II': [
  ("As configured in GEMP <code>swccgFormats.json</code>, the environment includes set ids", "On GEMP the format includes set ids"),
  ("plus the premium/reflections ids listed for that format entry (ids <code>101&ndash;111</code>)", "and premium and Reflections ids <code>101&ndash;111</code>"),
  ("In plain language: printed Decipher cards from Premiere through Death Star II (and the premium products GEMP maps into those ids). It does '''not''' include", "It does not include"),
  (" unless a specific event document says otherwise", "")],
 'Open': [('When GEMP first named the format "Open", and whether the Players Committee ever formally renamed Standard, is not known from these sources. ', '')],
 'Jawa Format': [("{{Hatnote|This page is the constructed format, not the [[Jawa]] card.}}", "{{Hatnote|For the card, see [[Jawa]].}}")],
 'Premiere to Virtual Set 3': [(" The event sources on this wiki do not say whether the event used that format or what deck rules it had.", "")],
 'Premiere - Virtual Set 3': [("The sources on this wiki do not say which GEMP format that event used; see [[Premiere to Virtual Set 3]].", "See [[Premiere to Virtual Set 3]].")],
 'Premiere - Original VS3': [("{{Hatnote|This page is printed Decipher cards plus original Virtual Sets 1–3 (2002 PDF slips). It is not [[Premiere to Virtual Set 3]] (2025 current-virtual retro) and not the GEMP environment named Premiere - Virtual Set 3.}}", "{{Hatnote|For the 2025 format, see [[Premiere to Virtual Set 3]]. For the GEMP format, see [[Premiere - Virtual Set 3]].}}")],
 'Legacy Open': [("1=This page is the fixed pre-reset format played since 2014. For", "1=For"),
  ('The name "Legacy Open" is this wiki\'s title, pairing the format with [[Open]]; Players Committee sources and GEMP call it Legacy.', 'Players Committee sources and GEMP call the format Legacy.')],
 'Ewok': [(" No source on this wiki gives its dates or results yet.", "")],
 'The Bith Shuffle (format)': [("This page is the tournament format. For", "For")],
 'Team Tournament Formats': [(" Which events used these exact rules is not recorded on this wiki.", "")],
 'Premiere - Original VS12': [(", so their decklists on this wiki are filed under this pool.", ".")],
 'Premiere - Virtual Block 7.4': [("Only the headline survives in the preserved copies used here; which cards changed is not recorded on this page.", "Only the headline survives.")],
 'Premiere - Virtual Block 8.1': [(" Whether the four 8.2 preview cards were tournament legal before 8.2 itself is not known.", "")],
 'Premiere - Virtual Block 8.2': [("This wiki does not treat the preview as a separate pool: from January 2013", "From January 2013"), (" The exact date they became legal is not known.", "")],
 'Premiere - Virtual Block 8.3': [("This wiki does not treat the preview as a separate pool: from mid-2013", "From mid-2013")],
 'Premiere - Virtual Block 9.1': [("the fixed Legacy format, which this wiki calls [[Legacy Open]]", "the fixed Legacy format ([[Legacy Open]])"),
  (" Whether 9.2, or a mini set for Worlds, was ever tournament legal is unknown, so this wiki treats 9.1 as the last dated pool.", "")],
 'Formats': [(" Every format the wiki documents is listed with where it comes from and how many recorded tournaments used it. Each format has its own page with its card pool, history and tournaments.", ""),
  ("== How to read this page ==", "== Where format names come from ==")],
 'V-slips': [("== Era hubs on this wiki ==", "== Eras ==")],
 'Virtual Block 6': [("The hub Date is '''September 2009''' for the Reflections IV core, announced with the 16 September 2009 Players Committee homepage news (Reflections IV + virtual-set realignment).", "The Players Committee announced the Reflections IV core on 16 September 2009, together with the [[2009 Virtual Block Reorganization|regrouping]] of the earlier virtual sets."),
  ("Later Block 6 subsets: Virtual Set 6.2 Domain of Evil (7 December 2009; tournament legal 21 December 2009); Virtual Set 6.3 Mercenaries", "Later releases: 6.2 Domain Of Evil (7 December 2009; tournament legal 21 December 2009) and 6.3 Mercenaries")],
 'Virtual Block 7': [("The first subset, Virtual Set 7.1 Ultimate Power,", "The first release, 7.1 Ultimate Power,"), ("Later subsets:", "Later releases:")],
 'Virtual Block 8': [("The hub Date is that of the first subset, Virtual Set 8.1 Scoundrels ('''May 2012''').", "The first release, 8.1 Scoundrels, came out in May 2012."), ("Later subsets:", "Later releases:")],
 'Virtual Set 1: Legacy': [("The early layouts, [[#Premium Edition|Premium Edition]] and PC remaster are documented below. The card list pairs the PC-remastered slips with a full-card image: the historical Holotable rendering (Original) or a full-card reconstruction made for the wiki in 2026 (Remastered), following the reader's choice on [[SWCCG Wiki:Display settings|Display settings]] (default Original). The historical publication articles remain linked through Versions.",
  "The card list pairs the PC-remastered slips with the Original or Remastered image chosen in [[SWCCG Wiki:Display settings|Display settings]]. The Remastered images are fan reconstructions made in 2026, not Committee products (see [[Typography of Star Wars CCG cards]]).")],
 'Virtual Set 7: Shadows Of The Empire': [("The base page of each Virtual Original card, “… (V) (Virtual Set 7)”, is the July 2004 slip. The October 2004 sheet changed the words of 5 cards (Uh-oh! (V)'s slip number became “11a”); those texts are “(Errata)” pages. On the other slips the second sheet has the same words and look, so it is shown as a second image of the base page. The Remaster text shown in the table above is the latest version of each card.",
  "The October 2004 sheet changed the words of 5 cards and renumbered Uh-oh! (V) as “11a”; the other slips have the same words and look on both sheets. The Remaster text in the table above is the latest version of each card.")],
 'Virtual Set 8: Jabba\'s Court': [("The “… (V) (Virtual Set 8: Jabba's Court) (Original)” page of each Virtual Original card is the November 2004 slip; the Remaster text shown in the table above (official text as of 4 December 2006, with the Committee's 2007 re-edits) is its “(Remastered 2006)” page. Four cards",
  "The table above gives the Remaster text (official as of 4 December 2006, with the Committee's 2007 re-edits). Four cards"),
  (", each on its own “(PC Errata 2005)” or “(PC Errata 2006)” page: ", ": ")],
 'Virtual Set: Defensive Shields': [("The Remaster column sets each slip onto its printed Decipher card, re-typeset at 600 DPI in the style of the Committee's later Holotable cards, the same way as the remasters of [[Virtual Sets (2002-2009)|Virtual Sets 1–17]]. They were made for the wiki in 2026 and are fan reconstructions, not Committee products (see", "The images in the Remaster column are fan reconstructions made in 2026, not Committee products (see")],
 'Virtual Legacy': [(" This wiki gives each dated pool its own page. Each page gives its sources; where a legal date is not known the page says so.", ""),
  ("; no legal date for it was found.", "."),
  ("Duplicate cutouts and oversized layouts do not add cards.", "Duplicate cutouts and oversized layouts do not add cards. The combined list is also published as Virtual Master on the Players Committee card lists. Some of the cards were reused in the [[Virtual Modern]] sets, usually with updated frames and set icons.")],
 'Virtual Original': [("The cards are printable [[V-slips]] used with their underlying [[Decipher]] cards.", "The cards are printable [[V-slips]] used with their underlying [[Decipher]] cards. A slip that replaces the bottom half of a card gives new game text, stats and icons; the title, lore and art stay as printed. From [[Virtual Set 13: Remote Outpost|Virtual Set 13]] on, some slips cover the whole card and make a new card, and the caption names the Decipher card they cover."),
  (" They are indexed separately from the seventeen numbered releases above.", "")],
 'Skywalkers (expansion)': [("(CardGuide #34; this wiki #34 after [[Death Star II Light Side Starter Deck]] and [[Death Star II Dark Side Starter Deck]])", "(CardGuide #34)")],
 'Shadows of the Empire': [("This page is about Decipher's cancelled expansions. For", "For")],
 'First Anthology': [("On this wiki each is titled by its product, for example [[Boba Fett (First Anthology)]].", "An example of the earlier wording is [[Boba Fett (First Anthology)]].")],
 'Second Anthology': [("; on this wiki each is titled by its product, for example [[Mon Mothma (Second Anthology)]].", ", for example [[Mon Mothma (Second Anthology)]].")],
 'Reflections Gold': [("The wiki dates the playtest card articles 12–31 December 2001: the cards are from 2001, and the set would have followed [[Theed Palace]], released on 12 December 2001 ([[Talk:Reflections Gold#Playtest and remaster dates (#597)|dating note]]).", "The playtest cards are from 2001, and the set would have followed [[Theed Palace]], released on 12 December 2001.")],
 'Reflections IV (Virtual Block 6)': [(" but has no card page and is not in the [[Virtual Shields]] card list.", " but is not in the [[Virtual Shields]] card list.")],
 'Ziemowit Skwara': [(", sets dated 2017–2021 on this wiki.", ", released in 2017 and 2021.")],
 'Team USA': [(" This wiki uses '''Team USA''' as the encyclopedia label.", ""), (", dated 2022 on this wiki.", ", released in 2022.")],
 'Magazines': [("The parent catalog is [[Media]]. Physical inserts and posters are also listed on", "Physical inserts and posters are listed on")],
 'Inside the Industry (The Duelist 12)': [("The SWCCG item sits among other Decipher and licensed-game notices on the same page, and points to the", "The item points to the")],
 'Princess Leia Organa oversized insert': [("The insert is cataloged with other magazine premiums on [[Oversized and undersized cards]].\n\n", "")],
}
RX = {
 'Virtual Block 9': [(r"was released '''10 January 2014''' and legal immediately \(primary PC post\)\.(" + REF + r") The hub Date gives the range '''2013–2014''' \(Legacy Virtual Blocks era ending with the October 2014 V-Card reset\)\." + REF + r" Do not confuse with modern Virtual Set 9 \(2018\)\.", r"was released on 10 January 2014 and was legal immediately.\1")],
 'Virtual Set: Defensive Shields': [(r"Titles, numbers and sides follow the publisher sheet\. Slip images are cropped from page 2 at 300 DPI, and each card page transcribes its game text from the sheet\." + RS + r"\n\n", "")],
}


def magazine(title, t):
    t = re.sub(r"(?:\n\n| )The dated catalog is \[\[Magazines\]\]\.", lambda m: '', t)
    t = re.sub(r"Oldest first\. Type is article, review, decklist, insert, ad or mention\.\n\n", '', t)
    t = re.sub(r"The (?:SWCCG|Game News) item sits among other [^\n.]*?notices(?: on the same (?:page|Game News & Updates page))?\.\n\n", '', t)
    return t


def exact(title, t):
    for a, b in X.get(title, ()):
        if not (b and a in b and b in t):
            t = t.replace(a, b, 1)
    for a, b in RX.get(title, ()):
        t = re.sub(a, b, t, count=1, flags=re.S)
    return t


def transform(title, text):
    t = text
    if re.search(r'\{\{Card\s*[|\n}]', t):
        return text
    if _cat(t, 'Species') and (title == 'Species' or title.endswith('(species)')):
        t = species(title, t)
    elif _cat(t, 'Characteristics') and title != 'Species':
        t = characteristic(title, t)
    if _cat(t, 'Personas'):
        t = persona(title, t)
    if _cat(t, 'Formats'):
        t = formats(title, t)
    if _cat(t, 'Decipher sets', 'Current Virtual sets', 'Virtual Legacy sets', 'Virtual Original sets', 'Cancelled sets'):
        t = sets(title, t)
    if _cat(t, 'Magazines'):
        t = magazine(title, t)
    t = exact(title, t)
    if t == text:
        return text
    return _fix_refs(text, t)
