import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import offline_guard  # noqa: F401  hermetic: fixture keys, loopback-only sockets
import copy
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "ops"), str(ROOT / "tests")]
from test_preservation_registration import fixture
import test_preservation_registration as contract_fixtures
from preservation_contracts import source_backup_subject
from preservation_registry import register, atomic_json, export_records, SERVER_OWNER
from preservation_owner_receipts import store_event
import preservation_policy as policy


class PolicyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.registry = Path(tmp.name) / "registry"

    def add(self, title, *, ready=True, ticket=410, reason=None, generation=0, snapshot=False, evidence=True):
        request = fixture(title=title, ready=ready)
        if snapshot:
            request["source"] = contract_fixtures.BackupContractTests().snapshot_source()
            backup = copy.deepcopy(request["backup_receipt"])
            backup["subject"] = source_backup_subject(request["source"])
            request["source_backup_receipt"] = backup
        if not evidence:
            request["source"]["checked_evidence"] = {"path": "", "sha256": "not-a-hash"}
        if ticket is None:
            request["approval_scope"] = {"publication_ticket": 386}
        else:
            request["approval_scope"]["ticket"] = ticket
        if reason:
            request["readiness"]["reason"] = reason
        request["generation"] = generation
        return register(self.registry, request)["object_id"], request

    def test_ticket_number_forms(self):
        self.assertEqual(policy.ticket_number(1359), 1359)
        self.assertEqual(policy.ticket_number("#382"), 382)
        self.assertEqual(policy.ticket_number("1310"), 1310)
        self.assertEqual(policy.ticket_number("https://github.com/swccg-guild/work/issues/1359"), 1359)
        for bad in (None, True, 0, -3, "", "n/a", "PR 12", "https://github.com/other/repo/issues/5"):
            self.assertIsNone(policy.ticket_number(bad), bad)

    def test_ready_with_ticket_is_approved_others_stay_out(self):
        good, _ = self.add("File:good.png", ticket=1310)
        url_ticket, _ = self.add("File:url.png", ticket="https://github.com/swccg-guild/work/issues/1246")
        none, _ = self.add("File:none.png", ticket=None)
        unready, _ = self.add("File:unready.png", ready=False, evidence=False)
        held, _ = self.add("File:held.png", ready=False, reason=policy.HOLD_MARK + "; do not submit")
        explicit, _ = self.add("File:explicit.png", ticket=611)
        result = policy.apply(self.registry, {explicit}, seconds_left=3600, now=1000.0)
        log = policy.load_log(self.registry)
        self.assertEqual(set(log), {good, url_ticket})
        self.assertEqual(log[good]["ticket"], 1310)
        self.assertEqual(log[url_ticket]["ticket"], 1246)
        self.assertEqual(result["new"], 2)
        self.assertEqual(result["new_by_ticket"], {1310: 1, 1246: 1})
        self.assertEqual(result["window"], {good, url_ticket})
        self.assertNotIn(explicit, result["window"])
        flagged = json.loads((self.registry / policy.FLAGGED_NAME).read_text())
        self.assertEqual(flagged["no_ticket"], 1)
        self.assertEqual(flagged["no_ticket_object_ids"], [none])
        self.assertEqual(flagged["counts"]["held"], 1)
        self.assertEqual(flagged["counts"]["not-ready"], 1)
        self.assertNotIn(held, log)
        self.assertNotIn(unready, log)
        # approved-objects.json is never written by the policy.
        self.assertFalse((self.registry / "approved-objects.json").exists())

    def test_log_is_append_only_and_scan_is_hourly(self):
        first, _ = self.add("File:first.png")
        policy.apply(self.registry, set(), seconds_left=3600, now=1000.0)
        before = (self.registry / policy.LOG_NAME).read_text()
        second, _ = self.add("File:second.png")
        r = policy.apply(self.registry, set(), seconds_left=3600, now=1000.0 + 60)
        self.assertFalse(r["scanned"])
        self.assertEqual(r["window"], {first})
        r = policy.apply(self.registry, set(), seconds_left=3600, now=1000.0 + policy.SCAN_INTERVAL_S)
        self.assertTrue(r["scanned"])
        after = (self.registry / policy.LOG_NAME).read_text()
        self.assertTrue(after.startswith(before))
        self.assertEqual(r["window"], {first, second})
        # No scan near the end of a run.
        third, _ = self.add("File:third.png")
        r = policy.apply(self.registry, set(), seconds_left=60, now=1000.0 + 3 * policy.SCAN_INTERVAL_S)
        self.assertFalse(r["scanned"])
        self.assertNotIn(third, r["window"])

    def test_window_drops_verified_held_later_and_respects_cap(self):
        a, req_a = self.add("File:a.png")
        b, _ = self.add("File:b.png")
        c, _ = self.add("File:c.png")
        policy.apply(self.registry, set(), seconds_left=3600, now=1000.0)
        # A later held observation of b takes it out of the window.
        self.add("File:b.png", ready=False, reason=policy.HOLD_MARK, generation=1)
        # A verified owner event takes a payload out (all fixtures share one payload here,
        # so check with a cap instead and a fresh registry for the verified case).
        r = policy.window(self.registry, policy.load_log(self.registry), set(), cap=1)
        self.assertEqual(len(r), 1)
        r = policy.window(self.registry, policy.load_log(self.registry), set(), cap=10)
        self.assertEqual(r, {a, c})
        store_event(self.registry, {"schema_version": 1, "job_id": "payload:" + req_a["source"]["sha256"],
                                    "source_sha256": req_a["source"]["sha256"],
                                    "source_bytes": req_a["source"]["bytes"],
                                    "approved_object_ids": [a], "state": "verified",
                                    "reason": "test", "owner": SERVER_OWNER})
        r = policy.window(self.registry, policy.load_log(self.registry), set(), cap=10)
        self.assertEqual(r, set())  # shared payload verified
        r = policy.apply(self.registry, set(), seconds_left=3600, now=1000.0 + 10)
        self.assertEqual(r["cap"], policy.MAX_ALLOWED)

    def test_awaiting_stage_owner_staged_items_with_ticket_are_approved(self):
        # #410/#386 deadlock: decide() approved only ready objects and the owner
        # stages only approved ones, so these could never move.
        snap, req = self.add("File:snap.png", ready=False, snapshot=True, ticket=386)
        orig, _ = self.add("File:orig.png", ready=False, ticket="https://github.com/swccg-guild/work/issues/597")
        rows = {row["object_id"]: row["state"] for row in export_records(self.registry)["objects"]}
        self.assertEqual(rows, {snap: "awaiting_stage", orig: "awaiting_stage"})
        self.assertEqual(policy.decide(self.registry, snap, req), ("approve", 386))
        result = policy.apply(self.registry, set(), seconds_left=3600, now=1000.0)
        log = policy.load_log(self.registry)
        self.assertEqual(set(log), {snap, orig})
        self.assertEqual(log[snap]["state"], "awaiting_stage")
        self.assertEqual(log[orig]["ticket"], 597)
        self.assertEqual(result["window"], {snap, orig})
        self.assertEqual(result["new_by_ticket"], {386: 1, 597: 1})
        self.assertFalse((self.registry / "approved-objects.json").exists())

    def test_awaiting_stage_keeps_every_other_gate(self):
        no_evidence, _ = self.add("File:noev.png", ready=False, snapshot=True, evidence=False)
        no_ticket, _ = self.add("File:noticket.png", ready=False, snapshot=True, ticket=None)
        held, _ = self.add("File:held.png", ready=False, snapshot=True,
                           reason=policy.HOLD_MARK + "; do not submit")
        # A snapshot whose source backup was not independently read back is awaiting_backup.
        request = fixture(title="File:nobackup.png", ready=False)
        request["source"] = contract_fixtures.BackupContractTests().snapshot_source()
        backup = copy.deepcopy(request["backup_receipt"])
        backup["subject"] = source_backup_subject(request["source"])
        backup["verification"]["independent"] = False
        request["source_backup_receipt"] = backup
        no_backup = register(self.registry, request)
        self.assertEqual("awaiting_backup", no_backup["state"])
        no_backup = no_backup["object_id"]
        result = policy.apply(self.registry, set(), seconds_left=3600, now=1000.0)
        self.assertEqual(policy.load_log(self.registry), {})
        self.assertEqual(result["window"], set())
        flagged = json.loads((self.registry / policy.FLAGGED_NAME).read_text())
        self.assertEqual(flagged["counts"], {"not-ready": 2, "stage-no-ticket": 1, "held": 1})
        # The ready no-ticket list (status page warning) is unchanged in meaning.
        self.assertEqual(flagged["no_ticket"], 0)
        self.assertEqual(flagged["no_ticket_object_ids"], [])
        for oid in (no_evidence, no_ticket, held, no_backup):
            self.assertNotIn(oid, result["window"])
        # Native mirrors keep their separate maintenance allowance.
        native = dict(contract_fixtures.BackupContractTests().snapshot_source(),
                      representation="checked_byte_identical_native_mirror")
        self.assertFalse(policy.owner_stageable(native))
        self.assertTrue(policy.owner_stageable(contract_fixtures.BackupContractTests().snapshot_source()))

    def test_suppressed_awaiting_stage_is_not_approved(self):
        oid, request = self.add("File:gone.png", ready=False, snapshot=True)
        with mock.patch.object(policy, "suppressed_source", return_value=True):
            self.assertEqual(policy.decide(self.registry, oid, request), ("suppressed", None))

    def test_worker_hook_falls_back_on_error(self):
        import wayback_worker as worker
        control = SimpleNamespace(directory=self.registry.parent)
        a, _ = self.add("File:hook.png")
        out = io.StringIO()
        with mock.patch("sys.stdout", out):
            got = worker.ticket_policy_window(control, set(), worker.time.monotonic() + 3600)
        self.assertEqual(got, {a})
        self.assertIn("policy-approval: scanned=True new=1 tickets=#410:1", out.getvalue())
        with mock.patch.object(policy, "apply", side_effect=RuntimeError("x")), mock.patch("sys.stdout", io.StringIO()):
            self.assertEqual(worker.ticket_policy_window(control, set(), worker.time.monotonic() + 3600), set())


if __name__ == "__main__":
    unittest.main()
