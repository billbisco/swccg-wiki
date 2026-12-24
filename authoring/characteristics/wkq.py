import sys,os
sys.path.insert(0, os.path.expanduser('~/mnt/.grok/claude-agent/1310-evidence/discord-work'))
import wk
def q(**k):
    k.pop('format',None)
    return wk.call(post=True, formatversion='1', **k) if False else _q(k)
def _q(k):
    import json, urllib.parse
    k = {"format":"json", **k}
    return json.loads(wk.raw(wk.API, urllib.parse.urlencode(k).encode()))
