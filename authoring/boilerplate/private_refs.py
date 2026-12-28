"""Take private tracker references out of wiki text. f(text) -> text, safe to run twice.
Run on 24 December 2026 over about 11,900 Talk, File and user pages. A result that still holds @@ needs a new rule: do not save it."""
import re
U=r'https?://github\.com/swccg-guild/work(?:/(?:issues|pull|blob|tree|commit)/[^\s\]|)]+)?'
R=r"(?:<code>)?(?:\[" + U + r"\s+[^\]]*\]|" + U + r"|swccg-guild/work(?:#\d+)?|swccg-guild)(?:#\d+)?(?:</code>)?"
REF=r"(?:'*)" + R + r"(?:(?:\s*(?:,|/|&|and|;|–|-)\s*|\s+)(?:"+R+r"|#\d+|\["+U+r"[^\]]*\]))*(?:'*)"
B=r"(?:\[\[)?@@(?:\]\])?"
H=[
(r" ?The pattern table is in the ticket's evidence \(evidence/1525/pattern-table\.tsv\)\.?",""),
(r"GEMP ids with no GEMP class are @@; GEMP wording that differs from every wiki version is @@","GEMP ids with no GEMP class, and GEMP wording that differs from every wiki version, are still to be checked"),
(r" \(@@, (\d+ \w+ \d{4})\)",r" (\1)"),
(r"(?m)^\* The ticket reference in the 9 November build entry[^\n]*\n",""),
(r"which @@ rules out \(R4, AC4\)","which the launch rule excludes"),
(r"Under investigation in the @@ context;","Still under investigation."),
(r" Pictures for the new rows: @@\.",""),
(r"\(Anything Goes only, backlog @@\)","(Anything Goes only)"),
(r" ?\((?:registered |snapshot queued |queued )?(?:for |under |rows from |part of |see |batch \d+ of )?#(?:\d{3}|1[0-7]\d\d)(?:(?:,| /| and| &)? ?#(?:\d{3}|1[0-7]\d\d))*(?:,? batch \d+[a-z]?)?\)(?! ?[—–-]+ added)",""),
(r"(?m)^(==.*?\([^()\n]*\d{4}), #\d{3,4}(?=\) ==)",r"\1"),
(r" Ticket #\d{3,4}\.",""),
(r",,",","),(r"(?<=[.)]) +(?= \[\[User)",""),
]
F0=[
(r" Made for @@ \((\d+ \w+ \d{4})\)\.",r" Made \1."),
(r" Made for @@\.",""),(r" \(@@, spec v\d+\)",""),
(r"(pages|Blueprint \w+)[,.] @@\.?",r"\1."),
(r"registered under \[\[@@\]\] for",r"registered for"),
(r"(\d{4}), @@: ",r"\1: "),(r"(\d{4}), @@\)",r"\1)"),(r" \(@@;\)",""),
(r" Pattern and sources: @@\.",""),(r"cards \(@@\)$",r"cards"),
]
G=[ # (pattern, replacement), in order, on text where each private reference is @@
(r"(?:'''Update, 8 December 2026 \(@@\):''')","'''Update, 8 December 2026:'''"),
(r" ?\((?:batch \d+[a-z]? of |rows of |part of |finding from |Ticket:? |see |ticket )?"+B+r"(?:,? (?:rows|part|for|batch) [^()\n]*|,? Q\d+| R\d+)?\)",""),
(r" ?\((?:@@ )?(?:rows )?(?:from|part of|follow-up to|policy|under) (?:@@|#\d+)(?:[,/ ]+#\d+)*\)",""),
(r"\((@@(?: [^();]*)?); ","("),
(r" ?Source and pattern: @@; the pattern table",r" The pattern table"),
(r" ?Source and pattern: @@[.;]?",""),
(r" ?Private backup: @@ commit [0-9a-f]+, evidence/\S+ \(sha256 ([^)]*)\)([.;]?)",r" SHA-256 \1\2"),
(r" ?Full table: @@ evidence/\d+\.?",""),
(r"(?m)^[*:' ]*(?:Source|Page created for|Part of|Ticket|Refs)?:? ?@@(?: follow-ups)?\.?\s*?\n",""),
(r"\s*\b(?:Source|Ticket|Refs|Investigation|Work ticket|Research and exact source/draft backups):? "+B+r"(?: \d{4})?(?=[.;]?(?:\s|$))[.;]?",""),
(r" ?(?:Recorded for|Part of) @@\."," "),
(r"(Recorded exception) for @@:",r"\1:"),
(r"the missing earlier date is tracked in @@","the earlier date is still missing"),
(r"a release date and printings without transcribed game text([^\n]*?) are @@",r"a release date and printings without transcribed game text\1 are still to be filled in"),
(r"(are|is) (?:left (?:for|to)|listed under|listed on|for) @@",r"\1 still to be done"),
(r"; left for @@","; still open"),(r"\(left for @@\)","(still open)"),
(r", (?:backed up|identified) in @@(?: for #\d+)?",""),
(r"(GEMP has no class with the other wording); noted for @@",r"\1"),
(r" under @@(?:,? ?(?:batch \d+[a-z]?|\(batch \d+[a-z]? of (?:@@|#\d+)[^()\n]*\)|\(part of #\d+\)|\(batch[^()\n]*\)))*",""),
(r" batch \d+(?= \(policy)",""),
(r", (?:the )?follow-up to(?: the)? #\d+(?: pilot)?",""),
(r"Added from @@","Added"),
(r"Per Bill's (?:answers|review of the live list) on @@",r"Per Bill's answers"),
(r"per the starting-Effect date rule of @@","per the starting-Effect date rule"),
(r", with the #\d+ checks",""),(r", with the checks of the #\d+ pilot and the launch rule in @@",", with the launch rule"),
(r" (?:rule|policy) in @@",lambda m:m[0].replace(' in @@','')),
(r"\bPer Bill \(@@; ?","Per Bill ("),
(r"(recorded|recorded centrally) in @@",r"\1"),
(r"; see @@(?=[.\s])",""),(r" See @@ for checked source bytes and evidence\.",""),
(r" ?, @@ (Q|R)\d+",""),(r" ?\(relayed(?: in)? @@[^()]*\)",""),
(r"(batch) \d+,? (?=of |with )",""),
(r"(?:,| ;|;|:)? (?:for|per|in|of|to|from|at|on|see|under|via|by) @@",""),
(r", @@(?=[,.)\]\s])",""),(r"; @@(?=[,.)\]\s])",""),
(r"(?<=[.!?]) @@\.",""),(r" @@(?= \[\[User)",""),
]
def f(x):
    y=re.sub(REF,'@@',x)
    for p,r in F0+G+H: y=re.sub(p,r,y)
    return y
