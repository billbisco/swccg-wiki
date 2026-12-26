#!/bin/bash
# The staging wiki (test.swccg.com/wiki/) and what belongs to it, asleep when nobody tests. Nothing is deleted.
#   swccg-staging wake      starts it and waits until the wiki answers
#   swccg-staging sleep     stops it; it stays asleep after a restart of the server
#   swccg-staging status
#   swccg-staging tidy      weekly timer: a sleeping staging is woken, old IP addresses are blanked, and it sleeps again
# Not part of it: GEMP's Test (test.swccg.com itself) and its database.
set -euo pipefail
DATABASES="swccg_wiki_staging_db swccg_gemp_staging_db"
PROGRAMS="swccg_gempauth_staging swccg_wiki_staging"
PAGE=http://127.0.0.1:17013/index.php?title=Main_Page

awake() { [ "$(docker inspect -f '{{.State.Running}}' swccg_wiki_staging)" = true ]; }
blank_addresses() { systemctl start swccg-ip30.service; }   # the hourly job skips databases that sleep
wake() {
  docker start $DATABASES > /dev/null
  for _ in $(seq 60); do
    [ "$(docker inspect -f '{{.State.Health.Status}}' $DATABASES | sort -u)" = healthy ] && break; sleep 2
  done
  docker start $PROGRAMS > /dev/null
  for _ in $(seq 60); do
    if curl -fsS -m 10 -o /dev/null "$PAGE" 2>/dev/null; then blank_addresses; echo "staging is awake: https://test.swccg.com/wiki/Main_Page"; return; fi
    sleep 2
  done
  echo "staging does not answer; look at: docker logs swccg_wiki_staging" >&2; return 1
}
sleep_now() { docker stop -t 30 $PROGRAMS > /dev/null; docker stop -t 60 $DATABASES > /dev/null; echo "staging is asleep; wake it with: swccg-staging wake"; }

case "${1:-}" in
  wake) wake;;
  sleep) sleep_now;;
  status) docker ps -a --format '{{.Names}}: {{.Status}}' | grep -E "^($(echo $DATABASES $PROGRAMS | tr ' ' '|')):";;
  tidy) if awake; then echo "staging is awake; nothing to do"; else wake; sleep_now; fi;;
  *) sed -n 2,7p "$0"; exit 2;;
esac
