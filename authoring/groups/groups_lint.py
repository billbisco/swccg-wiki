'''Check the live group rows, tables and links against card data.   CH_DATA=<inputs> python3 groups_lint.py      exit 1 on drift
Regenerates both halves (weapons and devices; starships, vehicles and creatures) in a temporary copy, then compares the
live wiki with them (weapons/lint.py). Reads the wiki signed out, one request a second; changes nothing.'''
import os, sys, shutil, subprocess, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
def main():
    tmp = tempfile.mkdtemp(prefix='groups-lint-')
    env = dict(os.environ, CH_TOOLS=os.path.join(HERE, '..', 'characteristics'), PYTHONDONTWRITEBYTECODE='1')
    try:
        for d in ('weapons', 'ships'): shutil.copytree(os.path.join(HERE, d), os.path.join(tmp, d))
        def run(d, *a):
            r = subprocess.run([sys.executable, *a], cwd=os.path.join(tmp, d), env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            if r.returncode not in (0, 1) or 'Traceback (most recent call last)' in r.stderr: sys.stderr.write(r.stderr[-1500:]); sys.exit(2)
            return r
        run('ships/src', 'gout.py', '../out'); run('weapons', 'build.py')
        r = run('weapons', 'lint.py'); print(r.stdout.strip()); return r.returncode
    finally: shutil.rmtree(tmp, ignore_errors=True)
if __name__ == '__main__': sys.exit(main())
