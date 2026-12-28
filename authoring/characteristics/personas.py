'''Refresh personas.json (page -> personas) from the live Template:Card persona/data buckets.  python3 personas.py'''
import os, re, json
from wkq import q
T = ['Template:Card persona/data/' + x for x in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0']
o = {}
for p in q(action='query', prop='revisions', rvprop='content', rvslots='main', titles='|'.join(T))['query']['pages'].values():
    if 'revisions' not in p: continue
    cur = []
    for ln in p['revisions'][0]['slots']['main']['*'].split('<noinclude>')[0].split('\n'):
        m = re.match(r'^\|(.*?)(?:=\{\{Card persona row\|(.*?)\}\})?$', ln)
        if not m or m.group(1).startswith('#default'): continue
        cur.append(m.group(1).replace('{{=}}', '='))
        if m.group(2): o.update({x: m.group(2).split('|') for x in cur}); cur = []
json.dump(o, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'personas.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
print(len(o), 'pages')
