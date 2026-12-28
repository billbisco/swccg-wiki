"""a3: cut method talk from Virtual Legacy / Virtual Original card pages (swccg-guild/work#1754).
transform(title, text) is pure and idempotent. It only touches |notes=, |errata_history=, |hatnote=, |game_text_note=
and the text after the template. Refs, quoted text (“...”), links, blockquotes, galleries, tables, comments and spans are masked
before any rule runs. In errata_history every version bullet is left byte-identical from its start through its first ref."""
import re

FIELDS = ('notes', 'errata_history', 'extra_sections', 'hatnote', 'game_text_note')
TOK = {'<R>': '\x01\\d+\x02', '<Q>': '\x03\\d+\x04', '<L>': '\x05\\d+\x06', '<X>': '\x07\\d+\x08',
       '<D>': r'\d{1,2} (?:January|February|March|April|May|June|July|August|September|October|November|December) \d{4}(?:, \d\d:\d\d)?',
       '<E>': r'PC-E\d+', '<P>': r'\((?:[^()]|\([^()]*\))*\)'}

def _rx(p):
    for k, v in TOK.items(): p = p.replace(k, '(?:%s)' % v)
    return re.compile(p)

CAV = 'The image may be older than this upload date.'
GEN = "The card list was generated from the Players Committee's Holotable card data."
GEN2 = GEN[:-1]+'; this wording was not announced as errata.'
TXT = 'The card list is text only and writes icons out in words.'
# text that may stand before a removed or reworded sentence stays; every rule starts at a sentence start and eats one leading space
RULES_EH = [(_rx(a), b) for a, b in [
    # --- rulings quoted in brackets
    (r' \((?:wiki )?versions? rulings?,? (?:of )?<D>[^()]*(?:\([^()]*\)[^()]*)*\)', ''),
    (r' \(rulings? of <D>[^()]*(?:\([^()]*\)[^()]*)*\)', ''),
    (r' \((?:<D>: )?every publication is a version[^()]*\)', ''),
    (r' \(a PC card image is its own version, placed at its date[^()]*(?:\([^()]*\)[^()]*)*\)', ''),
    (r' \((?:<D>: )?a PC card image is (?:a|its own) version[^()]*(?:\([^()]*\)[^()]*)*\)', ''),
    # --- "it is a version because" sentences
    (r' ?Every published text is a version, even a word-for-word repeat, so the Master List is listed as <E>\.', ''),
    (r' ?Every published text is a version, even a word-for-word repeat\.', ''),
    (r' ?It is listed as a version because it was published, and, as the latest dated text, it is the current text\.', ' It is the current text.'),
    (r' ?It is listed as a version because it was published; the PC card image uploaded later \((<L>|this page)\) is the current text\.', r' The current text is the later card image (\1).'),
    (r' ?It is listed as (?:a|its own) version(?: because it was published)?(?:, placed at its upload date)?\.', ''),
    (r' ?It is the last publication(?: of this card)?, so it is (?:the current text|current); it is listed as its own version because it was published\.', ' It is the current text.'),
    (r' ?It is the last publication, so its words are the current text\.', ' Its words are the current text.'),
    (r' ?It is the last published text, so it is the current text\.', ' It is the current text.'),
    (r' ?It is the latest publication, so it is the current text\.', ' It is the current text.'),
    (r' ?As the latest publication it is the current text\.', ' It is the current text.'),
    (r' ?(?:Uploaded after the Master List, )it is the latest version and so the current text\.', ' It was uploaded after the Master List and is the current text.'),
    (r' ?A repeat of an earlier text(?: after a different one was published)? is a version of its own\.', ''),
    (r' ?The forum post and the sheet are two publications, so two versions\.', ''),
    (r' ?Card-list differences are versions\.', ''),
    (r' ?It is a version of its own even though its words repeat an earlier text\.', ''),
    (r' ?The Master List repeats words published earlier; it is a version of its own because it was published after a different text\.', ''),
    (r' ?A Players Committee card image is a version of its own, placed at its date, even when its words repeat an earlier version\.', ''),
    (r' ?A capitals or punctuation difference in a card document is a version, and a card image is placed at its date\.', ''),
    (r' ?It is not a separate version: a slip that prints an earlier version\'s words again is a note on that version\.', ''),
    (r' ?It is therefore a note on the original version, not a version of its own\.', ''),
    # --- the Original bullet pointing to the Master List copy
    (r'([.)]|<R>)( ?)[Uu]nder the ruling of <D> \(every publication is a version\), that copy is its own version, (<E>) \((<L>|this page)\), and the current text\.', r'\1 That copy is \3 (\4), the current text.'),
    (r'(<R>)? prints this text again; under the ruling of <D>, that copy is its own version, (<E>) \((<L>|this page)\); the current text is the PC card image uploaded on (<D>) \((<L>|this page), the same words\)\.', r'\1 prints this text again (\2, \3). The current text is the card image uploaded on \4 (\5, the same words).'),
    (r' Under the ruling of <D>, that copy is its own version, (<E>) \((<L>|this page)\), and the current text\.', r' That copy is \1 (\2), the current text.'),
    (r' Under the ruling of <D>, that copy is its own version, (<E>) \((<L>|this page)\); the current text is the PC card image uploaded on (<D>) \((<L>|this page), the same words\)\.', r' That copy is \1 (\2). The current text is the card image uploaded on \3 (\4, the same words).'),
    # --- upload date
    (r' ?The date is only the folder\'s bulk upload date: the image may have been made earlier, so its place in the order is uncertain, but the versioning order follows the upload date\.', ' '+CAV),
    (r' ?The date is the bulk upload date of the whole image folder, so the image may have been made earlier; it is placed at that date\.', ' '+CAV),
    (r' ?That is a bulk upload date, so the image may have been made earlier; it is placed at that date\.', ' '+CAV),
    (r' ?The server date is the date of a bulk upload of the whole folder: the image may have been made earlier, but it is placed at the date it can be shown to exist\.', ' '+CAV),
    (r' ?The date is a bulk upload of the whole folder, so the image may have been made earlier, but the wiki orders versions by the date each document was published ?\.', ' '+CAV),
    (r' ?Its date is the folder\'s bulk upload date, so the image may have been made earlier; the version order follows that date\.', ' '+CAV),
    (r"(?:'''Date:''' )placed at its server upload date, (<D>), when the Players Committee server received the Virtual Block 1–7 card images\. The image may have been made earlier \(Players Committee card images go back to the first Legacy releases\), but nothing firmer dates it, so it is placed at the upload date\.", r"'''Date:''' uploaded to the Players Committee server on \1 with the other Virtual Block 1–7 card images. "+CAV),
    (r' It is dated by its server upload date \((<D>)\); it may have been made earlier\.', r' It was uploaded on \1. '+CAV),
    (r'(<R>); it is dated by that upload date, after the card list and before the Master List\.', r'\1.'),
    (r'(<R>); it is dated by that upload date, after the Master List \(<D>\), so it is the latest publication and the current text\.', r'\1. It came after the Master List (27 April 2013) and is the current text.'),
    (r' The card list carries no errata stamp for it, so it is placed at that proven upper bound, <Q>, right after the release sheet; it may be older\.', ' The card list carries no errata stamp for it.'),
    # --- card data and what a text list can show
    (r" ?The PC website card list was generated from the Players Committee's Holotable card data \(research R7, <D>\), so its wording follows that data; it is listed as a version because the PC published it\.", ' '+GEN),
    (r" ?The card list was generated from the Players Committee's Holotable card data \(research R7, <D>\), so this wording is a transcription the PC published, not a separately announced errata; it is listed because it was published\.", ' '+GEN2),
    (r" ?The Players Committee generated the website card list from its Holotable card data, so this wording is that data's transcription of the card; the Players Committee published it on its own website, so it is a version\.", ' '+GEN),
    (r'(<R>); that data is named only as evidence that the wording existed, not as a publication, and the version is dated by the card list\.', r'\1.'),
    (r' ?Icons written out in words, straight single quotes and credit lines in the list are not changes; the text here draws the icons as the printed slips do\.(?: The list shows no slip image\.)?', ' '+TXT),
    (r" ?Icons written out in words, straight single quotes and credit lines in the list are not changes\.(?: '''Document:''' a text list on the website, with no card image\.)?", ' '+TXT),
    (r" ?'''Document:''' a text list on the website, with no card image\.", ' '+TXT),
    (r' ?The list shows no slip image\.', ''),
    (r' ?The card list is a text page: no slip, picture or slip number, and icons are written out in words\.', ' '+TXT),
    (r' ?The card list drops icons; the icons here are those of the printed slip\.', ' The card list has no icons; the ones shown here are from the slip.'),
    (r' ?The text list writes icons out in words and cannot show italics, bold or curly quotes; differences that come only from that are not changes\.', ' '+TXT),
    (r" ?Each version below is quoted in full with its dated source; differences that come only from a document's medium \(icons written out in words on the card list, straight quotes, credit lines\) are not changes\.", ''),
    # --- document descriptions: keep slip numbers and marks
    (r" ?(?:Document: t|T)he PC card image is a whole card \(art, title bar, lore, icons, frame and (?:the Virtual Block \d+ )?set mark\) and prints (?:the|slip) number (<Q>) bottom right, as the release-sheet slip does", r' The card image prints slip number \1 bottom right, like the release-sheet slip'),
    (r' ?The PC card image prints the slip number (<Q>) at the bottom right, as the release-sheet slip does\.', r' The card image prints slip number \1 bottom right, like the release-sheet slip.'),
    (r' ?The card image is the whole card, with the Decipher picture, and prints the slip number (<Q>) at bottom right\.', r' The card image prints slip number \1 bottom right.'),
    (r' ?The card image is the whole card, with the Decipher picture; like the slip, it prints no slip number\.', ' Like the slip, it prints no slip number.'),
    (r' ?Document: the (release-sheet|Master List) slip', r' The \1 slip'),
    (r' ?The release-sheet slip prints the slip number (<Q>) at (?:the )?bottom right\.', r' The release-sheet slip prints slip number \1 bottom right.'),
    (r" ?'''Document:''' release-sheet slip; slip number (<Q>) bottom right, the Virtual Block \d+ set mark\.", r' The release-sheet slip prints slip number \1 bottom right.'),
    (r" ?'''Document:''' release-sheet slip; no slip number, the Virtual Block \d+ set mark\.", ' The release-sheet slip prints no slip number.'),
    (r" ?'''Document:''' Players Committee card image; slip number (<Q>) bottom right, as on the release-sheet slip, the Virtual Block \d+ set mark, the whole card with the Decipher art\.", r' The card image prints slip number \1 bottom right, like the release-sheet slip.'),
    (r" ?'''Document:''' Players Committee card image; no slip number, as on the release-sheet slip, the Virtual Block \d+ set mark, the whole card with the Decipher art\.", ' Like the release-sheet slip, the card image prints no slip number.'),
    (r" ?'''Document:''' Master List slip; no slip number(?: \(the release-sheet slip and the card image print (<Q>)\)|, as on the release-sheet slip), the Virtual Block \d+ set mark\.", ' The Master List slip prints no slip number.'),
    (r" ?'''Document:''' Master List slip; only (<Q>) bottom right where the release-sheet slip prints (<Q>), the Virtual Block \d+ set mark\.", r' The Master List slip prints \1 bottom right, where the release-sheet slip prints \2.'),
    (r' ?The Master List slip is the lower part of the card, as on the release sheet; (?:like the slip, )?it prints no slip number(?: at bottom right)?', ' The Master List slip prints no slip number'),
    # --- what changed: nothing new
    (r"('''What changed:''') the (?:PC card image|Master List) prints the original release-sheet text of (<D>) again, word for word(?:, after the PC website card list \(<E>\) had published a different text)?\.", r'\1 the original release-sheet text of \2 again, word for word.'),
    (r"('''What changed:''') the card-list changes are undone: the image prints the original words of (<L>) again, character for character\.", r'\1 the original words of \2 again, character for character.'),
    (r"('''What changed:''') nothing against (<E>); the Master List also prints the original words of (<L>) again, character for character\.", r'\1 nothing from \2; these are the original words of \3, character for character.'),
    (r' How these versions came about \(Holotable data, the PC website card list, the Master List and the PC card images\) is told in (<L>)\.', r' See \1 for how the card-list texts came about.'),
    # --- lead paragraph
    (r' ?It is not the current text\.(?= The current text is)', ''),
    (r' ?No published (?:card )?image (?:shows|prints) this text, so the image here is a CardMaker recreation of (?:it|this text) \((<L>)(?:, made <D>|; renamed on <D> when the versions were put in date order)?\)\.', r' The image is a CardMaker recreation (\1); no published image shows this text.'),
    (r' ?This version has no document image of its own, so the image here is a CardMaker recreation of (?:it|this text) \((<L>)(?:, made <D>)?\)\.', r' The image is a CardMaker recreation (\1); no published image shows this text.'),
    (r' ?The image here is a CardMaker recreation \((<L>); no published image shows this text\)\.', r' The image is a CardMaker recreation (\1); no published image shows this text.'),
    (r' ?No published card image shows this text; the image of that page is a CardMaker recreation \((<L>)\)\.', r' No published image shows this text; \1 is a CardMaker recreation.'),
    (r' ?The image(?: here)? is the (release-sheet slip|Master List slip|Players Committee card image) \((<L>)\)(?:, which prints this text)?\.', r' The image is the \1 (\2).'),
    (r' ?The image here is that card image \((<L>)\); it was on the Players Committee\'s server by (<D>), the folder\'s bulk upload date\.', r' The image (\1) was on the Players Committee server by \2 (bulk upload date).'),
    (r' ?The image here is the release-sheet slip that prints it\.', ' The image is the release-sheet slip.'),
    (r' ?The image here, the release-sheet slip, prints it\.', ' The image is the release-sheet slip.'),
    (r' ?The image here is the Master List slip\.', ' The image is the Master List slip.'),
    (r' ?The image is the Players Committee card image, which prints this text\.', ' The image is the Players Committee card image.'),
    (r' ?(?:Its image|The image on its page) is the Master List slip \((<L>)\)\.', r' Slip: \1.'),
    (r'; the Master List slip is a note on that page, not a separate version\.', '.'),
    (r'; the Master List slip is a note on this page, not a separate version\.', '.'),
]]
# second pass: open questions, "not a version" tails, page talk. Runs before RULES_EH's sentence rules have to match whole sentences.
RULES_X = [(_rx(a), b) for a, b in [
    (r'; under the ruling of <D>(?: \(every publication is a version\))?, that copy is its own version, (<E>) \((<L>|this page)\), and the current text\.', r'; that copy is \1 (\2), the current text.'),
    (r'; under the ruling of <D>(?: \(every publication is a version\))?, that copy is its own version, (<E>) \((<L>|this page)\); the current text is the PC card image uploaded on (<D>) \((<L>|this page), ', r' (\1, \2). The current text is the card image uploaded on \3 (\4, '),
    (r' and is its own version \(a slip and a card are different versions\)\.', '.'),
    (r'; the card image is current only because it was uploaded later, on its server\'s bulk upload date, which is the only date known for it\.', '; the card image was uploaded later.'),
    (r', so its text is not known and it has no page here\b', ', so its text is not known'),
    (r' is lost, so it has no page\.', ' is lost.'),
    (r' has not been found, so it has no page yet\.', ' is not known.'),
    (r' ?No firmer date is known \(the card list carries no errata stamp for this wording\), so it is placed at that proven upper bound, <Q>; the image may be older\.', ' The card list carries no errata stamp for this wording; the image may be older.'),
    (r' and may be older; it is placed at that date because no firmer date is known\.', ' and may be older.'),
    (r' ?The card list itself was generated from that Holotable data \(research R7, <D>\): a transcription the Players Committee published, listed because it was published\.', ' The card list was generated from that data.'),
    (r' ?The date is a bulk upload of the whole Virtual Block \d+ folder, and the image may have been made earlier (<P>), but the wiki orders versions by the date each document was published ?\.', r' The image may be older than this upload date \1.'),
    (r', so it was made by then; the date is a bulk upload of the whole folder, so the image may have been made earlier (<P>);, it is dated by the upload date, <D>: after the card list and before the Master List\.', r'. The image may be older than this upload date \1.'),
    (r"GEMP's current card keeps the card-list wording it already played, so nothing changes in play; the Master List wording is a version of its own\.", "GEMP's current card plays the card-list wording."),
    (r'; the wiki and the card list write it out as ', '; the card list writes it out as '),
    (r'; the wiki writes it (<Q>), as the card list does\.', r'; the card list writes it \1.'),
    (r' ?\(Corrected <D>: this page had [^()]*\)', ''),
    (r' ?The earlier record of this page \([^()]*\) had no source: [^.]*\.', ''),
    (r' ?The capital in <Q> alone would wait for a ruling; the rewording of the last sentence makes this a version\.', ''),
    (r'; that added word waits for a ruling, so it is not a separate version\.', '.'),
    (r'; that comma alone waits for a ruling, so it is not a separate version\.', '.'),
    (r'; that looks like another card\'s text and waits for a ruling, so it is not a version here\.', '; it looks like another card\'s text.'),
    (r'; that stat difference waits for a ruling, so it is not listed as a separate version\.', '.'),
    (r' ?Such differences wait for a ruling, so it is not listed as a separate version\.', ''),
    (r' and waits for a ruling, so it is not a separate version\.', '.'),
    (r'; whether that punctuation difference is a separate version waits for a ruling\.', '.'),
    (r'; (?:it is|they are) not shown here and waits? for a ruling\.', '.'),
    (r': this page follows the later VBlock8Type spelling, as was done for <L> \(held for a ruling\)\.', '; the text here follows the later one.'),
    (r' ?A stat-only change counts as a version\.', ''),
    (r', so (?:it|that) is a note on the (?:original version|version it reprints), not a (?:version of its own|separate version) ?(?=\.|\()', ''),
    (r'\((?:<D>: )?a same-words sheet slip is a note on the version whose image it reprints\)', ''),
    (r' ?It is therefore a note on the original version, not a version of its own ?\.', ''),
    (r' ?It is not a separate version: a slip that prints an earlier version\'s words again is a note on that version ?\.', ''),
    (r' ?The Master List repeats words published earlier\.', ''),
    (r' reprints this slip \(a note on this version, see below\)', ' reprints this slip'),
    (r' ?\((?:<D>: )?a change of capital letters alone is a change of text\)', ''),
    (r' ?\(card-list title capitals are versions, ruling of <D>\)', ''),
    (r'(<E>|\)|<L>); that is its own version ?\.', r'\1.'),
    (r'; the Players Committee card image is its own version \(see (<E>)\)\.', r'; for the Players Committee card image, see \1.'),
    (r'(prints? the same (?:text|words))(?:, but it is|,? and (?:is|are)) (?:its|their) own version[:,] (<L>)', r'\1 (see \2)'),
    (r' of the same text is its own version, (<L>)', r' of the same text is on \1'),
    (r'; a rulebook is not a card document, so that is not a version\)', ')'),
    (r'; that (?:alone )?is not a version(?=[.;])', ''),
    (r'(?<=notation), not a version\b', ''),
    (r', so it is not a separate version\.', '.'),
    (r' — a capitals/punctuation-only difference,? (?:held for (?:a|the a) ruling and )?not made a version', ' (a difference in capitals or punctuation only)'),
    (r'((?:punctuation|capitals|spacing)(?:[/ ]\w+)* only)(?:[,;] (?:not (?:counted as|treated as|made)? ?a (?:separate )?version|held for (?:a|the a) ruling(?: on capitals/punctuation-only differences)?))+', r'\1'),
    (r'(\) punctuation only|; punctuation only), not counted as a version \(held for a ruling on capitals/punctuation-only differences\)', r'\1'),
    (r', not counted as (?:a )?(?:separate )?version(?: \(held for a ruling[^()]*\))?', ''),
    (r'; a reprint of the original text, not a separate version\.', ': a reprint of the original text.'),
    (r'; that copy is a stale reprint, not a version, because the PC website card list already showed (<E>)\.', r'; the PC website card list already showed \1.'),
    (r' and it is not listed as a version\.', '.'),
    (r', but it is placed at its cover date like every Master List text, and it does not print that errata\.', ', but it does not print that errata.'),
    (r' ?The image is dated by the V-kit copy, not by its later server upload \((<D>)\)\.', r' The same image was on the PC server by \1.'),
    (r', but what was published last counts as current ?\.', '.'),
    (r'; an earlier record of an AI printing with that text, [^.;]*, was folded into this page\.', '.'),
    (r' that this page carried until <D> is ', ' is '),
    (r'(slip|<L>\)) on this page (prints|shows?) ', r'\1 \2 '),
    (r' slip shown here prints this text', ' slip prints this text'),
    (r' and the Players Committee card image shown here print it', ' and the Players Committee card image print it'),
    (r'; this page follows the post\.', '.'),
    (r' ?Listed as its own version because it is a separate publication ?\.', ''),
    # leftovers
    (r"'''Date:''' placed at its server upload date, (<D>), when the Players Committee server received the (Virtual Block [\d–-]+ card images)\.", r"'''Date:''' uploaded to the Players Committee server on \1 with the other \2."),
    (r' ?The image may have been made earlier \(Players Committee card images go back to the first Legacy releases\), but nothing firmer dates it, so it is placed at the upload date\.', ' '+CAV),
    (r'\bIt is dated by its server upload date \((<D>), after the Master List\); it may have been made earlier', r'It was uploaded on \1, after the Master List, and may be older'),
    (r' \(a note on this page; its words are the current text\)', ' (whose words are the current text)'),
    (r' \(a note on (?:<L>|this page), not a separate version\)', ''),
    (r'(The image) is that card image \((<L>)\); it was on the Players Committee\'s server by (<D>), the folder\'s bulk upload date, after the Master List of (<D>), so it is the last publication and the current text\.', r'\1 (\2) was on the Players Committee server by \3 (bulk upload date), after the Master List of \4, and is the current text.'),
    (r'(The image) here is that card image \((<L>)\); it was on the Players Committee\'s server by (<D>), the folder\'s bulk upload date, after the Master List of (<D>), so it is the last publication and the current text\.', r'\1 (\2) was on the Players Committee server by \3 (bulk upload date), after the Master List of \4, and is the current text.'),
    (r'; no list or sheet prints that wording, so it is held for the wiki owner and not made a version\.', '; no list or sheet prints that wording.'),
    (r' (slip|image) on this page (prints|shows?) ', r' \1 \2 '),
    (r'; its slip is shown on this page as a note, and its words are the current text\.', '; its words are the current text.'),
    (r'(, so this image is not the 2009 one) and is dated by its server upload\.', r'\1.'),
    (r' ?The first Virtual Shields printing was not found; this is the earliest known text\.', ' This is the earliest known text.'),
    (r' was not found\.', ' is not known.'),
    (r'; the PC errata document of that date was not found, and the earliest archived copy', '; the earliest archived copy'),
    (r'(punctuation only) \(held for a ruling on capitals/punctuation-only differences\)', r'\1'),
    (r'; (that copy is <E>) \(this page\)', r'; \1'),
    (r' ?Document: the PC card image is a whole card \([^()]*\) and prints (?:the|slip) number (<Q>) bottom right', r' The card image prints slip number \1 bottom right'),
    (r' ?Document: the PC card image is a whole card \([^()]*\)', ' The card image'),
    (r"('''What changed:''') the (?:PC card image|Master List) prints the original release-sheet text of (<D>) again, word for word, after [^.]*? had published (?:a )?different (?:text|wording)s?\.", r'\1 the original release-sheet text of \2 again, word for word.'),
    (r'; that copy is a stale reprint, not a new version, because the PC website card list already showed the later text of (<L>)\.', r'; the PC website card list already showed the later text of \1.'),
    (r'(CardMaker recreation[^().]*\(<L>), made <D>\)', r'\1)'),
    (r'(play change from [^().]*), approved <D>\)', r'\1)'),
    (r'; that copy is a stale reprint, not a new version, because the PC website card list already showed the later text\.', '; the PC website card list already showed the later text.'),
    (r'; this reverses the confirmation of <D> \(Batch \w+\) that it plays the card-list wording', ''),
    (r"This reverses the confirmation of <D> \(Batch \w+\) that GEMP's current card plays the card-list wording: GEMP's current card now plays this text \(play change\)\.", "GEMP's current card plays this text."),
    (r' ?Until <D> this front text was held as an undated <Q> of the card image; the forum post dates it\.', ''),
    (r' ?\(A CardMaker recreation was tried on <D>, [^()]*\)', ''),
    (r'the first printing itself has not been found, and ruled on <D> to keep this inferred original\)', 'no copy of the first printing is known)'),
    (r'\(<D>: the <Q> title is the original and the short title an errata of ', lambda m: re.sub(r'<D>: ', '', '(the ' + re.search('\x03\\d+\x04', m.group(0)).group(0) + ' title is the original and the short title an errata of ')),
    (r', so none is shown: the card list is a text page, and the Players Committee card image \((<L>)\) is the document of (<L>)', r'. The Players Committee card image (\1) is on \2'),
    (r', so none is shown: the Players Committee card image \((<L>)\) is the document of (<L>)', r'. The Players Committee card image (\1) is on \2'),
    (r', so none is shown(?=[;:])', ''),
    (r', so (?:it is|they are) not an errata, but a slip and a card are different versions(?=\.)', ''),
    (r' ?It is the latest text, so it is the current text\.', ' It is the current text.'),
    # CardMaker disclosures in their many shapes: keep the premise and the disclosure, drop the render log
    (r"( ?No published (?:card )?image (?:shows|prints) this text), so the image here is a (?:''')?CardMaker recreation(?:''')? of (?:it|this text) \((<L>)(?:[,;] (?:made|renamed|re-rendered|later that day)[^()]*)?\)(?=\.)", r' The image is a CardMaker recreation (\2); no published image shows this text'),
    (r", so the (first )?image here is a (?:''')?CardMaker recreation(?:''')? of (?:it|this text) \((<L>)(?:, made <D>[^();]*)?(?:; (?:renamed|icons drawn)[^();]*)?(; CardMaker does not draw [^()]*)?\)", r'. The \1image is a CardMaker recreation (\2\3)'),
    (r', so the image of (<L>) is a CardMaker recreation\.', r'; the image of \1 is a CardMaker recreation.'),
    (r' ?The image here is a CardMaker recreation of this text \(no published image shows it; made <D>\) \((<L>)\)\.', r' The image is a CardMaker recreation (\1); no published image shows this text.'),
    (r'\bThe image here \((<L>)\) (prints|shows) ', r'The image (\1) \2 '),
    (r'\bThe image here\b', 'The image'), (r'\bthe image here\b', 'the image'), (r'\bThe images here are\b', 'The images are'),
]]
RULES_LAST = [(_rx(a), b) for a, b in [
    (r'(<L>), made <D>(?=[,;)])', r'\1'),
    (r'The release-sheet slip \((<L>)\) prints it\. The release-sheet slip prints (slip number <Q>|no slip number)', lambda m: 'The release-sheet slip (%s) prints it, with %s' % (m.group(1), m.group(2))),
    (r'The Master List slip \((<L>)\) prints it\.(?= )', r'The Master List slip (\1) prints it.'),
    (r'Slip: (<L>)\. The Master List slip prints no slip number', r'The Master List slip (\1) prints no slip number'),
    (r'(?: \.)(?=\s|$)', '.'),
]]
RULES_NOTES = [(_rx(a), b) for a, b in [
    (r'(Players Committee card images? \(<L>(?:, <L>)*\) of (?:<L>|[^.:]*?)): (it prints|they print) the text of (the Virtual Block [\d.]+ release-sheet slips? \(<L>(?:, <L>)*\)), so (?:it is|they are) not an errata, but a slip and a card are different versions\.', lambda m: m.group(1)+'. '+m.group(2)[0].upper()+m.group(2)[1:]+' the text of '+m.group(3)+'.'),
    (r'The Players Committee card image of this text \((<L>)\) is its own version: (<L>) \(a slip and a card are different versions\)\.', r'The Players Committee card image (\1) prints the same text: see \2.'),
    (r'The Players Committee card images of this text \((<L>(?:, <L>)*)\) are their own version: (<L>) \(a slip and a card are different versions\)\.', r'The Players Committee card images (\1) print the same text: see \2.'),
    (r'This article (?:records|presents) the (?=\d)', 'This is the '),
    (r'the numbered (black-on-white|white-on-black) presentation of', r'the numbered \1 printing of'),
    (r' ?This article’s current title uses the remaster set label\.', ''),
    (r"This page's game text comes from ", 'The game text comes from '),
    (r' ?The archive confirms when the image was captured\.', ''),
    (r' ?The source does not establish an earlier effective date or a sequence relative to the July change\.', ''),
    (r' ?The previously associated collector \d+ slip belongs to the independent Light design\.', ''),
    (r' ?The comparison dates each surviving issuer text\.', ''),
    (r' ?No image of this wording is on the wiki\.', ''),
    (r'No image of the preview wording is on the wiki: the (<D> post is text only); the <D> preview PDF and the Holotable card images of <D> \([^()]*\) have not been found\.', r'The \1.'),
    (r'No image of the preview card is on the wiki: the spoiler is text only, and the preview card images have not been found\.', 'The spoiler is text only.'),
    (r' ?The complete first sheet remains unlocated\.', ''),
    (r' ?The comparison cites each source and its date\.', ''),
    (r' ?(?:The )?<L>(?:,? (?:and )?(?:the )?<L>)+ (?:record the sourced texts|record the (?:two|three|four) sourced renditions|show the retained publications|are the editions shown in the comparison)\.', ''),
    (r'(?:The )?<L>(?:,? (?:and )?(?:the )?<L>)+ show the (?:two|three) issuer texts for (collector number [\d•]+)\.', lambda m: 'Its '+m.group(1).replace('collector number ', 'collector number is ')+'.'),
    (r' ?The published Set \d+ editions are linked as <L>(?:,? (?:and )?<L>)+\.', ''),
    (r'The (<L>) survives in the recovered publisher sheet\.', r'See the \1 for the earlier text.'),
    (r'The recovered original Players Committee sheet is linked from the (<L>)\.', r'See the \1 for the original text.'),
    (r'The original-layout slip belongs to the (\w+ \d{4}) publisher copy\.', r"The original-layout slip is in the Players Committee's \1 PDF."),
    (r' ?The (?:original Set \d+ issuer|Gold Edition) sheet survives alongside the 2006 remaster\.', ''),
    (r' ?This article (?:shows|displays|uses) (?:the|its) [^.]*?(?:issuer |matching |publisher )[^.]*?slip\.', ''),
    (r' ?This publication uses the \w+ \d{4} publisher slip\.', ''),
    (r'The previously associated images represent another edition or card\. (?=<L>)', 'These images show another edition or card: '),
    (r' ?The dated replacement survives as issuer text\.', ''),
    (r' ?The (?:Set \d+ sources preserve this publication|July 2004 source preserves the earlier Set \d+ presentation|Set \d+ slips preserve the earlier presentation) of [^.]*\.', ''),
    (r' ?The original article and later rendition already exist\.', ''),
    (r' ?The existing historical article and route retain their gallery wording\.', ''),
    (r' ?The earlier and later articles preserve both issuer spellings\.', ''),
    (r' ?The complete remastered paper slip and the separate issuer full card are two different witnesses\.', ''),
    (r' ?The gallery capture date gives no ordering between the two publisher renditions\.', ''),
    (r' ?The gallery capture does not establish its first issue or precedence\.', ''),
    (r' ?The displayed shield-sheet version is the provisional selection; see <L>\.', ''),
    (r'The surviving card faces use the same game text\.', 'All the card images have the same game text.'),
    (r'GEMP IDs for the retained print sources:', 'GEMP IDs:'),
    (r' ?The earlier face’s <D>? ?[^.]*?capture dates the surviving copy\.', ''),
    (r' ?The December 2007 capture dates the surviving older full face\.', ''),
    (r'( of this printing \(<L>\)) is its own version: (<L>) \(a slip and a card are different versions\); its text', r'\1 is on \2; its text'),
    (r' \(in effect a ban\); it is not a new version\.', ' (in effect a ban).'),
    (r'This page is the Players Committee card image of the shield, a full card showing the slip text over the Decipher card\.', 'This is the Players Committee card image of the shield: a full card with the slip text over the Decipher card.'),
    (r"Virtual Original-era printable Defensive Shield slip \(hub (<L>); PDF cover title Virtual Set: Defensive Shields\)\.", r'Printable Defensive Shield slip from \1.'),
    (r'\ban issuer\b', 'a Players Committee'), (r'\b[Ii]ssuer(?=[ .\]])', 'Players Committee'),
    (r'(<L>)\.\.(?=\s|$)', r'\1.'),
    (r'(?<=[.\]]) {2,}(?=\S)', ' '),
    (r'\]\.\.(?=\s|$)', '].'),
]]
RULES_HAT = [(_rx(a), b) for a, b in [
    (r'This article records the first published (Set \d+) wording\.', r'This is the first published \1 wording.'),
    (r'This article records the full-card wording preserved in the Players Committee gallery\.', 'This is the full-card wording in the Players Committee gallery.'),
    (r'This article (?:records|presents) the (?=\d)', 'This is the '),
    (r'the numbered (black-on-white|white-on-black) presentation of', r'the numbered \1 printing of'),
    (r'This article presents the remastered publisher wording\.', 'This is the remastered wording.'),
    (r'(^|(?<=\. ))(Original|Remastered) publisher wording( \(\d+\))?\.', lambda m: 'This is the %s wording%s.' % (m.group(2).lower(), m.group(3) or '')),
    (r', recorded on (<L>)\.', r' (see \1).'),
    (r'The Players Committee full-card gallery preserved this wording on ', 'The Players Committee card gallery showed this wording on '),
    (r' \(old pre-Remaster slip\)', ''),
    (r'This is the current text of this Virtual Original card \(Remaster text\)\.', 'This is the current text (Remaster).'),
    (r'This is the current \(Remaster\) text of this Virtual Original card\.', 'This is the current text (Remaster).'),
]]

def _mask(s):
    store = []
    def put(a, b):
        def f(m):
            store.append(m.group(0)); return '%s%d%s' % (a, len(store)-1, b)
        return f
    s = re.sub(r'<!--.*?-->|<blockquote.*?</blockquote>|<gallery.*?</gallery>|<span[^>]*>.*?</span>|<table.*?</table>|\{\|.*?\n\|\}', put('\x07', '\x08'), s, flags=re.S)
    s = re.sub(r'<ref[^>/]*/>|<ref[^>]*>.*?</ref>', put('\x01', '\x02'), s, flags=re.S)
    while True:
        n = re.sub(r'“[^“”]*”', put('\x03', '\x04'), s)
        if n == s: break
        s = n
    s = re.sub(r'\[\[[^\[\]]*\]\]', put('\x05', '\x06'), s)
    return s, store

def _unmask(s, store):
    while True:
        n = re.sub('[\x01\x03\x05\x07](\\d+)[\x02\x04\x06\x08]', lambda m: store[int(m.group(1))], s)
        if n == s: return s
        s = n

_OPEN = _rx(r"^\* '''[^\n]*?<R>(?:<R>)*")
_OPEN2 = _rx(r"^\* '''[^\n]*?(?:<Q>|[.](?= |$))")

def _apply(rules, s):
    for rx, rep in rules: s = rx.sub(rep, s)
    return s

def _other_versions(line, store, rest):
    """drop the lead list of versions when every link in it is also in a version bullet; keep which one is current"""
    def f(m):
        body = m.group(0)
        items = re.findall('(\x05\\d+\x06|this page)([^\x05]*)', body)
        for tok, tail in items:
            if tok[0] == '\x05' and store[int(tok[1:-1])].split('|')[0].rstrip(']') not in rest: return body
        cur = [(t, re.search(r'PC-E\d+', tail)) for t, tail in items if 'the current text' in tail]
        if 'he current text is' in line.replace(body, '') or 'is the current text' in line.replace(body, ''): return ''
        if cur and cur[0][0] != 'this page':
            return ' The current text is %s%s.' % (cur[0][0], ' (%s)' % cur[0][1].group(0) if cur[0][1] else '')
        if cur: return ' It is the current text.'
        return ''
    line = re.sub(_rx(r" ?(?:Versions in date order|Other versions|Other errata versions): (?:(?:'''this page'''|<L>|, | and |; |<P>| )+)\.").pattern, f, line)
    return line

def _history(v):
    m, store = _mask(v)
    lines = m.split('\n')
    full = [_unmask(l, store) for l in lines]
    bullets = '\n'.join(l for l in full if l.startswith("* '''"))
    out = []
    for l in lines:
        if l.startswith("* '''"):
            o = _OPEN.match(l) or _OPEN2.match(l)
            i = o.end() if o else 0
            head, tail = l[:i], l[i:]
            if not o: out.append(l); continue
            # rules may look back at the ref that ends the opening
            k = re.search('\x01\\d+\x02$', head)
            pre = k.group(0) if k else ''
            t = _apply(RULES_LAST, _apply(RULES_EH + RULES_X, pre + tail))
            out.append(head[:len(head)-len(pre)] + t if t.startswith(pre) else l)
        else:
            n = _apply(RULES_LAST, _apply(RULES_EH + RULES_X, l))
            n = _other_versions(n, store, bullets)
            if n != l: n = n.lstrip(' ')
            out.append(n)
    s = '\n'.join(out)
    def once(l):
        if ' It is the current text.' in l and not l.startswith('*'):
            i = l.find(' It is the current text.')
            if 'the current text' in l[:i]: l = l.replace(' It is the current text.', '')
        return l
    s = '\n'.join(once(l) for l in s.split('\n'))
    # one caveat per page, one statement of each stock fact per bullet group
    for stock in (GEN, GEN2, TXT):
        i = s.find(stock)
        if i >= 0: s = s[:i+len(stock)] + s[i+len(stock):].replace(' '+stock, '')
    i = s.find(CAV)
    if i >= 0: s = s[:i+len(CAV)] + s[i+len(CAV):].replace(' '+CAV, '')
    if CAV in s: s = s.replace('(server upload date; the image may be older)', '(server upload date)')
    return _unmask(s, store)

def _plain(v, rules):
    m, store = _mask(v)
    n = _apply(rules, m)
    old = set(m.split('\n'))
    n = '\n'.join(l if l in old else l.lstrip(' ') for l in n.split('\n'))
    return _unmask(n, store) if n != m else v

def transform(title, text):
    if '{{Card' not in text or not re.search(r'^\|\s*era\s*=.*Virtual (?:Legacy|Original)', text, re.M): return text
    parts = re.split(r'(\n\|[a-z_0-9]+=)', text)
    gid = re.search(r'\n\|gemp_id=\s*([\w]+)\s*(?=\n)', text)
    for i in range(1, len(parts), 2):
        f = parts[i][2:-1]
        if f not in FIELDS: continue
        v, after = parts[i+1], ''
        if i+2 >= len(parts):
            j = v.find('\n}}')
            if j < 0: continue
            v, after = v[:j], v[j:]
        if f in ('errata_history', 'extra_sections'): n = _history(v)
        elif f == 'notes': n = _history(_plain(v, RULES_NOTES)).rstrip(' ') if v.strip() else v
        elif f == 'hatnote':
            n = _plain(re.sub(r'\(Remastered (\d+)\)\|later issuer wording\]\]', r'(Remastered \1)|Remastered (\1)]]', v), RULES_HAT)
            if gid: n = re.sub(r' ?Code OVS\w+ · GEMP id %s\.' % re.escape(gid.group(1)), '', n)
        else: n = re.sub(r'^Game text transcribed from DefensiveShields\.pdf slip \(IA Wayback\)\. Official text as of December 4, 2006\.', 'Official text as of 4 December 2006.', v)
        parts[i+1] = n + after
    out = ''.join(parts)
    return out.replace('* This card has published mistakes listed on the [[Remaster changes list]] for a future remaster.', '* The published card has mistakes: see the [[Remaster changes list]].')
