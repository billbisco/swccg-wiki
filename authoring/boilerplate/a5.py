"""a5: boilerplate cleanup on tournament and event pages, and on the leads of tournament report pages.
transform(title, text) -> text.  Pure, idempotent, no I/O."""
import re

REF = r'<ref\b[^>]*?/>|<ref\b[^>]*?>(?:(?!</ref>).)*?</ref>'
REFS = r'(?:\s?(?:' + REF + r'))*'

# --- sentences that only describe how the page was put together: cut -----------------
CUT_LINES = [
    # whole paragraph (one line, nothing else on it)
    r"Players' own reports from this event\.",
    r"Players these reports name who are not in the event's results above\.",
    r"These concept credits name this event\.",
    r"Published constructed lists \(every published pair, not Top 8 only\)\.",
    r"Published constructed lists as posted on the PC results page\.",
    r"Lists recovered in 2026 from DeckTech posts \(Internet Archive copies\) and Players Committee decklist forms\.",
    r"Standings as given in the PDF\.",
]
CUT_SENTENCES = [
    r"Results below come from players' tournament reports \(each row cites its report\)\.",
    r"Results below come from players' own DeckTech deck posts(?: and tournament reports)?\.",
    r"Each row cites the post(?: or report)? that gives it\.",
    r"A Dark or Light cell shows — until the deck page is linked\.",
    r"It is known from the decklists below, recovered from DeckTech posts and Players Committee forms\.",
    r"The event is known from players' DeckTech posts; they give no exact date\.",
    r"The event is known from a player's DeckTech post, which gives no date\.",
    r"Xerox sheets from the tournament-decklists PDF are listed below as those scans are transcribed\.",
    r"GEMP handles are from the organizer's participant lists and players' pages\.",
    r"Xerox Day 1 and Day 2 sheets from the tournament-decklists PDFs are listed below as those scans are transcribed\.",
    r"Xerox (?:Day 1, Day 2, and consolation )?sheets from the same event are listed below as those scans are transcribed\.",
    r"The PDF does not name a champion\.",
    r"Decks are the lists recovered in 2026 from DeckTech posts \(Internet Archive copies\) and Players Committee decklist forms; each deck page cites its own source\.",
    r"Decklists below were recovered from DeckTech posts and Players Committee forms\.",
    r"No (?:winner or )?standings were posted in the topics read\.",
    r"No results were posted in the event's forum topic\.",
    r"No standings were posted in the event's forum topic\.",
    r"No standings were posted in the Players Committee forum topics\.",
    r"The full standings were not posted in the topic as captured\.",
    r"The winner was not posted in the forum topic\.",
    r"Most rows come from the published constructed 60s in Decipher Deck Designs and other period sources that name a tournament; each event page cites its source\.",
    r"Rows linked as each list is transcribed\.",
    r"Some Day 2 lists carry open transcription questions \(hidden comments on each deck page\)\.",
    r"A Dark or Light cell shows — when that side's list was not posted\.",
    r"Where a source disagrees with the record(?: on the article)?, the (?:article|hub) keeps the record and (?:notes|records) the difference (?:here|in Discrepancies|under Discrepancies)\.",
    r"Results below come from (?:Andy McClure|Josh Paterniti|Dan Kurycki|Matt Lush)'s tournament report(?:, which lists the top eight)?\.",
]

# sentences kept in fewer / plainer words (refs after them stay where they are)
REWORD = [
    (r"GEMP handles not given in the posted standings are from the (\d{4}) participant list emailed by the organizer\.", r"GEMP handles missing from the posted standings are from the \1 participant list."),
    (r"(?m)^Published constructed lists as posted on the PC results page\.(?=<ref)", "Decks published by the Players Committee."),
    (r"Final [Ss]tandings as posted by the tournament director \(posted as (?:images|an image in the opening post)\), in posted order\.", "Final standings posted by the tournament director."),
    (r"Standings as posted by the tournament director(?:, in posted order)?\.", "Standings posted by the tournament director."),
    (r"Final standings as posted by the tournament director; tied players share a place\.", "Final standings posted by the tournament director. Tied players share a place."),
    (r"Winners as published \(newest first on that page\)\.", "Winners, newest event first."),
    (r"Day 1 lists as published \(order on the PC page\)\. Top 8 lists can differ from Day 1\.", "Day 1 decks; a player's Top 8 decks can differ."),
    (r"Round of 64 lists as published on the PC results page \(order on that page\)\. Top 8 lists can differ from the Round of 64 pair\.", "Round of 64 decks; a player's Top 8 decks can differ."),
    (r"Final Top 8( \(Day 3\))? order and decks as published\.", r"Final Top 8 order and decks\1."),
    (r"Final Top 8 order and ((?:Day 2 \(Top 8\)|Sunday \(Top 8\)|Top 8)) decks as published\.", r"Final Top 8 order and \1 decks."),
    (r"(\[\[[^\]]+\]\]) is the published (Match Play Champion|US National Champion|Texas Mini-Worlds winner|European Champion|winner)\.", r"\1 won."),
    (r"The wiki files it under (\[\[Premiere - Original VS\d+\]\]), from the newest virtual cards in the published lists(?:; a numbered cutoff for the event has not been confirmed)?\.", r"The newest virtual cards in the published lists are from the \1 pool."),
    (r"Star Wars CCG tournaments of (\d{4}) that this wiki has sourced, newest first\.", r"Star Wars CCG tournaments of \1, newest first."),
    (r"\(date not found; 2000 Regionals ran 1 June – 3 September and Death Star II became tournament-legal on 19 July 2000\)", "(2000 Regionals ran from 1 June to 3 September, and Death Star II became tournament-legal on 19 July 2000)"),
    (r"was a Star Wars CCG sealed deck held", "was a Star Wars CCG sealed deck event held"),
    (r"was played alongside the \[\[(DecipherCon 2000|RamapoCon III?|Pentecon XI)\]\]", r"was played alongside [[\1]]"),
]

# stores, conventions and halls that the lead put "in" instead of "at"
NOT_VENUE = {'Chatswood', 'Hutton', 'Littlehampton', 'Melbourne', 'Ottawa', 'Tucson', 'Vancouver'}
VENUE2 = {'AZ Gamer', 'Book Exchange', 'Collectormania', 'Cosmos (store)', 'Face the Music', 'Hines Ranch', 'Kards 4 You', 'Mayhem Collectibles', 'Ralphs comics', 'The Deep', "Triple J's",
          'Weber State College', 'Ramapo College', 'Wizards of the Coast Lakeside', 'All-American Collectibles', 'Arizona Gamer', 'Booster Pack Gaming', 'Broken Games', 'Pastimes', 'Tri County'}


def _at(title, t):
    def f(m):
        parts = m[2].split(', ')
        ok = parts[0] in VENUE2 or (len(parts) >= 3 and parts[2] and parts[0] not in NOT_VENUE and not re.search(r'\d', parts[0].replace('Hexacon 11', '').replace('Kards 4 You', '')))
        return m[1] + ('at ' if ok else 'in ') + m[2] + m[3]
    return re.sub(r"(^'''" + re.escape(title) + r"''' was a Star Wars CCG [^.\n<]*? held )in ([^\n<]*?)( (?:on \d|in (?:January|February|March|April|May|June|July|August|September|October|November|December) ))", f, t, count=1, flags=re.M)


# --- single pages: exact old -> new ---------------------------------------------------
SPECIFIC = {
 'European Championships': [
  (" Worlds hubs start at [[World Championships|Championships]].", " The World Championships are at [[World Championships]]."),
  (" Year pages list the field and decklists when this wiki has them.", ""),
  ("Years without a wiki article still belong on this list so later hubs can fill in. 2020–2021 are the two-year gap named in the 2022 wrap-up. Format is filled when this wiki has a sourced pool for that year (2025–2026 [[Open]]).", ""),
 ],
 'World Championships': [
  (" Each year has a hub page with the full results, the published decklists in finish order, side events and photographs; the facts in the table below are sourced on those hubs.", " Each year's page has the full results, the published decklists in finish order, side events and photographs."),
  ('A photo captioned with another event is the champion at that event; no photograph of the champion is on the wiki for the years marked "—".', 'A photo captioned with another event is the champion at that event.'),
 ],
 'List of SWCCG tournaments': [
  ("This is the chronological index of Star Wars CCG tournaments this wiki has sourced.", "This is a chronological list of Star Wars CCG tournaments."),
  (" The Event name is a wiki link when this wiki has a hub for that tournament.", ""),
  ("This table follows that desk: '''newest first''' within a year, then earlier years.", "This table is '''newest first''' within a year, then earlier years."),
  ("Decipher-era events whose date the source does not give.", "Decipher-era events with no known date."),
 ],
 '1996 Decipher World Championship': [
  ("Reitzel's Light on that transcription is 55 cards; this wiki uses the 60-card pair Reitzel later published from the decks he kept.", "Reitzel's Light on that transcription is 55 cards; the lists linked here are the 60-card pair Reitzel later published from the decks he kept."),
 ],
 '2024 World Championship': [
  ("Every published Day 1 pair. The source list puts the Top 8 first, in final order, and then everyone else alphabetically, so it is not the Day 1 standings; the wrap-up gives only the Top 8 records (above).", "Day 1 decks. The Top 8 come first, in final order, and then everyone else alphabetically; these are not the Day 1 standings."),
 ],
 '2026 World Championship': [("Day 1 standings and lists as published.", "Day 1 standings and decks.")],
 '2025 Ninth Annual GEMPC': [("As published (list order).", "In the order published.")],
 '2022 Jawa Cup': [("'''Winner listing on [[List of SWCCG tournaments]]:'''", "'''Winner:'''"), (" Previously, the secondary index on [[List of SWCCG tournaments]] listed [[Kevin Jaap]] as the tournament winner; that row has been corrected to [[Ryan Jellison]] and logged on [[Mysteries]].", "")],
 '2018 Online Championship Series': [("[[Justin Desai]] is the published winner. Constructed pair lists for the playoffs were not posted on the later wrap pages.", "[[Justin Desai]] won.")],
 '2017 Match Play Championship': [("The source does not give these players a Day 1 place.", "These players' Day 1 places were not published.")],
 '2017 U.S. National Championship': [("Places 1 to 8 are printed in the source. The names after those eight are not numbered there.", "Only places 1 to 8 are numbered in the published results.")],
 '2022 World Championship': [(" (The hub previously gave 13–16 October.)", "")],
 '2008 Texas Match Play Championship': [("The news post promised complete results later; they have not been found.<ref name=\"pc-sid85\" />\n\n", "")],
 '2001 Vancouver Open': [(' He also wrote a tournament report, "The Vancouver Open", which has not been found.', ' He also wrote a tournament report, "The Vancouver Open".')],
 '2003 Origins': [("[[Hayes Hunter]]; its result has not been found.", "[[Hayes Hunter]].")],
 '2026 Boston Winter Classic': [("Day 1 lists as published.", "Day 1 decks."), ("Day 2 finish as published.", "Day 2 finish.")],
 '2013 World Championship': [("The order of the other Day 3 players has not been found, so they are shown as 3–8.", "The order of the other Day 3 players is not known, so they are shown as 3–8.")],
 '2006 World Championship': [("but that list was not archived and is not on the wiki.", "but that list was not archived.")],
 'Tournaments': [("has its own hub with", "has its own page with"), ("Two Decipher-era hubs show", "Two Decipher-era pages show"), ("and this wiki's [[List of SWCCG tournaments]]", "and the [[List of SWCCG tournaments]]"), ("— Worlds hubs", "— every World Championship")],
 'Team USA': [(" This wiki uses '''Team USA''' as the encyclopedia label.", ""), ("dated 2022 on this wiki", "dated 2022")],
 '2016 World Championship': [("Players Committee deck list. The list does not give a finishing place.", "Players Committee deck list, without finishing places.")],
 '2014 Match Play Championship': [("The Holotable exports below are the published typed lists from that weekend.", "The Players Committee published the decklists as Holotable files.")],
 '2008 World Championship': [(" No results of these events have been found.", "")],
 '2007 World Championship': [(" No results have been found. A list of automatic bids", " A list of automatic bids"), (" A printable PDF of the schedule was also attached to that post; the file itself was not preserved, and the times and formats below are taken from the post.", "")],
 '2002 World Championship': [
  (" The quarterfinal and semifinal pairings and game results were not published in the sources found.", ""),
  (" No full Day 1 or Day 2 standings have been found; the Day 1 qualifiers are listed below.", " The Day 1 qualifiers are listed below."),
 ],
 '2003 World Championship': [(" The field size has not been found.", ""), ("The quarterfinal and semifinal pairings and game results have not been found. The 3rd/4th", "The 3rd/4th"), (" No side-event results have been found.", "")],
 '2004 World Championship': [("=== Day 3 bracket ===\n\nNot published in the sources found.\n\n", ""), (" The field size and the final places from 3rd down have not been found.", "")],
 '2005 World Championship': [(" A day-by-day schedule and the field size have not been found.", "")],
 '2000 Brisbane Grand Slam': [(" The post may simply name the wrong city, or Decipher may have listed an event held in Canberra under Brisbane. Until more evidence turns up, this wiki follows Decipher's list.", "")],
 '2000 Boston Grand Slam': [("It is the only Massachusetts Grand Slam of April 2000, so the report is filed under the Boston hub.", "It is the only Massachusetts Grand Slam of April 2000."), (" It is the only Massachusetts Grand Slam of April 2000, so the report is filed here; until there is more evidence the wiki keeps Decipher's name.", " It was the only Massachusetts Grand Slam of April 2000.")],
 '2000 Phoenix Grand Slam': [("The hub's Lewis list 'How To Cook A Chevin' gives", "Lewis's list above, 'How To Cook A Chevin', gives"), ("is filed on this hub, but his own report puts", "is listed above, but his own report puts")],
 '2004 Origins': [(" Earlier wiki text dated the event July 2004 from its DeckTech decklist.", "")],
 '2001 Australasian Continental Championship': [(" The date, city and venue are not given in the posts below.", "")],
 '2001 San Diego Comic-Con Open': [("The month comes from the players' DeckTech posts of 26–30 July 2001, which describe the event as just played; the exact days are not given.", "Players posted about the event on DeckTech on 26–30 July 2001, just after it ended.")],
 '2001 Denver World Qualifier': [("The event is known from Brian Hunter's DeckTech posts of 17 July 2001; they give no exact date.", "Brian Hunter posted about it on DeckTech on 17 July 2001.")],
 '2001 Origins Open': [("The players' DeckTech posts of 7 and 9 July 2001 describe the event as just played; they give no exact day.", "Players posted about the event on DeckTech on 7 and 9 July 2001, just after it ended."), (" The posts do not name the winner.", "")],
 '2001 Mirkwood Team Tournament': [("The event is known from a DeckTech post of 25 June 2001; the posts give no date, exact site or winner; a later post calls it", "A player posted about the event on DeckTech on 25 June 2001; a later post calls it")],
 '2001 Ontario Provincial Championship': [("The event is known from a player's DeckTech post, which dates it 12 May 2001. It was played before the", "It was played on 12 May 2001, before the")],
 '2001 Candace Hall Memorial': [("The event is known from a player's DeckTech post, which gives no date or city beyond the store, Broken Games. It was played before the", "It was played at the store Broken Games before the")],
 '2001 Meriden Tournament': [("The event is known only from a DeckTech post of 12 March 2001, which dates it to the weekend before. It was played under", "It was played on the weekend before 12 March 2001, under")],
 'RamapoCon III': [("The Star Wars CCG results below come from players' DeckTech posts of 12–26 June 2001. It was played", "Players posted about it on DeckTech on 12–26 June 2001. It was played")],
 '2001 New York State Championship': [("played the final; the report that records the event does not say who won.", "played the final.")],
 '2023 Skirmish for Sidious': [(" A unique champion is not recorded here.", "")],
 'Scarif League': [("; the wiki's [[Top 8 with Corran and Batmouse]] page names him as the podcast's Batmouse. The other winners are listed by Slack handle because the wiki has no sourced mapping to a real name.", " and is the Batmouse of the podcast [[Top 8 with Corran and Batmouse]]. The other winners are listed by Slack handle.")],
 'SWCCG event video archive': [(" Rows without an event link cover events that have no page on the wiki yet (the Match Play Championships before 2012) or recordings whose event is not identified.", "")],
 'SWCCG regions': [("A blank Flight Leader cell means the page named none. ", "")],
 '2022 Charlotte Casual Game Day': [("It is known from a report by Ardrra, who drove about three hours from Charleston, South Carolina to attend, and from replies to it.", "One player, Ardrra, drove about three hours from Charleston, South Carolina to attend."), (" The report does not name the store.", "")],
 '2007 California State Championship': [("The PDF on res.starwarsccg.org is cut off; only the sheets that could be recovered from it are published.", "The PDF is cut off, so some sheets are missing.")],
 'August 2003 Overland Park tournament': [("; it does not name a winner.", ".")],
 '2000 DecipherCon Death Star II Closed Environment': [("; which of the three sessions he played is not recorded.", "."), (", 4 games each; no source says whether all three were played", ", 4 games each")],
 '2000 Tennessee State Championship': [("and the hub lists Matt Crigger 2nd with no winner.", "and the results above list Matt Crigger 2nd with no winner.")],
 'February 2002 Littlehampton tournament': [("Chris Seymour's report (the hub's source) has", "Chris Seymour's report, followed above, has")],
 'May 2001 Orland Park tournament': [(" It is known from . \"Ulaire Fred\" .'s tournament report.", "")],
 'June 2001 Geneva tournament': [(" It is known from . \"Ulaire Fred\" .'s tournament report.", "")],
 '2006 Wisconsin State Championship': [("The full standings were not posted in the topic, so Schele's place is not known.", "")],
}

POSTED = "Players posted these lists on DeckTech as decks they played at the event; the posted list may differ slightly from the one played."
POSTED_NEW = "The players posted these lists on DeckTech; a posted list may differ slightly from the one played."

KNOWN = re.compile(r"(?P<sp> ?)It is known from (?:(?!known from|</?ref|\{\||\n)[^\n<]){1,90}?'s? (?:own )?tournament reports?\.(?P<refs>" + REFS + r")", re.S)

MONTHS = 'January|February|March|April|May|June|July|August|September|October|November|December'


def _is_card(t):
    return re.match(r'\s*\{\{Card\b', t) is not None


def _the(event):
    """article in running text: descriptive event names take 'the'"""
    e = re.sub(r'\s*\([^)]*\)$', '', event)
    if re.match(r'(?:%s) \d{4} .*(?:[Tt]ournament|DPC)' % MONTHS, e): return 'the '
    if re.match(r'\d{4} .*(?:Championships?|Regionals?|Open|Grand Slam|Pre-[Rr]elease|DPC|Sealed Deck|Cup|Qualifier|Memorial|Nationals?|[Tt]ournament|Event)$', e): return 'the '
    return ''


def _report_name(title, t):
    """name the report by its own title when the page title carries the same words (crude titles were replaced on purpose), else by the page title"""
    base = re.sub(r' \(tournament report\)$', '', title)
    rt = re.search(r"^\* '''Report title:''' ''(.+?)''\s*$", t, re.M)
    norm = lambda x: re.sub(r'[^a-z0-9]', '', x.lower())
    return rt.group(1) if rt and "''" not in rt.group(1) and '[' not in rt.group(1) and norm(rt.group(1)) in norm(base) else base


def _report_lead(title, t):
    if not title.endswith(' (tournament report)'): return t
    name = _report_name(title, t)
    b = re.match(r"'''" + re.escape(title) + r"''' is ", t, re.I)
    if not b: return t
    m = re.compile(r"the tournament report (?P<a>\[\[[^\]]+\]\]|(?:(?! posted on)[^\n\[<]){2,50}) posted on (?P<site>DeckTech) on "
                   r"(?P<d>\d{1,2} (?:" + MONTHS + r") \d{4}) about (?P<e>\[\[(?P<et>[^\]|]+)(?:\|(?P<el>[^\]]+))?\]\])\.").match(t, b.end())
    if not m: return "'''%s''' is " % name + t[b.end():]
    new = "'''%s''' is %s's tournament report on %s%s, posted on %s on %s." % (
        name, m['a'], _the(m['el'] or m['et']), m['e'], m['site'], m['d'])
    return new + t[m.end():]


def _known(t):
    """'It is known from X's tournament report.<ref>' -> the ref goes on the sentence before it"""
    def f(m):
        return m['refs'].strip()
    head, sep, rest = t.partition('\n==')
    head2 = KNOWN.sub(f, head)
    return head2 + sep + rest


def _concept(title, t):
    m = re.search(r"'''" + re.escape(title) + r"''' is a Star Wars CCG tournament\. (?P<cards>[^\n]*?) names? it in a concept credit\.(?P<r1>" + REFS + r")\s*"
                  r"The concept credit does not give the calendar date, the city, the tournament winner, or the standings\. (?P<myst>\{\{Mystery\|[^\n]*?\}\})", t, re.S)
    if not m: return t
    cards = m['cards']; one = None
    sec = re.search(r"^== Concept credits ==(.*?)(?=^==|\Z)", t, re.M | re.S)
    if sec and ' and ' not in re.sub(r'\[\[.*?\]\]', '', cards) and ', ' not in re.sub(r'\[\[.*?\]\]', '', cards):
        who = set(re.findall(r'"Original concept by (\[\[[^\]]+\]\]|[A-Z][^,"\[]+),', sec.group(1)))
        if len(who) == 1: one = who.pop()
    if one:
        s = "%s credits its original concept to %s at this event." % (cards, one)
    else:
        s = "%s %s original concept credits from this event." % (cards, 'carry' if re.search(r'\]\](?:,| and)|and ', cards) else 'carries')
    return t[:m.start()] + "'''%s''' was a Star Wars CCG tournament. %s%s %s" % (title, s, m['r1'], m['myst']) + t[m.end():]


def _scans(t):
    """'The deck sheets below are transcribed from the PC's scanned decklist PDF ([[:File:x]]).' -> 'Scanned deck sheets: [[:File:x]].'"""
    return re.sub(r"The deck sheets below are transcribed from the (?:Players Committee|PC)'s scanned decklist PDFs? \(((?:\[\[:File:[^\]]+\]\](?:, | and |, and )?)+)\)\.",
                  r"The decklists are from the Players Committee's scanned deck sheets (\1).", t)


def _drop_empty(t):
    """remove a Results / Decklists / Format / Photographs heading that this cleanup left with nothing under it"""
    return re.sub(r"^== (?:Results|Format|Photographs) ==[ \t]*\n+(?===[^=]|\[\[Category:)", '', t, flags=re.M)


def _hub(t):
    """'the hub' is the wiki's own word for the event page: in Discrepancies say 'the record above'"""
    def f(m):
        out = []
        for l in m[0].split('\n'):
            if l.startswith('*'):
                l = l.replace("the hub's source", "the source of the results above")
                l = l.replace("the Worlds hub and its deck page list", "the World Championship results and his deck page list")
                l = l.replace("The hub's own Grand Slam 2000 table", "the Grand Slam 2000 table").replace("the hub's own Grand Slam 2000 table", "the Grand Slam 2000 table")
                l = re.sub(r"\b([Tt])he hub's Format box and the List give", r"\1he Format box and the list of tournaments give", l)
                l = re.sub(r"\b([Tt])he hub's (only result row|result row|results table|combined score|format|12)\b",
                           lambda k: {'only result row': k[1] + 'he only result row above', 'result row': k[1] + 'he result row above', 'results table': k[1] + 'he results table above',
                                      'combined score': k[1] + 'he combined score above of', 'format': k[1] + 'he format above', '12': k[1] + 'he figure of 12 above'}[k[2]], l)
                l = l.replace("the Decipher Day 2 log on the hub gives", "the Decipher Day 2 log gives").replace("The deck pages linked from the hub", "The deck pages linked above")
                l = re.sub(r"(?<!on )(?<!from )\b([Tt])he hub(?!'s| page)\b", r"\1he record above", l)
            out.append(l)
        return '\n'.join(out)
    return re.sub(r"^=+ *Discrepancies.*?(?=^==[^=]|\Z)", f, t, flags=re.M | re.S)


def _winner(title, t):
    """an event lead that never says who won: add '[[X]] won.' from the page's own Results table.
    Only when there is one Results section with exactly one 1st place, and nothing on the page disputes the winner."""
    if '{{Mystery' in t or re.search(r'World Championships?$|Series|League|List of|[Tt]eam|2008 US West Nationals|DecipherCon 1999 Enhanced Sealed Deck', title): return t
    if '<ref' not in t and '\n== Sources ==' not in t: return t
    dis = re.search(r"^=+ *Discrepancies.*?(?=^==[^=]|\Z)", t, re.M | re.S)
    if dis and re.search(r'\b(?:winner|won|1st|first|champion)', dis[0], re.I): return t
    head, sep, rest = t.partition('\n==')
    res = re.search(r"^== Results ==\s*\n(.*?)(?=^==[^=]|\Z)", t, re.M | re.S)
    if not res or len(re.findall(r'^\| *1st\b', t, re.M)) != 1: return t
    w = re.search(r'^\| *1st *\|\| *\[\[([^\]|]+)(?:\|[^\]]+)?\]\]', res[1], re.M)
    if not w: return t
    body = re.sub(r'\{\|.*?\n\|\}', '', re.sub(REF, '', head, flags=re.S), flags=re.S)
    sur = w[1].split()[-1]
    if sur in body or re.search(r'\b(?:won|winner was|champion was|defeated|beat)\b', body): return t
    m = re.search(r"^(?:The )?'''[^\n]*\S$", head, re.M)
    if not m or '</ref>' not in m[0] and '<ref' in m[0] and '/>' not in m[0]: return t
    return head[:m.end()] + ' [[%s]] won.' % w[1] + head[m.end():] + sep + rest


def transform(title, text):
    if _is_card(text): return text
    if '[[Category:Tournament reports]]' in text or title.endswith('(tournament report)'):
        return _report_lead(title, text)
    if not re.search(r'\[\[Category:(?:Tournaments|Championships|Events|Retro League|World Championships)[\]|]', text): return text
    if re.search(r' (?:LS|DS)\b', title): return text
    t = text
    t = _concept(title, t)
    t = _known(t)
    t = _scans(t)
    t = t.replace(POSTED, POSTED_NEW)
    for a, b in SPECIFIC.get(title, ()):
        t = t.replace(a, b)
    for p, r in REWORD:
        t = re.sub(p, r, t)
    t = _at(title, t)
    t = _hub(t)
    t = _winner(title, t)
    for p in CUT_LINES:
        t = re.sub(r"^" + p + r"[ \t]*\n+", '', t, flags=re.M)
    for p in CUT_SENTENCES:
        t = re.sub(r"^" + p + r"[ \t]*\n+", '', t, flags=re.M)       # alone on its line
        t = re.sub(r"^" + p + r" (?=\S)", '', t, flags=re.M)          # opens a paragraph
        t = re.sub(r" " + p, '', t)                                   # inside / at the end
        t = re.sub(r"^" + p + r"(?=<ref)", '', t, flags=re.M)
    # "no results were posted" is an empty search, not a result
    t = re.sub(r"^No results were posted in the (?:Players Committee )?forum topic(?: as captured on \d+ \w+ \d{4})?\.[ \t]*(?:\n+|(?=\S))", '', t, flags=re.M)
    t = re.sub(r"^No photographs of this event have been found on the wiki\.[ \t]*\n+", '', t, flags=re.M)
    t = re.sub(r"^\* '''Site:''' —[ \t]*\n", '', t, flags=re.M)
    if t != text:
        t = _drop_empty(t)
        if '\n\n\n' not in text: t = re.sub(r'\n{3,}', '\n\n', t)
    return t
