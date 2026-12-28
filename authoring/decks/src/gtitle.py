"""GEMP's own title of a card article, for the link to "Find decks": the finder knows a card by GEMP's title, of any version and era."""
import json,re,unicodedata,collections
from pathlib import Path
def norm(t):return re.sub(r'[^a-z0-9]','',unicodedata.normalize('NFD',t.lower()).encode('ascii','ignore').decode().replace('&','and'))
def titles(src,names=True):
    """{(normalized title, side): GEMP's title} from the card classes; the constants of Title.java too. Of several spellings the one that most
    classes have, then the oldest set. Also {("=" + title, side): title} for each spelling:
    "Han Solo" and "Han... Solo" are two cards. names: also {("page", page): name} for the titles that two cards share, as the finder calls them
    ("Alter (Coruscant)", same_title.py)."""
    root=Path(src)/'src';const={};seen=collections.defaultdict(collections.Counter)
    for f in root.glob('**/common/Title.java'):const.update(re.findall(r'String\s+(\w+)\s*=\s*"((?:[^"\\]|\\.)*)"',f.read_text(encoding='utf-8')))
    F=root.glob('gemp-swccg-cards/src/main/java/com/gempukku/swccgo/cards/set*/*/Card*.java')
    for f in sorted(F,key=lambda f:(int(re.sub(r'\D','',f.parts[-3]) or 0),f.name)):
        x=f.read_text(encoding='utf-8');side='Light' if '/light/' in str(f) else 'Dark'
        i=x.find('super(')
        if i<0:continue
        s=x[i:x.find(');',i)];m=re.search(r'"((?:[^"\\]|\\.)*)"|\bTitle\.(\w+)',s)
        if not m:continue
        t=m[1].replace('\\"','"').replace("\\'","'") if m[1] is not None else const.get(m[2])
        if t:seen[norm(t),side][t]+=1
    out={k:max(c,key=c.get) for k,c in seen.items()}   # of equal numbers max takes the first
    out.update({('='+t,side):t for (n,side),c in seen.items() for t in c})
    f=root/'gemp-swccg-server/src/main/resources/same-title-cards.json'
    if names and f.exists():out.update({('page',p):o['name'] for o in json.loads(f.read_text(encoding='utf-8')) for p in o['pages']})
    return out
def forms(page):
    t=re.sub(r'\s*\(V\)','',page);yield t
    f=t.split(' / ')[0];yield f
    while True:
        g=re.sub(r'\s*\([^()]*(?:\([^()]*\)[^()]*)*\)$','',f)
        if g==f:break
        f=g;yield f
def gemp_title(page,side,T):
    if ('page',page) in T:return T['page',page]
    for f in forms(page):
        for k in ('='+f,norm(f)):
            if (k,side) in T:return T[k,side]
