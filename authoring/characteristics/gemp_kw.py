# Usage: python3 gemp_kw.py <swccg-gemp>/src/gemp-swccg-cards/src/main/java data/gemp_kw.json  (swccg-guild/work#1571)
# gempId -> {title, side, keywords} from swccg-gemp card classes (Card<set>_<num>.java).
import os, re, json, sys
root = sys.argv[1]; out = {}
for dp, dn, fn in os.walk(root):
    for f in fn:
        m = re.match(r'Card(\d+)_(\d+)\.java$', f)
        if not m: continue
        s = open(os.path.join(dp, f), encoding='utf-8', errors='replace').read()
        gid = f"{m.group(1)}_{int(m.group(2))}"
        kws = set()
        for a in re.findall(r'addKeywords?\(([^;]*?)\);', s):
            kws |= set(re.findall(r'Keyword\.(\w+)', a))
        cond = set()
        # conditional / granted keywords (e.g. KeywordModifier on self)
        for a in re.findall(r'KeywordModifier\(([^;]*?)\)', s, re.S):
            cond |= set(re.findall(r'Keyword\.(\w+)', a))
        sd = re.search(r'super\(\s*Side\.(\w+)', s); ti = re.search(r'^\s*\*\s*Title:\s*(.+)$', s, re.M); ty = re.search(r'^\s*\*\s*Type:\s*(.+)$', s, re.M)
        out[gid] = dict(side=sd.group(1) if sd else None, title=ti.group(1).strip() if ti else None, type=ty.group(1).strip() if ty else None, kw=sorted(kws), mod=sorted(cond - kws), path=os.path.relpath(os.path.join(dp, f), root))
json.dump(out, open(sys.argv[2], 'w'), indent=0)
print(len(out))
