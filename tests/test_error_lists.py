'''The daily error lists: empty lists give 0, a title on a list gives 1 and is named, a stored list stops the check.'''
import importlib.util, io, pathlib, sys, types, contextlib
import pytest
F = pathlib.Path(__file__).resolve().parents[1] / 'authoring/error_lists/error_lists.py'

def run(cats=None, lists=None, there=(), cached=None):
    cats, lists = cats or {}, lists or {}
    def q(**k):
        if k.get('list') == 'categorymembers': return {'query': {'categorymembers': [{'title': t} for t in cats.get(k['cmtitle'][9:], [])]}}
        if k.get('list') == 'querypage':
            r = {'results': [{'title': t, 'value': n} for t, n in lists.get(k['qppage'], [])][int(k.get('qpoffset', 0)):][:500]}
            return {'query': {'querypage': {**r, **({'cached': True} if cached else {})}}}
        return {'query': {'pages': [{'title': t, **({} if t in there else {'missing': True})} for t in k['titles'].split('|')]}}
    m = types.ModuleType('wkq'); m.q = q; sys.modules['wkq'] = m
    s = importlib.util.spec_from_file_location('error_lists', F); e = importlib.util.module_from_spec(s); s.loader.exec_module(e)
    o = io.StringIO()
    with contextlib.redirect_stdout(o): rc = e.main()
    return rc, o.getvalue()

def test_empty_lists(): assert run()[0] == 0
def test_main_page_is_fine(): assert run(lists={'Uncategorizedpages': [('Main Page', 0)]})[0] == 0
def test_reference_error_is_named():
    rc, o = run(cats={'Pages with reference errors': ['Tessek']}); assert rc == 1 and '  Tessek' in o
def test_page_made_meanwhile_is_no_finding(): assert run(lists={'Wantedcategories': [('Category:Hoth', 5)]}, there={'Category:Hoth'})[0] == 0
def test_missing_category(): assert run(lists={'Wantedcategories': [('Category:Nowhere', 5)]})[0] == 1
def test_many_missing_pages():
    assert run(lists={'Wantedpages': [('P%d' % i, 1) for i in range(200)]})[0] == 0
    assert run(lists={'Wantedpages': [('P%d' % i, 1) for i in range(700)]})[0] == 1
def test_stored_list_stops():
    with pytest.raises(RuntimeError): run(cached=True)
