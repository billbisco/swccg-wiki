import gzip,json
def rd(p=(__import__('os').environ['DECKS_DIR'] + '/raw.jsonl.gz')):
    seen=set()
    try:
        for l in gzip.open(p,'rt',encoding='utf-8'):
            r=json.loads(l)
            if r['page'] in seen: continue
            seen.add(r['page']); yield r
    except EOFError: pass
