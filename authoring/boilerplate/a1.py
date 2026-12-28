"""a1: cut method boilerplate on Virtual Modern card pages (#1754). transform(title, text) -> text. Pure, idempotent."""
import re

# About 430 pages have a bullet opening "'''First published <date>''' as the high-resolution PNG ...; the card-size image
# cited next is a later copy of the same image (a version is dated by its first publication in any format; ALT-PNG,
# 13 Nov 2026). <what> <date><ref>". The method note sits between the bullet's first date and its ref. The brief says to
# leave openings byte-identical, so it stays unless this is set True (it then drops only that parenthesis).
CLEAN_OPENINGS = True

FIELDS = {'errata_history', 'notes', 'hatnote', 'image_note', 'extra_info', 'extra_sections', 'lead', 'retired',
          'publication_id', 'remastered', 'blanked', 'see_also', 'effective'}
MON = r'(?:January|February|March|April|May|June|July|August|September|October|November|December)'
DATE = rf'(?:\d{{1,2}} {MON} \d{{4}}|{MON} \d{{4}}|\d{{4}}-\d\d-\d\d(?:T[\d:]+Z)?)'
R = '\ue000\\d+\ue001'          # masked ref / comment / blockquote
Q = '\ue002\\d+\ue003'          # masked “quoted” text
L = r'\[\[[^\[\]\n]+\]\]'
U = r'\[https?://[^\]\n]*\]'
FILE = r'\[\[:File:[^\[\]\n]+\]\]'
PC = r'(?:the )?(?:Players Committee|PC)'
TE = r'\[\[Players Committee transcription errors(?:\|[^\]]*)?\]\]'
PAR = rf'\((?:[^()\n]|\([^()\n]*\))*\)'
S = r'(?<![^\s\ue001\ue003>)\]])'   # start of a sentence


def inslice(t):
    if '{{Card\n' not in t and '{{Card|' not in t:
        return False
    m = re.search(r'(?m)^\|era=(.*)$', t)
    e = m.group(1).strip() if m else ''
    if e:
        return e == '[[Virtual Modern]]'
    m = re.search(r'(?m)^\|set=(.*)$', t)
    s = m.group(1).strip() if m else ''
    return bool(re.fullmatch(r'Virtual Set (\d+|[A-Z])', s)) and 'Virtual Original' not in t


# --- (regex, replacement). Run in order on masked text. A plain cut ('') is refused when it would drop a date, link or
# address that is nowhere else on the page (see _cut).
CUTS = [
    # what counts as a version / how the page was made
    rf'\(ALT-PNG, 13 Nov 2026: [^()\n]*\)',
    r'Each version below is (?:a |quoted )[^\n]*?(?:bracketed names)',   # handled in REWORDS (legend); placeholder never cuts
    r'A flip objective is one card with two sides; each version below is[^.\n]*\.',
    r'Each version is the Players Committee\'s own card image, quoted in full with its upload date; the image on each page is that version\'s image as published \(unchanged\)\.',
    r'The PC card data \(swccg-card-json\) is cited as dating evidence only\.',
    rf'Dates are the upload dates in the PC\'s image repository(?: or the build dates of the errata-sheet PDFs)?(?: {PAR})?\.',
    rf'Each version below is (?:(?!bracketed names)(?:{L}|{PAR}|[^.()\n]|\.(?=\S)))*\.',
    rf'(?:Card images that changed|Every (?:published|visibly|visible|publication|image|printing))(?:{L}|{PAR}|[^.()\n]|\.(?=\S))*?(?:version|versions)(?:{L}|{PAR}|[^.()\n])*\.',
    rf'A (?:same-words|re-hosted)(?:{L}|{PAR}|[^.()\n])*\.',
    rf'A slip on a Players Committee release sheet and the PC card image are separate publications(?:{L}|{PAR}|[^.()\n])*\.',
    rf'Under the slip-and-composite rule(?:{L}|{PAR}|[^.()\n])*\.',
    r'A visible change(?: on the card)?, so (?:it is )?(?:its own|a) version ?\.',
    rf'A version(?: because[^.\n]*| {PAR})?\.',
    rf'Listed as its own version(?: {PAR})?\.',
    rf'It is a version of its own because(?:{L}|{PAR}|[^.()\n])*\.',
    rf'A separate Players Committee publication, so its own version(?: {PAR})?\.',
    # what the page's picture is
    rf'The image is the Players Committee high-resolution card image of this version(?: \({FILE}\))?; no card-size GIF[^\n]*?ALT-PNG, 13 Nov 2026\)\.',
    rf'The images? (?:here )?(?:is|are) (?:the )?(?:current )?(?:{PC} )?(?:\w+[- ]?\w* )?(?:card images?|printings?|slip)(?:{L}|{PAR}|[^.()\n]|\.(?=\S))*\.',
]
REWORDS = [
    (r'original printing printed text of', 'original printed text of'),
    (r'original printing release of', 'original printing of'),
    (r'(\(version \d+ of \d+), in date order\)', r'\1)'),
    (rf'(\(version \d+ of \d+\)) of the Virtual Modern (?:Alternate Image \(ALT\) )?(?:card|flip objective)\b', r'\1'),
    (r'It is not the current (?:version|text)[.;] [Tt]he current', 'The current'),
    (r'It is not the current (?:version|text); it was', 'It was'),
    # legend
    (rf'Each version below is quoted (?:in full )?with its dated source(?:, in date order)?; bracketed names such as (\[[^\]]*\]) stand for icons printed on the cards, (?:and )?▲ is the (?:card\'s )?icon for ({Q})(?: and ▼ the icon for ({Q}))?\.',
     lambda m: f'Bracketed names such as {m[1]} are printed icons; ▲ is the icon for {m[2]}' + (f' and ▼ the icon for {m[3]}' if m[3] else '') + '.'),
    # high-resolution-only images
    (r'The earliest published image of this card: it was only ever committed as a high-resolution PNG, so version lists built from the card-size images missed it \(ALT-PNG, 13 Nov 2026\)\.',
     'This is the earliest published image of the card, uploaded only as a high-resolution PNG.'),
    (rf'This image was first published on ({DATE}) as the high-resolution PNG (<code>[^<\n]*</code>) \((?:{U})(?: \(Preserved copy: {U}\))?\); the card-size GIF uploaded ({DATE}) \(({U}(?: \(Preserved copy: {U}\))?), earlier listed as its own version, [^()\n]*?\) is a later copy of the same image in another format, so it is not a new version {PAR}\.',
     lambda m: f'The card-size GIF of the same image was uploaded {m[3]} ({m[4]}).'),
    # first repository commit
    (r'\(earliest copy found: the first commit of the repository; the card was printed earlier and no earlier image of it was found\)',
     "(the first commit of the PC's image repository; the card was printed earlier)"),
    (r'\(earliest copy found: the first commit of the repository\)', "(the first commit of the PC's image repository)"),
    # errata marks
    (rf'prints no errata mark, but this is errata (\d+) in release order; the mark is recorded as printed and listed as a ({TE}) ?\.', r'prints no errata mark, although this is errata \1 in release order (a \2).'),
    (rf'prints (no errata mark|{Q}) but is errata (\d+) in release order; recorded as printed and listed as a ({TE}) ?\.', r'prints \1, although this is errata \2 in release order (a \3).'),
    (rf'Listed with the ({TE}) \(marks that do not match the version\)\.', r'This is one of the \1.'),
    (rf'so the missing mark is listed as a ({TE})', r'so the missing mark is a \1'),
    (r' \(number versions by release order and record the printed mark\)', ''),
    # what changed
    (r'the words of the game text are the same as the previous image', 'the game text is unchanged'),
    (r'No change to the game text words\. Visible changes on the image only: the PC re-rendered the (Virtual Set \w+) card images \(the side credit and copyright lines and the typesetting of the game text changed; on some cards icons or the set-icon position also changed\); the game text words are the same\.',
     r'The game text is unchanged. The PC re-rendered the \1 card images: the side credit and copyright lines and the typesetting of the game text changed; on some cards icons or the set-icon position also changed.'),
    (r' ?\(crops of the two published images(?:, (?:pixels unchanged|unchanged pixels))?\)', ''),
    (rf'\(crops cut unchanged from the two published card images: before = ({L}), after = this page\)', r'(before: \1)'),
    (r'(Before \(left\) and after \(right\)): cropped from the published images\.', r'\1.'),
    # Set 8 / Set 9 slip and full-face histories
    (r'(Four|Five|Three) documented image layouts are listed in supported source order\. Repository dates identify preserved full-face copies; the archive capture and printed edition identify partial-sheet occurrences\. Exact first publication days of the partials remain unknown\.',
     r'\1 image layouts were published. The first publication days of the partial slips are not known.'),
    (r'Documented image layouts follow supported source order\. Repository timestamps identify preserved full-face copies; archive capture and printed edition identify partial occurrences\. Unknown first publication days are not assigned\.',
     'The first publication days of the partial slips are not known.'),
    (r'(?:The full-face state|This state) retains the supported (<code>\d+_\d+</code>) mapping\.', r'Its GEMP ID is \1.'),
    (r'both have identical RGB pixels and (\d+×\d+) dimensions\.', r'the two images are identical (\1 pixels).'),
    (r'their complete RGB pixels and dimensions are identical\.', 'the two images are identical.'),
    (r'; these are real layout changes rather than JPEG encoding noise', ''),
    (r' ?The two sheet occurrences are distinct published layouts, not merely different encodings\.', ''),
    (r'All (four|three|five) show the same game-text words\.', r'All \1 have the same game text.'),
    (r'The absent marks on the (\w+) later image ordinals are recorded in (\[\[Players Committee transcription errors\]\])\.', r'The missing marks on the \1 later versions are listed among the \2.'),
    (r'(?:The actual|Actual) (?:printed )?marks are recorded separately from image(?:-version)? ordinals in (\[\[Players Committee transcription errors\]\])\.', r'See also \1.'),
    (r'sheet edition; prints', 'sheet edition; prints'),
    (rf'({MON} \d{{4}})sheet edition', r'\1 sheet edition'),
    (r'\bThe set(\d+)badge\b', r'The set \1 badge'),
]
CURRENT = [r'It is the current (?:full-face )?image(?: \(the same file as the wiki\'s existing image\))?\.',
           r'This is the current text\.', r'It is the current text\.']
_C = [re.compile(S + '(?:' + p + ')') for p in CUTS if not p.endswith('(?:bracketed names)')]
_RW = [(re.compile(p), r) for p, r in REWORDS]
# Second batch: shorter families and one-page variants.
MORE = [
    (r'\(earliest copy found: the first commit of the repository; the card was printed earlier(, in Virtual Set 0,)? and no earlier copy of its text was found\)',
     lambda m: "(the first commit of the PC's image repository; the card was printed earlier" + (m[1] or '').rstrip(',') + ')'),
    (r" ?\((?:the )?same file as the wiki's existing image[^()\n]*\)", ''),
    (r' ?\(checked (?:\d+ )?\w+ 2026\)', ''),
    # the same picture stored twice
    (rf'This image was first published on ({DATE}) as the high-resolution PNG <code>[^<\n]*</code> \([^\n]*?; the (?:later )?card-size GIF uploaded ({DATE}) \(({U})({R})?, earlier listed as its own version, [^()\n]*?\) is a later copy of the same image in another format, so it is not a new version {PAR}\.',
     lambda m: f'The card-size GIF of the same image was uploaded {m[2]} ({m[3]}).' + ''.join(dict.fromkeys(_REF.findall(m[0])))),
    (r'(?<=the same image), with the same corners, border, credit line, picture, words and mark; only the size and file format differ', '; only the size and file format differ'),
    (r',? so (?:it is|they are|the two are|the two images are|its|the GIF copy is) (?:not a (?:separate|new) version|a later copy of the same image in another format, not a new version|one version(?:, not a new one)?|the same publication, not a separate version)(?: \((?:an image that only|a later copy|a version is)[^()\n]*\))?', ''),
    (r'; that copy is not a separate version(?=[.;])', ''),
    (r', not a separate version(?=[.);])', ''),
    (r', so (?:it is a version|its own version(?: \(every visible (?:image )?change[^()\n]*\))?)(?=[.);])', ''),
    (r'; (?:no text change, so )?not counted as a separate version here(?=\))', ''),
    (r', earlier listed as its own version, PC-E\d+(?=\))', ''),
    (r' ?A separate Players Committee publication, so its own version ?(?:\([^()\n]*\))? ?\.', ''),
    (r' ?(?:A visible change, so it is a version|A visibly different publication, so a version|A visible change, so its own version|A typo image is its own version|A re-made image with a new credit line is its own version) ?(?:\([^()\n]*\))? ?\.', ''),
    (r' ?(?:A visible change|A separate Players Committee publication)\.(?=\s)', ''),
    (r'; an image relabelled [^;()\n]*? is an errata of the AI image(?:, 12 Nov 2026)?', ''),
    (r' \(an errata-sheet slip is its own version, separate from the (?:PC )?card images? of the same errata(?:; 12 Nov(?:ember)? 2026)?\)', ''),
    (r'(?<=\()an errata-sheet slip is its own version, separate from the (?:PC )?card images? of the same errata; ', ''),
    (r'; an errata-sheet slip is its own version, separate from the (?:PC )?card images? of the same errata(?=[;)])', ''),
    (r'[;,] checked (?:\d+ )?\w+ 2026(?=\))', ''),
    # errata marks
    (rf'; (?:the mark is )?(?:recorded as printed and )?listed as a ({TE}) ?(?=[.)])', r' (a \1)'),
    (rf'(?:The printed mark is recorded|Recorded|The mark is recorded) as printed and listed as a ({TE}) ?\.', r'This is a \1.'),
    (rf'(?:The difference|This mismatch) is recorded as a ({TE})(?=[.;])', r'This is a \1'),
    (rf'(?:This mismatch is listed|Their mismatch is recorded) at ({TE})\.', r'See also \1.'),
    (rf'(?:The image-version ordinal and (?:absent|actual) printed marks?|The image ordinals and actual printed marks) (?:is|are) recorded (?:separately )?in ({TE})\.', r'See also \1.'),
    (r' ?\((?:12 November 2026: )?number versions by release order and record the printed mark\)', ''),
    (r'The wiki numbers versions by release order and records the printed mark\. ?', ''),
    (rf'Listed on ({TE})\.', r'See also \1.'),
    (r'; the printed face is retained unchanged(?=\.)', ''),
    (r'(prints [^,.;\n]{1,30}), whereas the image-version code is (PC-E\d+)\.', r'\1, although this is \2.'),
    (r"'''Errata-mark discrepancy:''' this source is unnumbered; its documented image-version code is (PC-E\d+)\.", r"'''Errata mark:''' this printing carries no errata number, although it is \1."),
    (r' ?The ▲ take-into-hand symbol is transcribed literally\.', ''),
    (r' No printed number is added\.', ''),
    (r'(?<=[ (])the words are unchanged; the game text is unchanged', 'the game text is unchanged'),
    (r'This page records the original card image at', 'This is the original card image at'),
    (r'Any values absent from this slip are explicitly inherited from the identified full face; caption-dot loss does not demonstrate a gameplay uniqueness change\.', 'Values that are not printed on the slip are taken from the full card.'),
    (rf'(?:metadata )?follow the full-face source and underlying ({L}); they are not printed on this partial\.', r'are taken from the full card and the underlying \1; they are not printed on the slip.'),
    (rf'is taken from the full-face source and underlying ({L}); it is not printed on this partial\.', r'is taken from the full card and the underlying \1; it is not printed on the slip.'),
    (r' ?(?:The PDF caption|The sheet label|The sheet caption) identifies the card\.', ''),
    (r'; (?:its|the) documented image-version code is (PC-E\d+)\.', r', although this is \1.'),
    (r"(?<=:''' )(?:the|this) source prints", 'the card prints'),
    (r'(?<=; )the source prints no errata mark', 'it prints no errata mark'),
    # Set 7 and similar histories
    (r'This is documented image version (PC-E\d+)', r'This is errata version \1'),
    (r'This is the original retained full face \(version', 'This is the original printing (version'),
    (r'Four source-verified Modern designs are documented in source order\. This is Errata (\d) in that documented sequence\.', r'This is errata version PC-E\1; there are four Virtual Modern designs.'),
    (r'Four source-verified Modern designs are documented in source order\.', 'There are four Virtual Modern designs.'),
    (rf'[Tt]he supported current (full face|main image|full-face image) is ({L}) \((<code>\d+_\d+</code>)\)', lambda m: f'The current {m[1]} is {m[2]} (GEMP ID {m[3]})'),
    (rf'[Tt]he current (full face|full-face image) and supported (<code>\d+_\d+</code>) (?:is|are) on ({L})', r'The current \1 is \3 (GEMP ID \2)'),
    (rf'the separate current ALT image remains ({L}) \((<code>\d+_\d+</code>)\)', r'the current ALT image is \1 (GEMP ID \2)'),
    (r'\bSupported current full face:', 'Current full face:'),
    (r'\bCurrent full face and supported card ID:', 'Current full face:'),
    (r'\bCurrent published partial and supported ID:', 'Current published partial slip:'),
    (r'This documented design belongs to the Palace Raider Modern family\. ', ''),
    (r'(?:Capture dates establish known-by evidence; repository-copy and printed-edition dates do not establish a first publication day|Archive captures establish known-by bounds; neither PDF build metadata nor repository-copy times establish a first-publication day)\.', 'The first publication days are not known.'),
    (r'(?:Capture and repository dates identify source observations; they do not|Capture dates and repository dates do not) establish the first publication day of the older (?:images|faces)(?=[.;])', 'The first publication day of the older images is not known'),
    (r'The source observations establish the documented sequence:', 'The known order is'),
    (r' ?The partial layouts are separate published images even when the game words match a full face\.', ''),
    (r' ?No additional state is assigned to the pixel-identical ?2017 copy\.', ''),
    (r'(?<=\. )Actual source:', 'Image:'),
    (r'Game text \(pilot shorthand transcribed\):', 'Game text:'),
    (r' Both comparison files retain source pixels\.', ''),
    (r'This is the third documented (?:Modern )?image \(Errata (\d)\);', r'This is the third image (Errata \1);'),
    (r'This is documented (?:Modern )?image (\d) \(Errata (\d)\);', r'This is image \1 (Errata \2);'),
    (r' ?No gameplay conclusion is inferred from this typography change\.', ''),
    (r'\bThe earlier two source faces print\b', 'The two earlier printings have'),
    (r'(Four|Five|Three) documented image layouts are retained below\. Copy timestamps establish preserved full faces; the archive capture and printed month edition establish the partial-source occurrences\. They do not establish unknown original publication days\.',
     r'\1 image layouts were published. The first publication days are not known.'),
    (r'Documented image occurrences follow the preserved sources, not an invented first-publication day\.', 'The first publication days are not known.'),
    (r'Documented image occurrences follow the preserved sources below\. Repository timestamps identify copies, the archive capture supplies a known-by bound, and the December 2022 sheet gives a month edition\. None independently establishes an unknown first-publication day\. The relative first-publication days of the December full face and partial are not established\.',
     'The first publication days are not known, and neither is the order of the December 2022 full face and partial slip.'),
    (r'The numbering inserts the documented older partial before the July full-face copy and preserves the existing ordering of the two full faces\. The December partial is catalogued alongside its corresponding full face; the unknown first days within that month are not claimed\. ?', ''),
    (r'; exact (?:complete )?decoded RGB(?: pixels/dimensions| and dimensions) match the (?:selected|current)[^.;\n]*(?=\.)', ''),
    (r'; supported (<code>\d+_\d+</code>) remains with this full face', r'; its GEMP ID is \1'),
    (r'(?:It|This) retains the supported (<code>\d+_\d+</code>) mapping\.', r'Its GEMP ID is \1.'),
    (r' ?The source-only comparison below preserves the actual words and icon groups\.', ''),
    (r', shown without changing their source pixels', ''),
    (r', rotated losslessly for landscape reading', ', turned to landscape'),
    (r'(pixel-identical [^\n]*?\.) Both images have identical complete RGB pixels and dimensions\.', r'\1'),
    (r'the complete RGB pixels and dimensions match the later GIF copy', 'the image is identical to the later GIF copy'),
    (r'Before/after published source faces:', 'Before and after:'),
    (r"'''Printed lore across the retained faces:'''", "'''Printed lore:'''"),
    (r'The later retained main/ALT faces', 'The later main and ALT faces'),
    (rf' ?The selected image on this page prints {Q}(?: ?\.)?', ''),
    # comparison pictures
    (r' \(crops of the two published images(?:, pixels unchanged)?; ', ' ('),
    (r'(?:;|\.)? ?Same area \(x [^()\n]*\) cropped from each published image(?: <code>[^<\n]*</code>)?(?:, (?:both|each) reduced to \d+%)?(?=[;.\]])', ''),
    (r'[;.]? ?pixels unchanged(?=\.?\]\]|[;.])', ''),
    (r' \(crops of the lower part of the two published PC card images(?:, pixels unchanged)?\)', ' (lower part of the card)'),
    (r' \(crops of (?:the )?(?:two )?(?:published|repository) (?:PC )?(?:card )?(?:images|printings)(?:, pixels unchanged)?\)', ''),
    (r', cut unchanged from (?=page)', ', from '),
    (r' ?\(rendered at \d+ dpi\)', ''),
    (r'(\|After: PC-E\d+), this page(?= \()', r'\1'),
    # notes
    (r'(?:(?<=in effect a ban\))|(?<=for play)); it is not a new version\.', '.'),
    (r'; no invented printed deploy 0 is assigned(?=\.)', ''),
    (r'(?m)^\* The display rotates the source only; original composed/original-mask source images remain available above\. No hidden art-edge copyright is transcribed\.$\n?', ''),
    (r'(Destiny 0|Base landspeed 1) is (?:a )?rule-derived(?: character default)?, not (?:a )?printed(?: numerical stat| on (?:this|the) slip)\.', r'\1 comes from the rules; it is not printed on the slip.'),
    (r' ?(?:No upper face or artwork is reconstructed|Nothing is reconstructed|No additional game rule is inferred)\.', ''),
    (rf'The \[\[(:File:[^\[\]\n|]*)\|attributed strangewayes print-ready rendition\]\] is retained as a comparison\. The official face prints host caption ({Q}); the attributed fan rendition omits it\. The official face prints a left-edge image credit that is omitted in the fan rendition\.',
     r'There is also a [[\1|print-ready fan rendition by strangewayes]]. The official card prints the caption \2 and an image credit on its left edge; the fan rendition omits both.'),
    (rf'The \[\[(:File:[^\[\]\n|]*)\|attributed strangewayes print-ready rendition\]\] is retained as a comparison\.', r'There is also a [[\1|print-ready fan rendition by strangewayes]].'),
    (r'It is a different rendition, not an exact high-resolution scan of \[\[:File:[^\[\]\n]*\]\] or an additional Players Committee publication\.', 'It is not a Players Committee publication.'),
    (r'(?<=\.) (?:Other published|Published) layouts are listed under Versions\.', ''),
    (r'its PDF build timestamp does not establish publication\. The exact first paper-publication day and its ordering against the March full-face copy are not established by those facts; the existing 2021 article labels are retained here\.',
     'the day that slip was first published, and whether it came before the March full-face copy, are not known.'),
    (r' ?This earlier published state is retained\.', ''),
    (r', retained separately in their transcriptions', ''),
    (r'(\[\[:File:[^\[\]\n|]*\|)Attributed print-ready fan recreation\]\] is retained as a comparison\. Its exact whole-face correspondence to this published official image is not established; it is not an additional Players Committee publication or text state\.', r'\1Print-ready fan recreation]], not a Players Committee publication.'),
]
_RW += [(re.compile(p), r) for p, r in MORE]
# Third batch: rare variants, each read in context.
MORE3 = [
    (r'(?<=19 March 2021); its PDF build timestamp does not establish publication(?=\.)', ''),
    (r'The exact first paper-publication day and its ordering against the March full-face copy are not established by those facts; the existing 2021 article labels are retained here\.',
     'The day the slip was first published, and whether it came before the March full-face copy, are not known.'),
    (r' ?These are one image state\.', ''),
    (r', so this repeat is one image state(?=\.)', ''),
    (r'the two official PDFs contain byte-identical embedded JPEGs and identical mask streams', 'the image in the two official PDFs is identical'),
    (r'(the AI images were renamed ALT by the PC); 12 Nov 2026\)', r'\1)'),
    (r'(the PC renamed its Alternate Image cards from [^:()\n]*): 12 November 2026, an AI→ALT relabel is an errata of the AI image\)', r'\1)'),
    (r'; this page follows the printed card(?=\.\))', ''),
    (r' ?(?:—|-|;|,) (?:which is followed here|the image is followed(?: here)?)(?=[.)])', ''),
    (rf'(\(The image prints curly double quotes around {Q}); the wiki uses the card list\'s straight single quotes\.\)', r'\1.)'),
    (r'On the wiki it is the original, because it is the image in place at', 'It was the image in place at'),
    (r'(the PC counts the pre-release June 2023 change)\); on the wiki it is the first errata after release, (PC-E\d)\.', r'\1), although it is the first errata after release (\2).'),
    (r' ?\(a title change is a version(?:: \d+ \w+ 2026)?\)', ''),
    (r'([Aa] re-(?:made|rendered) image), so it is its own version(?=[;,] )', r'\1'),
    (r' ?\((?:12 November 2026: )?pre-release images are Playtest versions; only the image at official release is the original\)', ''),
    (r'[Pp]re-release images are Playtest versions; the original printing is', 'The original printing is'),
    (r'This is the (?:original documented|earliest retained) full face \(version', 'This is the original printing (version'),
    (r'The new earlier partial is known by the 2021 capture, before the two retained 2022 states\. The August sheet is identified by its printed edition; its build metadata does not prove a publication day\. Repository timestamps identify copies, not first publication\.', 'The first publication days are not known.'),
    (r'Actual source-face inspection confirms uppercase (“?If”?|\S+) in all three retained images\.', r'All three images print an uppercase \1.'),
    (r'; this is an artwork difference in addition to the existing mark and caption differences(?=\.)', ''),
    (rf'(?:The mark is recorded as printed in|See also) (\[\[Players Committee transcription errors#Palace Raider Modern image marks\|)PC transcription-error history\]\]; a missing mark does not erase a visibly distinct publication\.', r'See also \1PC transcription errors]].'),
    (r'prints E1, rather than matching its Errata 3 position\.', 'prints E1, although it is Errata 3.'),
    (r'The existing Wiki registry identity (<code>[^<]*</code>) remains associated with this 2018 face\. It is not an implemented blueprint in the checked release: the pinned source directory contains no matching class and the explicit mapping contains no such alias\. Its Wiki documentation and navigation are retained without claiming a supported GEMP import\.', 'GEMP has no separate card for this 2018 version.'),
    (r"The wiki's image is the PC's re-render of", "The PC re-rendered the image on"),
    (r'(?<= same words, mark and margin; resolution only)\), which is the file', '). It is the file'),
    (r'(?<=never deleted\.) ruled \([^\n]*? and is not listed with \[\[I Don\'t Like Sand\]\]\.', ''),
    (rf' ?(?:As on {L} and {L}, a|A) card whose GEMP slot was reused for another card is not part of the new card\'s family, so this card keeps its own version history here and is not listed with {L}\.', ''),
    (r'(that copy belongs to [^.;\n]*?) and is not a version of this card(?=\.)', r'\1'),
    (r' ?\(checked: the first upload turned 90° clockwise equals the re-upload exactly\)', ''),
    (r', so the re-upload is a note on this version, not a version of its own(?: \([^()\n]*\))?', ''),
    (r'(?<=the same words) \(a 180° turn is not a version(?:; \d+ November 2026)?\)', ''),
    (r', pixel-identical: not a version\.', ', pixel-identical.'),
    (r' and is not a version(?=\.)', ''),
    (r' ?That is an encoding difference of one publication in two formats, not a change\.', ''),
    (r"(?<=has no entry for this Alternate Image card) \(checked: [^()\n]*\)(?:; the page follows the printed image)?", ''),
    (r' yet\'\'\' \(neither the Holotable card list nor the PC\'s JSON card data lists it as of the latest commits checked, 21 October 2026\), so it has no GEMP id', " as of 21 October 2026''', so it has no GEMP ID"),
    (r'Verified printed face \[\[(:File:[^\[\]|\n]*)\]\] preserves', r'The [[\1|2018 card image]] prints'),
    (r'The (?:actual printed mark and image-version ordinal) (?:is|are) recorded separately in (\[\[Players Committee transcription errors\]\])\.', r'See also \1.'),
    (r'; dates identify observed repository copies, not first publication or the time of upload', ''),
    (rf'Each version below is a published PC card image or errata-sheet slip; the official wording announcement was posted on 2 August 2022 before the verified August repository copy\.', 'The official wording announcement was posted on 2 August 2022.'),
    (r'(?<=reduced by nearest-neighbour sampling), so they print the same words, italics and marks as those images', ', so the words, italics and marks are the same'),
    (r'the later card-size copies of this image are no longer listed as separate versions; see the version list\. ?', ''),
    (r'This is the first PC card image \(version (\d+ of \d+)\); an errata sheet slip is a version of its own, separate from the PC card image of the same text\.', r'This is the first PC card image (version \1).'),
    (r' ?An errata sheet slip is a version of its own, separate from the PC card image of the same text\.', ''),
    (r'It retains the dotted bottom label and prints', 'It keeps the uniqueness dot in the bottom label and prints'),
    (r' Its upper face and artwork are intentionally omitted\.', ' It leaves out the upper part of the card and the artwork.'),
    (r'; the first(?: |-)publication day has not been established(?=\))', ''),
    (r'(\bmark is recorded as printed and listed with the )(\[\[Players Committee transcription errors\|PC transcription errors\]\]) \(marks that do not match the version\)', r'mark is one of the \2'),
    (r'\(12 Nov 2026: a card that took a reused slot is not part of the old card\'s family\) ', ''),
    (r"recorded as a (\[\[Players Committee transcription errors#[^\[\]\n]*\]\])", r'a \1'),
]
_RW += [(re.compile(p), r) for p, r in MORE3]
# Fourth batch: one-off sentences about the wiki or how a page was made.
MORE4 = [
    (r'; (?:card data is )?dating evidence only(?=\.\))', ''),
    (r' ?\(Before this pass the wiki page still showed the E1 text\.\)', ''),
    (rf' ?This page is named {Q} because {L} \(Decipher\) and {L} \(Virtual Block 3\) already exist\.', ''),
    (r'Decklists from 8 December 2019 until the PC card image of 12 July 2020 link this page \([^()\n]*\)\.', ''),
    (r' ?Artwork is not reconstructed\. Catalogue rarity is not independently established by this crop and is omitted from these new partial articles\. No unrelated strategy or contemporary Scomp rulings are imported\.', ''),
    (r'(?<=\* )The retained relationship lists are supported by the pinned contemporary Dark metadata and the named cards’ actual faces in the official repository copy dated 11 August 2022\. ', ''),
    (r'; it is not evidence of a gameplay uniqueness change(?=\.)', ''),
    (r'The undotted bottom caption is a published layout difference, not evidence of a change to gameplay uniqueness\.', 'The bottom caption has no uniqueness dot.'),
    (r'This article documents the (earlier|later) full-face errata image of the Virtual Modern card\.', r'This is the \1 full-card errata image.'),
    (r' ?\(crops cut unchanged from the two uploads of the image\)', ''),
]
_RW += [(re.compile(p), r) for p, r in MORE4]
_CU = re.compile(S + '(?:' + '|'.join(CURRENT) + ')')
_LABEL = re.compile(rf"\*+ ?'''[^\n]*?'''(?: ?\((?:{L}|[^()\[\]\n])*\))?:?")
_DATE = re.compile(DATE)
_REF = re.compile(R)


def _prefix_end(line):
    """End of a version bullet's opening: label, then through its first date and the ref tied to that date."""
    m = _LABEL.match(line)
    if not m:
        return 0
    a = m.end()
    d, r = _DATE.search(line, a), _REF.search(line, a)
    if r and r.start() - a > 200 and not d:
        return a
    if r and (not d or r.end() < d.start()):
        return d.end() if d and d.start() - r.end() < 150 else r.end()
    if not d:
        return a
    if r and not re.search(r'\.\s', line[d.end():r.start()]):
        return r.end()
    if r and line[a:].lstrip().startswith("'''First published"):
        return r.end()
    return d.end()


def _elsewhere(tok, rest):
    # a file already shown on the page (|image=, a gallery) needs no link
    return tok.removeprefix(':File:') in rest


def _facts(s):
    out = [x for x in re.findall(DATE, s) if not re.search(r'(?:November|December) 2026|2026-1[12]', x)]
    out += re.findall(r'\[\[(:?[^\[\]|#\n]+)', s) + re.findall(r'https?://[^\s\]]+', s) + re.findall(R, s)
    return out


def _clean(v, full, title):
    """v: masked field text; full(new_v) -> whole masked page with v replaced."""
    lines = v.split('\n')
    keep = {}
    for i, ln in enumerate(lines):
        n = _prefix_end(ln) if ln.startswith('*') and not ln.startswith('*:') else 0
        if n:
            k = f'\ue004{len(keep)}\ue005'
            keep[k] = ln[:n]
            lines[i] = k + ln[n:]
    v = '\n'.join(lines)
    unk = lambda x: re.sub('\ue004\\d+\ue005', lambda m: keep[m.group(0)], x)
    if CLEAN_OPENINGS:
        for k in keep:
            keep[k] = re.sub(r' \(a version is dated by its first publication in any format; ALT-PNG, 13 Nov 2026\)', '', keep[k])
    for rx, rp in _RW:
        v = rx.sub(rp, v)

    def cut(rx, v):
        pos = 0
        while True:
            m = rx.search(v, pos)
            if not m:
                return v
            rest = full(unk(v[:m.start()] + v[m.end():]))
            lost = [f for f in _facts(m.group(0)) if not _elsewhere(f, rest)]
            new = ''
            if lost:
                if all(f.startswith(':File:') for f in lost):
                    new = 'Card image: ' + ', '.join(f'[[{f}]]' for f in lost) + '.'
                else:
                    pos = m.end()
                    continue
            v = v[:m.start()] + new + v[m.end():]
            pos = m.start() + len(new)
    for rx in _C:
        v = cut(rx, v)
    v = _current(v, keep, title)
    # "current" is said once, in the opening paragraph
    out, said = [], False
    for ln in v.split('\n'):
        if not ln.startswith(('*', '\ue004')) and re.search(r'[Cc]urrent (?:version|text)', ln):
            said = True
        elif said and ln.startswith(('*', '\ue004')):
            ln = _CU.sub('', ln)
        out.append(ln)
    v = '\n'.join(out)
    return unk(_tidy(v))


def _current(v, keep, title):
    """Opening paragraph: the page named as current is this page -> say so; its PC-E label follows the version list."""
    lab = {}
    for k in keep.values():
        m = re.match(rf"\*+ ?'''([^'\n]+)''' ?\(\[\[([^\[\]|#]+)", k)
        if m:
            lab[m[2]] = m[1]

    def f(m):
        if m['t'] == title:
            return 'It is the current version'
        want = lab.get(m['t'])
        if want and m['l'] and m['l'] != want and re.fullmatch(r'PC-E\d+', want):
            return m[0][:-len(m['l']) - 1] + want + ')'
        return m[0]
    return re.sub(r"[Tt]he current (?:version|text) is \[\[(?P<t>[^\[\]|#]+)(?:\|[^\[\]]*)?\]\](?: \((?P<l>PC-E\d+|Original)\))?", f, v)


def _tidy(v):
    v = re.sub(r'(?m)^[ \t]+\n', '', v)
    v = re.sub(r'(?<=\S) {2,}(?=\S)', ' ', v)
    v = re.sub(r'(?m)(?<=\S)[ ]+$', '', v)
    v = re.sub(r'(?m)^ +(?=\S)', '', v)
    v = re.sub(r'(?m)^\*+:? *$\n?', '', v)
    return v


def transform(title, text):
    if not inslice(text):
        return text
    store = {}

    def mask(a, b):
        def f(m):
            k = f'{a}{len(store)}{b}'
            store[k] = m.group(0)
            return k
        return f
    t = re.sub(r'<!--.*?-->|<ref[^>/]*/>|<ref[^>]*>.*?</ref>|<blockquote.*?</blockquote>', mask('\ue000', '\ue001'), text, flags=re.S)
    t = re.sub(r'“[^“”\n]*”', mask('\ue002', '\ue003'), t)
    parts = re.split(r'(?m)(^\|[a-z_0-9]+=|^\}\}[ \t]*$)', t)
    name = 'outside'
    for i in range(len(parts)):
        p = parts[i]
        if i % 2:
            name = p[1:-1] if p.startswith('|') else 'outside'
            continue
        if name not in FIELDS and not (name == 'outside' and i > 0):
            continue
        new = _clean(p, lambda x, i=i: ''.join(parts[:i]) + x + ''.join(parts[i + 1:]), title)
        if new != p:
            # keep the field's own leading/trailing whitespace
            lead, tail = re.match(r'\s*', p).group(0), re.search(r'\s*\Z', p).group(0)
            parts[i] = lead + new.strip() + tail if new.strip() else tail
    t = ''.join(parts)
    while re.search('[\ue000\ue002]', t):
        t = re.sub('\ue000\\d+\ue001|\ue002\\d+\ue003', lambda m: store[m.group(0)], t)
    return t
