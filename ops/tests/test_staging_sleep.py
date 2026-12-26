"""ops/server/staging.sh with stand-ins for docker, curl and systemctl."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "server/staging.sh"
DOCKER = """#!/bin/bash
cd "$FAKE"; verb=$1; shift
case $verb in
  start|stop) for c; do case $c in swccg_*) echo "$verb $c" >> log; [ $verb = start ] && touch "up-$c" || rm -f "up-$c";; esac; done;;
  inspect) case "$*" in *Health*) echo healthy; echo healthy;; *) [ -e up-swccg_wiki_staging ] && echo true || echo false;; esac;;
esac
"""


@unittest.skipIf(os.name == "nt", "a server script")
class Staging(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(); self.addCleanup(temporary.cleanup)
        self.fake = Path(temporary.name)
        for name, text in (("docker", DOCKER), ("sleep", "#!/bin/bash\n"), ("systemctl", '#!/bin/bash\necho "$*" >> "$FAKE/log"\n'),
                           ("curl", '#!/bin/bash\n[ -e "$FAKE/up-swccg_wiki_staging" ] && [ ! -e "$FAKE/broken" ]\n')):
            (self.fake / name).write_text(text); (self.fake / name).chmod(0o755)

    def run_step(self, step, status=0):
        (self.fake / "log").write_text("")
        done = subprocess.run(["bash", str(SCRIPT), step], text=True, capture_output=True,
                              env={**os.environ, "FAKE": str(self.fake), "PATH": f"{self.fake}:{os.environ['PATH']}"})
        self.assertEqual(status, done.returncode, done.stdout + done.stderr)
        return (self.fake / "log").read_text().split("\n")[:-1]

    WAKE = ["start swccg_wiki_staging_db", "start swccg_gemp_staging_db", "start swccg_gempauth_staging", "start swccg_wiki_staging",
            "start swccg-ip30.service"]
    SLEEP = ["stop swccg_gempauth_staging", "stop swccg_wiki_staging", "stop swccg_wiki_staging_db", "stop swccg_gemp_staging_db"]

    def test_wake_sleep_and_the_weekly_tidy(self):
        self.assertEqual(self.WAKE + self.SLEEP, self.run_step("tidy"))
        self.assertEqual(self.WAKE, self.run_step("wake"))
        self.assertEqual([], self.run_step("tidy"))   # somebody tests: left alone
        self.assertEqual(self.SLEEP, self.run_step("sleep"))

    def test_a_wiki_that_does_not_answer_is_said(self):
        (self.fake / "broken").touch()
        self.run_step("wake", status=1)


if __name__ == "__main__":
    unittest.main()
