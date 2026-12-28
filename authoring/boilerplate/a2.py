"""a2: Decipher-era card pages - cut wiki-method boilerplate from |notes=, |lead=, |image_note=, |extra_info=, hatnotes and the text after {{Card}}.
transform(title, text) -> text. Pure and idempotent. Refs, game text, lore, strategy, rulings, |sources=, |errata_history=, |version_label= are never touched."""
import re
FIELDS=('lead','notes','image_note','extra_info','hatnote')
D=r'\d{1,2} [A-Z][a-z]+ \d{4}'
R='\x01\\d+\x02'            # a masked ref
LITERAL=[
("The actual physical original scan matches the original game text above, which is retained unchanged. The official archive GIF is an updated digital text source matching the 1998 document state at [[Leia Seeker (Decipher Errata 1998)]]; it is not substituted for the first printed face. Both source assets and credits remain. The final Decipher Supplement, PDF page 5, clarifies","Decipher's own card-list image shows the later wording of [[Leia Seeker (Decipher Errata 1998)]], not the printed text. Decipher's final Glossary Supplement (PDF page 5) clarifies"),
("Original printed Limited wording is shown here: 2 Force to deploy and 1 Force to use. Corrected wording is documented at","The Limited card prints 2 Force to deploy and 1 Force to use. Corrected wording:"),
(" That is the earliest source found; the date the Players Committee first issued this change is not established.",""),
("The displayed HiRez project scan and the [https://i.ebayimg.com/images/g/IiMAAeSwMTNqt-Aq/s-l1600.webp photographed black-border specimen] show forfeit 3. The archived Decipher website image shows 5 and is retained in Sources as a website-image witness. The consulted sources do not establish a separate forfeit erratum.","The printed card has forfeit 3 ([https://i.ebayimg.com/images/g/IiMAAeSwMTNqt-Aq/s-l1600.webp photograph of a black-border card]). Decipher's website image shows 5."),
("The Players Committee gallery capture of 2 December 2007 shows the physical-original wording and layout, including “Deploy on Rendezvous Point, Hoth, Yavin 4, Alderaan or Sullust.” It is a physical-original source occurrence, not an additional PC image-version ordinal. Its exterior shadow/corner treatment and encoding differ; no pixel identity or first-publication date is inferred.","The Players Committee's card gallery still showed the original wording on 2 December 2007, including “Deploy on Rendezvous Point, Hoth, Yavin 4, Alderaan or Sullust.”"),
(" The first repository import may postdate the original issue of the change. The July 2023 Advanced Rulebook is a later source, not the earliest image evidence. Earlier actual 2017 Light text strip:"," 2017 Light Side text strip:"),
("(<code>Images-HT/starwars/JediPack-Dark/large/gravityshadow.gif</code>, SHA-1 29aee3bb7b91633c459be56869bc2d6aed3e72bb; [https://github.com","([https://github.com"),
(" It is a copy of this printing, not a separate version.",""),
(" It is a copy of this printing with no errata mark, not a separate version.",""),
(" The wiki file [[:File:Tat-L-greatshotkid-pc2007.gif]] (formerly misnamed Tatooine-L-greatshotkid-decipher-archive.gif) is the Players Committee's 2007 image of the PC errata wording (bronze disc at the bottom right), not a printed card."," [[:File:Tat-L-greatshotkid-pc2007.gif|A 2007 Players Committee image]] shows the later errata wording and carries a bronze disc at the bottom right."),
("The printed text is the one on Decipher's own scan ([[:File:Tat-L-greatshotkid-decipher-archive.jpg]]), shown on Decipher.com's card page from August 2001.","Decipher.com's card page showed [[:File:Tat-L-greatshotkid-decipher-archive.jpg|Decipher's own scan]] of the printed card from August 2001."),
("The image here is a flush crop of that archived file (350 × 490, corner pads bleached white).",""),
(" No new playable identifier is assigned.",""),
("\n* Printed attributes and wording follow this actual full image; set and rarity are inherited catalog data.",""),
("The image is Decipher's own entry, cut unchanged from page 32 of the Glossary; Decipher published this errata as text only. The Glossary prints a ruling under the entry","Decipher published this errata as text only. The Glossary prints a ruling under the entry"),
(", which is not game text and is not in the crop.",", which is not game text."),
(": read word for word off the card, with “''Executor''” in italics where the Glossary prints it upright, and no ruling sentence. That white-bordered card is its own version, so it is not the card shown here.",". It sets “''Executor''” in italics where the Glossary prints it upright, and has no ruling sentence."),
("\n* Game text set to the source's words exactly (Wiki vs source (wiki → Glossary): in an order of your choosing → ∅).",""),
(" Wiki game_text also appends a ruling ('This character suspends the \"cannot move\" restriction ... (See characteristics.)') that the card does not print.",""),
(" A ruling paragraph that follows the entry is not cropped.",""),
(" The only image of that card on the wiki is a photograph, so no black-bordered copy is made from it.",""),
("; the only image of that card on the wiki is a photograph, so no black-bordered copy is made from it.","."),
(" prints these words, but the wiki's scan of it could not be recoloured cleanly (the dark areas run into the border), so no recoloured card is shown yet."," also prints these words."),
(", so it is not shown here as a card with this text.","."),
("The Glossary Supplement (29 January 2002, p. 4) repeats the same text, so it is not a separate errata; the old page [[Houjix (Decipher Errata 1998)|Houjix (Errata 2)]] now redirects here.","The Glossary Supplement (29 January 2002, p. 4) repeats the same text."),
(" The old page [[Dagobah (Dark) (PC Errata 2018 E card)|Dagobah (Dark) (PC Errata 3)]] now redirects here.",""),
("; that copy is not a separate version.","."),(", pixel for pixel the same card (["," (["),
(" (23 Nov 2026: a turned copy is noted, not a separate version.)",""),
(" The image shown is the turned one.",""),
("The words and the mark did not change, so the turned copy is not a separate version . The turned copy is on the wiki as [[:File:DS2-D-deathstariicapacitors-PC-E2-2020-12-25.gif]].","The words and the mark did not change ([[:File:DS2-D-deathstariicapacitors-PC-E2-2020-12-25.gif|turned image]])."),
(" in commit <code>4e384bb</code> (“DSII Sectors”)",""),
("\n* The image shown is the Players Committee's high-resolution PNG of this card image (<code>Images-HT/starwars/ANewHope-Light/hires/commencerecharging.png</code>, holotable commit <code>68f360e</code>, [[:File:ANH-L-commencerecharging-holotable-2023-02-19.png]]); it is pixel for pixel the same picture as the card-size image of commit 9e3d992.",""),
(" Decipher's errata changed only the title, and the D-E1 card prints that title with the uniqueness dot (•Limited Resources), as Decipher's errata has it (checked, 23 November 2026).",""),
("\n* The card picture below it is a card made later with this errata: the Players Committee's D-E1 card of 4 April 2024 ([[Limited Resources (PC 2024 D-E1 card)]]).",""),
("The earlier Holotable image of this card (commit <code>022435b</code>, 8 July 2018) has no errata mark and prints Decipher's text, so it is not a separate errata version.","The earlier Holotable image of this card (8 July 2018) has no errata mark and prints Decipher's text."),
("; it is a fan re-set, not a Players Committee or Decipher publication, and is listed in the Versions navigator.","; it is a fan re-set, not a Players Committee or Decipher publication."),
("The card picture below it is that white-bordered Unlimited card, whose game text is word for word this errata, recoloured to a black border by swccg.com in 2026: the white border is black and the corners are grey; nothing else is changed. File:","The card picture is that Unlimited card, recoloured to a black border by swccg.com in 2026:"),
("Historical Holotable rendering showing armor = 3:","The older Holotable image shows armor = 3:"),
(" Physical Light band before: [["," Light Side text on the printed card: [["),("]]. Strip after: [[","]]; on the 2017 slip: [["),
("Note: the Players Committee's D-E1 card, which shows the permanent weapon icon and the printed words, is accepted as the play card.","The Players Committee's D-E1 card shows the permanent weapon icon and the printed words."),
("“wraith” was a transcription error, not a separately printed source state.","“wraith” is a transcription error."),
("Both are transcribed faithfully; normal rules associate ability3 with Force-Attuned.","Ability 3 normally means Force-Attuned."),("Printed Force-Sensitive label accompanies ability3.","The card prints a Force-Sensitive label beside ability 3."),
("Printed Unlimited wording is shown here.",""),
("\n* Repository author/committer records establish located source history, not the first public release day or image-creator identity.",""),
(" Set and rarity are inherited catalog information; Premium is the catalog name for the visible product icon.",""),
("Both printed titles and destiny values 0 and 7 follow these actual source faces. ",""),
(" No executable ID is assigned. Existing <code>111_6</code> remains on the physical article; the displayed erroneous formula is not claimed to be implemented in GEMP.",""),
(" No executable ID is assigned. Existing <code>111_6</code> remains on the physical article; the corrected digital image reproduces that card’s physical rules text."," It reproduces the physical card’s rules text."),
("This is a published digital rendition, not evidence of a physical printing.","This is a digital image only, not a physical printing."),
(" The rectangle (3,3,353,493) from each 367×506 archive file is RGBA-identical to the corresponding 350×490 repository source. Only outer padding differs; these are source occurrences of the same digital card design, not an extra card version.",""),
("The exact first located repository copies are dated July 8, 2018 (authored UTC).","The Holotable copies are dated 8 July 2018."),
(" An online image is not a printing, so the error is recorded as this note; no errata table has a column for it.",""),
("The exact first located corrected PNG source pair is dated August 26, 2022 (authored UTC). The existing public GIF files [[:File:TA-D-setyourcourseforalderaan.gif]] and [[:File:TA-D-theultimatepowerintheuniverse.gif]] use the same decoded RGBA pixels, with different encoded bytes; the original files remain unchanged.","The corrected images date from 26 August 2022: [[:File:TA-D-setyourcourseforalderaan.gif|0 side]], [[:File:TA-D-theultimatepowerintheuniverse.gif|7 side]]."),
(", with its TIFF/master provenance on [[:File:TA-D-theultimatepowerintheuniverse-hires.webp]]; both scans are also the High-Res Scan links. Their 2000 copyright line is not treated as a verified release day."," ([[:File:TA-D-theultimatepowerintheuniverse-hires.webp]])."),
("\n* Existing <code>111_6</code> is preserved. The incorrect digital image does not establish a new physical printing or an implemented historical blueprint. No executable identifier is assigned to that digital artifact.",""),
]
EXTRA=[
("The rulebook identifies the contrary formula as a digital-image error; it does not identify a different physical printing.","Decipher's digital image prints a different formula by mistake."),
("Published incorrect digital source:","Incorrect digital image:"),("Actual physical source:","Printed card:"),
("The paired digital front [[:File:TA-D-setyourcourseforalderaan-decipher-archive.gif]] is also preserved. The archive pair and first located 2018 Holotable pair share exactly the same decoded 350×490 card pixels after removing only the archive’s outer padding. The later corrected full digital pair [[:File:TA-D-setyourcourseforalderaan.gif]] and [[:File:TA-D-theultimatepowerintheuniverse.gif]] remains preserved separately; these files are not physical scans. Separate full digital-source articles:","The digital 0 side is [[:File:TA-D-setyourcourseforalderaan-decipher-archive.gif]]; the later corrected images are [[:File:TA-D-setyourcourseforalderaan.gif]] and [[:File:TA-D-theultimatepowerintheuniverse.gif]]. The digital images have their own articles:"),
("Exact native lower comparison — incorrect digital:","Lower part — incorrect digital image:"),("; physical print: [[","; printed card: [["),
("Exact native comparison — actual physical:","Lower part — printed card:"),("; this digital source: [[","; this digital image: [["),
(" Full paired source faces are shown above. The separate later corrected digital design is"," The later corrected digital image is"),
("Exact lower comparison — earlier digital:","Lower part — earlier digital image:"),("; this source: [[","; this image: [["),
("This full digital rendition restores the formula printed on physical copies and changes the art/frame rendering.","This image restores the formula printed on physical copies and has new art and frame."),
("Full design comparison:","Whole card:"),
(" This digital correction is not a new physical printing or proof of a newly implemented gameplay state.",""),
]
def in_scope(text):
    if not re.search(r'\{\{Card\s*[\n|]',text): return False
    m=re.search(r'^\|\s*era\s*=\s*(.*)$',text,re.M); e=m.group(1).strip() if m else ''
    m=re.search(r'^\|\s*set\s*=\s*(.*)$',text,re.M); s=m.group(1).strip() if m else ''
    return e.startswith('[[Decipher') or (not e and 'Virtual' not in s)
def parse(t):
    """[(name, prefix, body)...]; ''.join(prefix+body)==t"""
    a=re.search(r'\{\{Card\s*(?=[\n|])',t).start()
    m=re.compile(r'^\}\}',re.M).search(t,a)
    if m: e=m.start()
    else:
        depth=0;e=len(t)
        for k in re.finditer(r'\{\{|\}\}',t[a:]):
            depth+=1 if k.group()=='{{' else -1
            if depth==0: e=a+k.start(); break
    out=[('PRE','',t[:a])]
    ms=list(re.compile(r'\n\|([a-z_0-9]+)[ ]*=').finditer(t,a,e))
    out.append(('HEAD','',t[a:ms[0].start() if ms else e]))
    for i,k in enumerate(ms):
        out.append((k.group(1),k.group(0),t[k.end():ms[i+1].start() if i+1<len(ms) else e]))
    out.append(('TAIL',t[e:e+2],t[e+2:]))
    return out
def tidy(s):
    """clean up after sentence cuts: spaces, refs left alone in a bullet, empty bullets"""
    s=re.sub(r'(?<=\S)[ \t]{2,}(?=\S)',' ',s)
    s=re.sub(r'(?<=[.!?”)\]:]) +(?=\x01)','',s)
    s=re.sub(r'(?m)^(\*+|[:;]+) {2,}',r'\1 ',s)
    # bullet holding only refs -> join to the line before
    s=re.sub(r'\n\*+ *((?:'+R+r')+)[ .]*(?=\n|$)',r'\1',s)
    s=re.sub(r'\n\*+ *(?=\n|$)','',s)
    s=re.sub(r'^(\s*)\*+ *\n',r'\1',s)
    if re.fullmatch(r'\s*\*+\s*',s): s=''
    s=re.sub(r'(?m)^(\*+ *)((?:'+R+r')+) *([^\n\x01]*?[.!?])(?= [A-Z“\[]|$)',r'\1\3\2',s)
    s=re.sub(r'(?m)[ \t]+$','',s)
    return s

def intro(s,c):
    s=s.replace("A slip: a printed sheet of the whole card except its picture (both text strips and their icons) with the corrected game text, meant to be placed","A printable slip showing the whole card except its picture (both text strips and their icons) with the corrected game text, to be placed")
    s=re.sub(r"A slip: a printed strip showing the card type line and its corrected game text, meant to be",r"A printable slip showing the card type line and its corrected game text, to be",s)
    def slip(m):
        p,w=m.group(2) or '',m.group(3) or ''
        if 'corrected game text' in p and 'corrected game text' not in w: w=' with its corrected game text'+w
        return f'A printable slip showing {m.group(1)}{w}, to be placed over the original card.'
    s=re.sub(r"A slip: a printed strip showing (the [^(,.\n]*?)(?: \(((?:the |stat |type |card)[^)\n]*)\))?((?: (?:with|and) [^.\n]*?)?), meant to be placed over the original card\.",slip,s)
    s=re.sub(r"A printable slip showing ([^\n.]*?), to be placed over the original card\. Published by the Players Committee in its ''Decipher Errata'' sheet dated ("+D+r") \(the PDF was made on ("+D+r")\)\.",
             lambda m: f"A printable Players Committee slip ({m.group(3)}) showing {m.group(1)}, to be placed over the original card." if c['notes_sheet'] else f"A printable slip showing {m.group(1)}, to be placed over the original card. Published by the Players Committee in its ''Decipher Errata'' sheet of {m.group(3)} (text as of {m.group(2)}).",s)
    if c['notes_sheet']:
        s=re.sub(r"A printable slip showing ([^\n.]*?), to be placed over the original card\. Published by the Players Committee in its (?:'')?Decipher Errata(?:'')? sheet dated (1 January 2013|1 March 2017)\.",
             lambda m:f"A printable Players Committee slip ({'16 April 2013' if '2013' in m.group(2) else '31 May 2017'}) showing {m.group(1)}, to be placed over the original card.",s)
    if c['by2018']: s=s.replace("Holotable image set (8 July 2018)","Holotable image set (by 8 July 2018)")
    s=re.sub(r"A full card image with the corrected text set into the card and a small bronze disc (?:at|in|on)[^.\n]*? marking it as errata\.","A full card image with the corrected text and a small bronze disc that marks it as errata.",s)
    s=re.sub(r"The Players Committee showed it in its online card lists; the earliest saved copy is from ("+D+r")\.",r"The Players Committee showed it in its online card lists by \1.",s)
    s=re.sub(r"Disc images of other cards were saved from May 2013, so this image may be older(?: than its first saved copy)?\.","Other disc images date from May 2013, so this one may be older.",s)
    return s

def cap(s):
    """short label from a 'how this comparison picture was cut' sentence, or None"""
    o=s
    s=re.sub(r"^(?:The )?[Ll]ower part of the ([^(]*?) \(the area the slip covers, scaled to the slip's width\)",r"The \1",s)
    s=re.sub(r"\(lower part, scaled to the slip's width\) ","",s)
    s=re.sub(r"\(?scaled to the slip's width\)?,? ?","",s)
    s=re.sub(r"[Tt]he same area of (the|this) ",r"\1 ",s)
    s=re.sub(r"[Tt]he whole of (the|this) |[Tt]he whole (?=\S)",lambda m:(m.group(1) or 'the')+' ',s)
    s=re.sub(r",? (?:both|each)? ?(?:as )?cut from (?:the|their|its) sheets? at 300 dpi","",s)
    s=re.sub(r",? both scaled to 500 pixels wide|,? the second scaled to the size of the first","",s)
    s=re.sub(r"[;,] nothing else is (?:edited|changed)\.?$|; [^;.]*unedited\.?$","",s).strip(' ,;.')
    s=re.sub(r' {2,}',' ',s); s=re.sub(r' ,',',',s); s=s.replace(' card image',' card').replace(', and ',' and ')
    s=s[:1].upper()+s[1:]
    if re.search(r'scaled|dpi|pixel|edited|[\[\]|{}<>;:\x01.]|\bcut\b',s) or len(s)>110 or ' and ' not in s: return None
    return s

def changed(s,c):
    s=re.sub(r"(Compared with [^\n]{3,260}?): Same words as (?:the [^.\[\n]{3,40}|before)\.",r"\1: Same words.",s)
    s=re.sub(r" \((?:about )?\d{3,4} × \d{3,4} pixels\)","",s)
    s=re.sub(r"(?:,| at) \d{3,4} × \d{3,4} pixels(?=[,:. ])","",s)
    s=re.sub(r"The slip shows only the lower part of the card and adds ","The slip adds ",s)
    s=re.sub(r"This is a slip: (?:the lower part of the card|the whole card face except the art) set again with this text, with (a black strip below with)",r"The slip adds \1",s)
    for a,b in (("|Before and after]]","\n\nThe 2017 slip and the 2018 E card, the card turned a quarter turn to the slip's orientation and scaled to the slip's size; nothing else is edited."),("|Before and after]]","\n\nThe printed Premiere Limited card (strangewayes' 600 dpi scan, [[:File:Premiere-L-tatooinelarsmoisturefarm-hires.webp]], scaled to the slip's size) and the 2013 slip as cut from the sheet at 300 dpi; nothing else is edited.")):
        if b in s: s=s.replace(b,'').replace(a,"|The 2017 slip and the 2018 E card]]" if '2018 E' in b else "|The printed Premiere Limited card and the 2013 slip]]")
    s=s.replace("in place of “the bronze disc”","in place of the bronze disc")
    # picture credits: move a short label into the picture's own caption, drop the method line
    def pic(m):
        k=cap(m.group(3))
        if not k: return m.group(0)
        return f"{m.group(1)}|{k}]]{m.group(2)}"
    s=re.sub(r"(\[\[File:[^\]|\n]+\|none\|\d+px)\|Before and after\]\]((?:(?!\[\[File:)[\s\S])*?)\n\n?((?:The|Lower)[^\n]*?nothing else is (?:edited|changed)\.)(?=\n|$)",pic,s)
    return s

def notes(s,c):
    intro_,chg=c['intro'],c['changed']
    for a,b in LITERAL: s=s.replace(a,b)
    # slips
    s=re.sub(r"The image here is the slip cut unchanged from page [\d–-]+ of the sheet at 300 dpi; the June 2017 edition of the sheet prints the same slip\.","The June 2017 edition of the sheet prints the same slip.",s)
    s=re.sub(r"The image here is the slip cut unchanged from page [\d–-]+ of the sheet at 300 dpi\.","",s)
    s=re.sub(r"The Players Committee's (first|second|2013|2017) sheet of errata slips(?: for Decipher cards)?, (“Official text as of [^”]*”); its PDF was made on ("+D+r")(?: and was archived on "+D+r")?\.",r"From the Players Committee's \1 sheet of errata slips, \2 (PDF made \3).",s)
    if 'placed over the original card' in intro_: s=s.replace("Each slip is cut out and sleeved over the printed card.","")
    if '“E”' in chg:
        s=re.sub(r"The slip for [^\n\x01]*? prints? the title “[^”\n]*” and a white italic “E” in a black strip under the text box\.",lambda m:'' if re.search(r'(?:title|strip)[^.]*“[^”]*”|with a title',chg) else m.group(0),s)
        s=re.sub(r"The slip for [^\n\x01]*? has a white italic “E” in the black lower border and no title\.",'',s)
        if re.search(r'no title|no longer prints? (?:the|a) title|without (?:the|a) title|title is gone|(?:title|name)[^.]*(?:gone|dropped|removed)|only the white italic “E”',chg):
            s=re.sub(r"(?:Unlike the 2013 slips?, it|It) prints no title in the black strip\.","",s)
    if 'Compared with the printed card' in chg: s=s.replace("Unlike the 2013 slip, it prints no title","It prints no title")
    s=re.sub(r"The next edition of the sheet, (“Official text as of June 1, 2017”) \(PDF made ("+D+r"); (?:the copy on res\.starwarsccg\.org today|(\[\[Media:[^\]]*\]\]))\), prints the same slip(?: for [^\n\x01]*?)?(?: \((?:same words and layout; )?page [\d–-]+\))?(?:, so it is not a separate version)?\.",
             lambda m:f"The next edition of the sheet, {m.group(1)} (PDF made {m.group(2)}{'; '+m.group(3) if m.group(3) else ''}), prints the same slip.",s)
    s=re.sub(r"(The edition of 1 June 2017 \(made 22 September 2017\) prints this slip) unchanged\.",r"\1 again.",s)
    # E cards
    if c['full']:
        s=re.sub(r"Players Committee errata card image marked “E”(?: in the black lower border)?\. (?=It was in)","",s)
    s=re.sub(r"It was in the \[\[Holotable\]\] image set when the PC's GitHub repository was first committed, on 8 July 2018 \(that commit imported the existing images, so the image itself may be older\)",r"It was in the [[Holotable]] image set by 8 July 2018 and may be older",s)
    s=re.sub(r"It was in the Holotable image set when the PC's GitHub repository was first committed, on 8 July 2018 \(that commit imported the existing images, so the image itself may be older\)",r"It was in the Holotable image set by 8 July 2018 and may be older",s)
    # disc cards
    if c['full']:
        s=re.sub(r"Full card image the Players Committee served in its (?:starwarsccg\.org )?card lists, with a small round bronze disc [^.\n]*\. (?=The earliest archived)","",s)
        s=re.sub(r"Full card image the Players Committee served in its (?:starwarsccg\.org )?card lists, with a small round bronze disc [^.\n\x01]*\.","Shown in the Players Committee's starwarsccg.org card lists.",s)
    s=re.sub(r"The image here is (?:that|the earliest) archived file(?:, uploaded)?(?:,)? unchanged\.","",s)
    s=re.sub(r"The archived file carries no date of its own, so this version is dated by its earliest archived copy(?: and listed in that order; the image itself may be older)?\.","",s)
    if 'Other disc images date from May 2013' in intro_:
        s=re.sub(r"Disc images of other cards were archived from May 2013, so this (?:image|one) may be older(?: than its first archived copy)?\.","",s)
    s=re.sub(r"Disc images of other cards were archived from May 2013, so this (?:image|one) may be older(?: than its first archived copy)?\.","Other disc images date from May 2013, so this one may be older.",s)
    s=re.sub(r"the same file \(same SHA-1\)","the same file",s)
    if 'swccgpc.com' in intro_:
        s=re.sub(r"Full card image the Players Committee served in its swccgpc\.com card gallery, with [^\n\x01]*?(?:lower right corner(?: \(no E/D-E lettering\))?|no errata mark)\. (?=The earliest archived)","",s)
    s=re.sub(r" \((?:checked|read) (?:word for word|by eye)[^)\n]*\)","",s)
    s=re.sub(r"The Players Committee's sheet of errata slips for Decipher cards, (“Official text as of June 1, 2017”); its PDF was made on ("+D+r") and is the copy on res\.starwarsccg\.org today\.",r"From the Players Committee's sheet of errata slips, \1 (PDF made \2).",s)
    s=re.sub(r"From the Players Committee's sheet of errata slips for Decipher cards, (“Official text as of June 1, 2017”); its PDF was made on ("+D+r") and is the copy on res\.starwarsccg\.org today\.",r"From the Players Committee's sheet of errata slips, \1 (PDF made \2).",s)
    # D-E1 cards
    s=re.sub(r" ?The high-resolution PNG was committed first, in commit [^\n]*?(?:, UTC\)|in commit (?:<code>)?[0-9a-f]{7}(?:</code>)?(?: \(“[^”]*”\))?)\.","",s)
    s=re.sub(r" ?The card-size GIF shown here (?:was committed|followed)[^.\n\x01]*\.","",s)
    if c['full']:
        s=re.sub(r"Players Committee (?:errata )?card image marked “(?:D-)?E\d?” in the (?:black )?(?:lower|side) border, added to the","Added to the",s)
        s=re.sub(r"(?:Full card image (?:re-)?made by the Players Committee and|Players Committee (?:errata )?card(?: image)?|The Players Committee's re-made errata card of [^\n\x01]*?,) marked “(?:D-)?E\d?”(?: in the (?:black )?lower border)?\.","",s)
        s=re.sub(r"Card made by the Players Committee and marked “D-E1”; it replaced","It replaced",s)
        if 'Decipher published no errata text' in intro_: s=s.replace("Decipher published no errata text for this card; the words are the Players Committee's.","")
    m=re.search(r"Decipher's (?:[A-Z][a-z]+ \d{4} |\d{4} )?errata of [^\n\x01]*? \(\[\[([^\]\n]*)\]\](?:, published as text in [^\n\x01]*?)?\)?, (?:made|drawn) as a full card by the Players Committee and marked “D-E\d”\.",s)
    if m:
        s=s.replace(m.group(0),f"Decipher's errata ([[{m.group(1)}]]) made as a full card by the Players Committee.")
        s=re.sub(r"\n\* Same words as \[\["+re.escape(m.group(1))+r"\]\]\.(?=\n|$)","",s)
    s=re.sub(r"is the PC's current image of (?!this card)[^\n\x01]*?(?= in the \[\[Holotable\]\] image set\.|\.(?=\n|$|\x01| [A-Z]))","is the PC's current image of this card",s)
    s=re.sub(r"No earlier (?:version has (?:these|exactly these|these exact) words: this wording first appears here|(?:version|slip or card|card, slip or Decipher text|slip, card or Decipher text|Decipher or Players Committee text) has (?:exactly these|these exact) words)(?:; see “What changed on the image”)?\.","This wording first appears here.",s)
    # Decipher errata pages
    s=re.sub(r"The main image is (?:that|the 2001) (?:Glossary |Supplement )?entry(?:, cut unchanged from page \d+(?:; a .See \.\.\.. cross-reference follows \(not cropped\))?)?\.","",s)
    s=re.sub(r"\A([^\n]*?)(?<!\[)(?<!\|)errata as text([^\n]*?) Side-by-side faces: \[\[Errata\]\]\.",r"\1[[Errata|errata]] as text\2",s)
    s=re.sub(r"(No black-bordered card with .*? exists) yet\b",r"\1",s)
    def later(m):
        return '' if m.group(1) in c['play'] else m.group(0)
    s=re.sub(r"\n\* The card picture below (?:it|the Glossary entry) is a card made later with this text: the Players Committee's D-E1 card of "+D+r" \(\[\[([^\]\n]*)\]\]\); its game text is word for word [^\n\x01]*(?=\n|$)",later,s)
    s=re.sub(r"\n\* The card picture below it is Decipher's white-bordered \[\[([^\]\n]*)\]\] \([^)]*\), whose game text is word for word this errata, recoloured to a black border by swccg\.com in 2026:[^\n\x01]*(?=\n|$)",later,s)
    s=re.sub(r" The card picture below it is that Revised card, whose game text is word for word this errata[^\n\x01]*?, recoloured to a black border by swccg\.com in 2026:[^\n\x01]*?nothing else is changed\.(?: File: \[\[:File:[^\]]*\]\]\.)?",lambda m:'' if 'recoloured' in c['play'] else m.group(0),s)
    s=re.sub(r" (?:: same words and punctuation)(?=\.)","",s)
    s=re.sub(r"(?: ?|\n\* )The card (?:picture below (?:it|the Glossary entry)|shown under it) is (?:a card made later with this (?:text|errata)|black-bordered, like the original card the errata applies to): the Players Committee(?:'s)? (?:D-E\d card|card gallery image)(?: of|, known by|,) "+D+r"(?:,)? \(?\[\[([^\]\n]*)\]\](?:\)(?:; its [^\n\x01]*)?|, with Decipher's words)\.?(?=\n|$)",later,s)
    s=re.sub(r"That printing is its own version; the errata applies to the original black-bordered card\.","The errata applies to the original black-bordered card.",s)
    s=re.sub(r"(has a D-E mark|it has no D-E card|has a D-E mark|prints (?:exactly )?these words(?: and has a D-E mark)?) yet\b",r"\1",s)
    def also(m): return '' if f"[[{m.group(1)}]]" in intro_ and 'also printed these words' in intro_ else m.group(0)
    s=re.sub(r"(?:\n\* |(?<=\S) )Decipher also printed these words on (?:its white-bordered (?:reprint |Revised card,? )?|its black-bordered |its )?\[\[([^\]\n]*)\]\](?: \([A-Z0-9][^)\n]*\d{4}\))?(?:, (?:a month )?before the Glossary(?: PDF)?|, read word for word off the card image)?\.(?= [A-Z]|\n|$)",also,s)
    s=re.sub(r", read word for word off the card image\.",".",s)
    # printed faces
    s=re.sub(r"Decipher Glossary Version 2\.0 (?:Errata|errata)\. Side-by-side faces: \[\[Errata\]\]\.","Decipher's Glossary Version 2.0 has [[Errata|errata]] for this card.",s)
    s=re.sub(r"(Decipher Glossary Version 2\.0 )errata(: \[\[[^\]\n]*\]\]\.) Side-by-side faces: \[\[Errata\]\]\.",r"\1[[Errata|errata]]\2",s)
    s=re.sub(r"Original printed wording is shown here\. Later published wording: \[\[([^\]\n]*)\]\]\.",lambda m:'' if m.group(1) in c['hat'] else f"Later wording: [[{m.group(1)}]].",s)
    s=re.sub(r"Decipher\.com \w[\w' ]* cardlists archive face \(Wayback\)\. ?|Game text from printed archive GIF\. ?","",s)
    s=re.sub(r"PC rewrite: (\[\[[^\]\n]*\]\])\. Side-by-side: \[\[Errata#PC_Errata\|Errata — PC Errata\]\]\.",r"Players Committee [[Errata#PC_Errata|errata]]: \1.",s)
    s=re.sub(r" ?The third box beside ability \d is blank; no Force-sensitivity label is supplied\."," The card prints no Force-sensitivity label.",s)
    s=re.sub(r" ?Formal (?:characteristics|traits) follow the actual title/lore[^.\n\x01]*\.","",s)
    s=re.sub(r" ?Male (?:is explicitly printed in the uncovered lore|by the rule-derived default, not a printed gender word)\.","",s)
    s=re.sub(r"Landspeed 1 is the rule-derived Character default\.","Landspeed 1 is the default for characters.",s)
    s=re.sub(r"(?:^|\n)\*? *Actual physical source: \[\[:File:([^\]\n]*)\]\]\.(?=\n|$)",lambda m:'' if m.group(1).strip()==c['hires'] else m.group(0),s)
    # Japanese / foil / starter
    s=re.sub(r" ?Collector R-numbers are checklist references, not GEMP blueprint IDs\.","",s)
    s=re.sub(r"Complete Card List v4 lists checklist (R\d+) at rarity (\w+)\.",r"Its checklist number is \1, rarity \2.",s)
    s=re.sub(r"The Reflections( II| III)? checklist lists this foil as (R\d+) at rarity (\w+)\. \2 is a collecting-checklist reference\.",r"Its Reflections\1 checklist number is \2, rarity \3.",s)
    s=re.sub(r" Although it previewed [^\n\x01.]*, it is a [^\n\x01.]* card, so this wiki titles it by that product rather than \"Preview\"\.","",s)
    for a,b in LITERAL: s=s.replace(a,b)
    s=re.sub(r"Seen on the images: (?:the )?(\d{4} slip|slip)\b",r"The \1",s); s=s.replace("Seen on the images: ","")
    s=re.sub(r"\n\* Commit <code>[0-9a-f]{7}</code> \([^\n]*?\) saved the [^\n\x01]*? again; the picture is pixel for pixel the same, so it is not a separate version\.(?=\n|$)","",s)
    s=re.sub(r"\n\* The Players Committee re-saved this image in the \[\[Holotable\]\] set on [^\n\x01]*?pixel for pixel the same card, so it is not a separate version\.(?=\n|$)","",s)
    s=re.sub(r" ?The high-resolution PNG was committed first, in commit [^\n\x01]*?re-saved the GIF with the same picture\.","",s)
    s=re.sub(r" \(commits? <code>[0-9a-f]{7}</code>, ("+D+r")\)",r" (\1)",s); s=re.sub(r" \(commits? <code>[0-9a-f]{7}</code>(?: and <code>[0-9a-f]{7}</code>)?\)","",s)
    s=s.replace("from its first commit (<code>022435b</code>, 8 July 2018)","from 8 July 2018")
    s=re.sub(r" ?Side-by-side faces: \[\[Errata\]\]\.",lambda m:'' if re.search(r'\[\[Errata[|\]]',s.replace(m.group(0),'')+intro_) else (' ' if m.group(0)[0]==' ' else '')+'See [[Errata]].',s)
    s=re.sub(r"\.((?:"+R+r")+)\.",r".\1",s); s=re.sub(r"(?<![.])\.\.(?=\s|$)",".",s); s=re.sub(r"(\d{4})\.((?:"+R+r")*), and was",r"\1\2, and was",s)
    s=re.sub(r"^\s*The normalized remaster image was publicly available by ("+D+r")\.((?:"+R+r")*)\s*$",lambda m:'' if m.group(1) in c['remastered'] and c['ref_spare'](m.group(2)) else m.group(0),s)
    return s

def transform(title,text):
    if not in_scope(text): return text
    store=[]
    def mask(m): store.append(m.group(0)); return f'\x01{len(store)-1}\x02'
    t=re.sub(r'<ref[^>/]*/>|<ref[^>]*>[\s\S]*?</ref>',mask,text)
    P=parse(t); F={n:b for n,_,b in P}
    tail=F.get('TAIL',''); i=tail.find('== What changed'); 
    lead=F.get('lead',''); nt=F.get('notes','')
    def spare(refs):
        "every ref in refs is a bare reuse of a name used elsewhere on the page"
        for k in re.findall(r'\x01(\d+)\x02',refs):
            r=store[int(k)]
            if not r.endswith('/>') or sum(x==r or x.startswith(r[:-2].rstrip()+'>') for x in store)<2: return False
        return True
    c={'notes_sheet':bool(re.search(r"sheet of errata slips",nt)),'by2018':'on 8 July 2018 (that commit' in nt,
       'changed':tail[i:] if i>=0 else '','intro':'','play':F.get('play_image_label',''),'remastered':F.get('remastered',''),
       'hat':F.get('hatnote','')+F.get('PRE',''),'ref_spare':spare,'hires':F.get('hires_image','').strip(),'publication_id':F.get('publication_id','').strip()}
    head=tail[:i] if i>=0 else tail; rest=tail[i:] if i>=0 else ''
    nl=intro(lead,c); nh=intro(head,c); rest=changed(rest,c)
    # one "published this errata" sentence: the intro keeps it and takes the document link
    k=re.match(r"(\s*\* )Decipher published this (?:revised )?errata as text(?: only)?,? in the (\[\[Media:[^\]|\n]*\|(Glossary (?:Version 2\.0|Supplement))\]\]) \([^)\n]*\d{4}\)\. (?=The main image is|Printed face)",nt)
    q=k and re.compile(r"(Decipher's own (?:revised )?)errata( for this card, published as text(?: only)? in the )"+re.escape(k.group(3))+r"(?= \()")
    if k and q.search(nl if q.search(nl) else nh):
        f=lambda m:m.group(1)+'[[Errata|errata]]'+m.group(2)+k.group(2)
        if q.search(nl): nl=q.sub(f,nl,1)
        else: nh=q.sub(f,nh,1)
        nt=k.group(1)+nt[k.end():].replace(' Side-by-side faces: [[Errata]].','',1)
    k=re.match(r"\s*The normalized remaster image was publicly available by ("+D+r")\.\x01(\d+)\x02\s*$",nt)
    moved=None
    if k and k.group(1) in F.get('remastered',''):
        y=re.search(r'\x01(\d+)\x02',F['remastered']); d=store[int(k.group(2))]
        if y and store[int(y.group(1))].endswith('/>') and re.match(re.escape(store[int(y.group(1))][:-2].rstrip())+r'\s*>',d): moved=(y.group(0),k.group(2)); nt=''
    if i>=0 and nh.strip() and nh.strip() in nl: nh='\n'
    c['intro']=nl+nh; c['full']='full card image' in c['intro']
    out=[]
    for n,p,b in P:
        o=b
        if n=='lead': b=nl
        elif n=='TAIL': b=nh+rest
        elif n=='notes': b=notes(nt,c)
        elif n=='remastered' and moved: b=b.replace(moved[0],f'\x01{moved[1]}\x02',1)
        elif n=='extra_info' and c['publication_id']: b=b.replace(f"<tr><th>Publication ID</th><td><code>{c['publication_id']}</code></td></tr>",'')
        elif n=='extra_sections':
            for x,y in EXTRA: b=b.replace(x,y)
        elif n=='image_note': b=re.sub(r"No scan of this 2000 starter-deck printing is on the wiki\. The picture is the (\[\[[^\]\n]*\]\]) \(Decipher scan\); the starter-deck reprint differs from it at least in its copyright line \(© 2000\)\.",r"Picture: the \1. The starter-deck reprint has a © 2000 copyright line.",b)
        elif n in('PRE','hatnote'): b=hat(b)
        if b!=o:
            if n!='PRE': b=tidy(b)
            if not b.strip() and n not in('PRE','TAIL'):
                if o.endswith('\n'): out.append('\n')
                continue
            k=re.search(r'\s*$',o).group(0)
            b=b.rstrip()+k
        out.append(p+b)
    t=''.join(out)
    return re.sub('\x01(\\d+)\x02',lambda m:store[int(m.group(1))],t)

def hat(s):
    s=re.sub(r"Printed (?:unique )?(?:Decipher|Cloud City)(?: (?:Premiere|Cloud City|Jabba's Palace))? (?:face|text|wording|card)(?: \((?:archive face|Decipher\.com scan)\))?\. (?=\S)","",s)
    L=r"(\[\[[^\]\n]*\]\])"
    who=lambda w:"Decipher's" if w[0]=='D' else 'the Players Committee'
    s=re.sub(r"(?<=\{\{Hatnote\|)\[\[([^\]|\n]+)\|(Decipher|PC|Players Committee) Errata\]\](?: · \[\[([^\]|\n]+)\|(PC|Players Committee) Errata\]\])?\.(?=\}\})",
             lambda m:f"For {who(m.group(2))} errata, see [[{m.group(1)}]]."+(f" For the Players Committee errata, see [[{m.group(3)}]]." if m.group(3) else ''),s)
    G=r"(?: \((?:AR 2023 Appendix A|Glossary[^)\n]*)\))?"
    for q in (r"(?<=\{\{Hatnote\|)",r"(?<=\]\]\. )"):
        s=re.sub(q+r"(Current |Later )?(Decipher|PC) [Ee]rrata"+G+": "+L+r"\.",lambda m:f"For {who(m.group(2)) if m.group(2)[0]=='D' else 'the '+(m.group(1) or '').lower()+'Players Committee'} errata, see {m.group(3)}.",s)
    s=s.replace("Remastered Holotable face (same game text). Printed face: ","Remastered image with the same game text. Printed card: ")
    s=s.replace(" The Players Committee's errata slips and cards print that wording; they are listed under Versions.}}"," The Players Committee's errata slips and cards print that wording.}}")
    return s
