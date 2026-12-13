import json
import subprocess
import sys
import unittest
from copy import deepcopy
from pathlib import Path

from scripts.flow.plan_maintenance import plan, unique

ROOT = Path(__file__).resolve().parents[1]


class MaintenanceTest(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((ROOT / "docs/examples/maintenance.json").read_text())
        self.pr, self.fix, self.ready = self.data["items"]

    def actions(self):
        return [(p["action"], p["lane"]) for p in plan(self.data, 1)["proposals"]]

    def test_pipeline(self):
        self.assertEqual(self.actions(), [("verify", "astra"), ("repair", "qwen"),
                                         ("review", "claude")])
        self.assertEqual(plan(self.data, 1), plan(dict(self.data, items=list(
            reversed(self.data["items"]))), 1))

    def test_repair_and_return(self):
        self.data["items"] = [self.ready]
        self.ready["vote"]["status"] = "changes"
        self.assertEqual(self.actions(), [("repair", "qwen")])
        self.ready["head"] = "c" * 40
        self.assertEqual(self.actions(), [("review", "claude")])

    def test_stale_vote(self):
        self.data["items"] = [self.ready]
        for field in ("base", "head"):
            self.ready["vote"][field] = "d" * 40
            self.assertEqual(self.actions(), [("review", "claude")])
            self.ready["vote"][field] = self.ready[field]

    def test_independence(self):
        for changes in (dict(authors=[]), dict(authors=["unknown"]),
                        dict(authors=["astra", "claude"]), dict(principals=[]),
                        dict(principals=["Athena-OMT"]), dict(ci="waiting"),
                        dict(ci="none"), dict(state="hold"), dict(state="pending")):
            self.data["items"] = [dict(self.ready, **changes)]
            self.assertEqual(self.actions(), [], changes)
        for changes in (dict(model="qwen"), dict(login="example-dev")):
            self.data["items"] = [dict(self.ready, vote=dict(self.ready["vote"], **changes))]
            self.assertEqual(self.actions(), [])

    def test_budget_and_busy(self):
        for lane in self.data["lanes"].values():
            original = lane.copy()
            for change in (dict(remaining=0), dict(remaining=None), dict(remaining=1),
                           dict(busy=True)):
                lane.update(change)
                self.assertEqual(len(self.actions()), 2)
                lane.update(original)

    def test_issue_priority_and_override(self):
        issue = dict(self.pr, id="OMT-Global/a#1", state="issue", ci="none",
                     head=self.pr["base"], authors=[], principals=[])
        self.data["items"] = [issue, self.fix]
        self.assertEqual(self.actions(), [("repair", "qwen")])
        issue["writer"] = "astra"
        self.assertEqual(self.actions(), [("repair", "qwen"), ("implement", "astra")])

    def test_repository_lock(self):
        self.pr["id"] = "OMT-Global/OTHER#1"
        self.fix["state"] = "pending"
        self.assertEqual(self.actions(), [("verify", "astra")])

    def test_uncertain_receipt_across_head_change(self):
        self.data["reservations"] = [self.pr["id"]]
        self.pr["head"] = "d" * 40
        self.assertNotIn(("review", "claude"), self.actions())
        self.data["reservations"] = ["OMT-Global/missing#1"]
        with self.assertRaises(ValueError):
            plan(self.data, 1)

    def test_bad_inputs(self):
        for change in (dict(observed=-300), dict(observed=2), dict(complete=False),
                       dict(complete=1), dict(extra=True), dict(lanes={}),
                       dict(items=[self.pr, self.pr]), dict(items=[dict(self.pr, head="abc")]),
                       dict(items=[dict(self.fix, writer="claude")]),
                       dict(items=[dict(self.pr, id="other/org#1")])):
            with self.assertRaises(ValueError):
                plan(dict(self.data, **change), 1)
        with self.assertRaises(ValueError):
            json.loads('{"busy":true,"busy":false}', object_pairs_hook=unique)
        for bad in (-1, False, "3", 1.0):
            data = deepcopy(self.data)
            data["lanes"]["astra"]["remaining"] = bad
            with self.assertRaises(ValueError):
                plan(data, 1)

    def test_cli_rejects_stale_example(self):
        result = subprocess.run([sys.executable, ROOT / "scripts/flow/plan_maintenance.py"],
                                input=json.dumps(self.data), capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
