import re
def transform(title,t):
    t=t.replace('Games as the author describes them; margins are as stated in the report.\n\n','').replace('Games as the author describes them; margins are as stated in the report.\n','')
    m=re.search(r'^==+ *Discrepancies.*?(?=^==|\Z)',t,re.S|re.M)
    if m and 'tournament report)' in title:
        s=m.group(0); s2=re.sub(r"\bThe hub's","The event page's",s); s2=re.sub(r"\bthe hub's","the event page's",s2); s2=re.sub(r'\bThe hub\b','The event page',s2); s2=re.sub(r'\bthe hub\b','the event page',s2)
        s2=s2.replace('The List row gives','The [[List of SWCCG tournaments]] gives')
        t=t.replace(s,s2)
    return t
