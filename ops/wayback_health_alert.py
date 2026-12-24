"""Archive Droid stall alarm (swccg-guild/work#1359 G, 24 Dec 2026).

From 15 to 24 Dec 2026 one URL (x.com/Khalman) opened the provider-wide
circuit on almost every healthy run, about 80% of runs ended in cooldown,
promotion sat at cap=0 and verified captures fell from ~500 to ~30 a day.
Nobody was told. This check runs at the end of every worker run (no new timer)
and sends a phone alert through the existing ntfy helper used by the #1264
down alerts, when:

* verified_low:   fewer than WAYBACK_ALERT_VERIFIED_MIN captures were verified
                  in the last 24 h while work is waiting;
* cooldown_share: more than WAYBACK_ALERT_COOLDOWN_PCT % of the last 6 h was
                  spent in cooldown (needs at least 10 runs). Measured in time:
                  a paused run ends in seconds and a working one takes 12
                  minutes, so a run count called 100 minutes of cooldown 75%;
* repeat_url:     one URL met 3 or more circuit openings in 6 h;
* promotion_stuck: priority work waited for 24 h with nothing promoted.

Each alert is sent at most once per ALERT_REPEAT_S while it holds, and a
"cleared" note follows when it stops. State: alert-history.json in the
worker's control directory. Never raises into the worker; never prints
credentials (the helper reads its own topic file).
"""
from __future__ import annotations

import json
import os
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

NOTIFY_DEFAULT = "/usr/local/sbin/swccg-ntfy-send"
STATE = "alert-history.json"
HISTORY_KEEP_S = 48 * 3600
ALERT_REPEAT_S = 12 * 3600
WINDOW_S = 6 * 3600
MIN_RUNS = 10
GAP_MAX_S = 30 * 60
REPEAT_URL_OPENINGS = 3
PROMOTION_STUCK_S = 24 * 3600


def _env_num(name, default):
    try:
        return float(os.environ.get(name) or default)
    except ValueError:
        return float(default)


def thresholds():
    return {"verified_min": _env_num("WAYBACK_ALERT_VERIFIED_MIN", 30),
            "cooldown_pct": _env_num("WAYBACK_ALERT_COOLDOWN_PCT", 60)}


def _parse(value):
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
    except (TypeError, ValueError):
        return None


def _load(directory: Path) -> dict:
    try:
        data = json.loads((directory / STATE).read_text(encoding="utf-8"))
        if isinstance(data, dict) and data.get("schema") == 1:
            return data
    except (OSError, ValueError):
        pass
    return {"schema": 1, "runs": [], "alerts": {}, "last_promoted_at": None}


def _save(directory: Path, data: dict) -> None:
    path = directory / STATE
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, sort_keys=True), encoding="utf-8")
    os.replace(tmp, path)


def record_run(data: dict, *, now: float, outcome: str, promotion: dict | None) -> None:
    data["runs"] = [r for r in data.get("runs", []) if now - r.get("at", 0) <= HISTORY_KEEP_S][-2000:]
    data["runs"].append({"at": now, "outcome": outcome})
    promotion = promotion or {}
    if promotion.get("promoted", 0) or promotion.get("priority_promoted", 0):
        data["last_promoted_at"] = now
    if promotion.get("priority_waiting", 0):
        data.setdefault("priority_waiting_since", now)
    else:
        data.pop("priority_waiting_since", None)


def cooldown_time(runs: list[dict], now: float) -> tuple[float, float]:
    """(paused, total) seconds in the window. Each gap between two run ends
    belongs to the run that closes it; a gap over GAP_MAX_S counts as that much."""
    ends = sorted((r for r in runs if now - r.get("at", 0) <= WINDOW_S), key=lambda r: r["at"])
    paused = total = 0.0
    for before, run in zip(ends, ends[1:]):
        gap = min(GAP_MAX_S, run["at"] - before["at"])
        total += gap
        paused += gap if run.get("outcome") == "paused" else 0.0
    return paused, total


def evaluate(data: dict, done: dict, control_state: dict, *, now: float, limits: dict | None = None,
             work_waiting: bool = True) -> dict[str, str]:
    """key -> one-line finding for every alarm that holds now."""
    limits = limits or thresholds()
    found = {}
    verified = 0
    for e in done.values():
        if isinstance(e, dict) and e.get("status") == "verified":
            at = _parse(e.get("last")) or _parse((e.get("verify") or {}).get("at"))
            if at is not None and now - at <= 86400:
                verified += 1
    if verified < limits["verified_min"] and work_waiting:
        found["verified_low"] = (f"only {verified} captures verified in the last 24 h "
                                 f"(alarm below {limits['verified_min']:.0f}) while work is waiting")
    recent = [r for r in data.get("runs", []) if now - r.get("at", 0) <= WINDOW_S]
    paused, total = cooldown_time(recent, now)
    if len(recent) >= MIN_RUNS and total and 100.0 * paused / total > limits["cooldown_pct"]:
        found["cooldown_share"] = (f"{100.0 * paused / total:.0f}% of the last 6 h was spent in cooldown "
                                   f"({paused / 60:.0f} of {total / 60:.0f} min, {len(recent)} runs; "
                                   f"alarm above {limits['cooldown_pct']:.0f}%)")
    per_url = {}
    for o in control_state.get("circuit_openings", []) or []:
        if isinstance(o, dict) and now - o.get("at", 0) <= WINDOW_S and o.get("url"):
            per_url[o["url"]] = per_url.get(o["url"], 0) + 1
    worst = max(per_url.items(), key=lambda kv: kv[1], default=None)
    if worst and worst[1] >= REPEAT_URL_OPENINGS:
        found["repeat_url"] = f"{worst[0]} met {worst[1]} provider circuit openings in 6 h"
    since = data.get("priority_waiting_since")
    last = data.get("last_promoted_at")
    if since is not None and now - max(since, last or 0) >= PROMOTION_STUCK_S:
        found["promotion_stuck"] = "priority approvals have waited 24 h with nothing promoted"
    return found


def notify(subject: str, body: str) -> bool:
    helper = os.environ.get("WAYBACK_ALERT_NOTIFY", NOTIFY_DEFAULT)
    if not os.access(helper, os.X_OK):
        print("WAYBACK-ALERT no notify helper; logged only", flush=True)
        return False
    try:
        subprocess.run([helper, subject], input=body.encode("utf-8"), timeout=30, check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except (OSError, subprocess.SubprocessError) as error:
        print("WAYBACK-ALERT notify failed", type(error).__name__, flush=True)
        return False


def check(directory, done: dict, control_state: dict, *, outcome: str, promotion: dict | None = None,
          now: float | None = None, send=notify, work_waiting: bool = True) -> dict:
    """Record this run and raise/clear alarms. Returns {"active": [...], "sent": [...]}. Never raises."""
    try:
        directory = Path(directory)
        now = time.time() if now is None else now
        data = _load(directory)
        record_run(data, now=now, outcome=outcome, promotion=promotion)
        found = evaluate(data, done, control_state, now=now, work_waiting=work_waiting)
        alerts = data.setdefault("alerts", {})
        sent = []
        for key, line in found.items():
            prev = alerts.get(key) or {}
            if not prev.get("active") or now - prev.get("sent_at", 0) >= ALERT_REPEAT_S:
                body = (f"{line}.\n\nArchive Droid on gemp; status page "
                        "https://swccg.com/admin/operations/archive-droid/ ; journalctl -u swccg-wayback. "
                        "Runbook: swccg-guild/work#1359 and ai-team-skills shared/swccg-wiki/archiving.md "
                        "(Archive Droid health alarm).")
                if send(f"Archive Droid: {key.replace('_', ' ')}", body):
                    sent.append(key)
                alerts[key] = {"active": True, "since": prev.get("since") if prev.get("active") else now,
                               "sent_at": now, "line": line}
            else:
                alerts[key] = dict(prev, line=line)
            print("WAYBACK-ALERT", key, "|", line, flush=True)
        for key, prev in list(alerts.items()):
            if prev.get("active") and key not in found:
                send(f"Archive Droid: {key.replace('_', ' ')} cleared", f"Cleared: {prev.get('line', key)}.")
                alerts[key] = {"active": False, "cleared_at": now}
                print("WAYBACK-ALERT cleared", key, flush=True)
        _save(directory, data)
        return {"active": sorted(found), "sent": sent}
    except Exception as error:  # noqa: BLE001 - the alarm never stops the worker
        print("WAYBACK-ALERT-ERR", type(error).__name__, str(error)[:120], flush=True)
        return {"active": [], "sent": [], "error": type(error).__name__}
