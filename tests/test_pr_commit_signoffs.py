"""Exercise the hosted DCO command against real pull-request commit graphs."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
EVALUATOR = ROOT / "scripts/flow/evaluate_contribution.py"
SIGNOFF = "Signed-off-by: Flow Contributor <contributor@example.org>"
MERGE_REF = "refs/pull/173/merge"


class PullRequestCommitSignoffTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.repo = Path(temporary.name) / "repo"
        self.repo.mkdir()
        # Keep the caller's Git hooks, credentials and index out of the fixture.
        self.env = {
            "PATH": os.environ["PATH"],
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_AUTHOR_NAME": "Flow Contributor",
            "GIT_AUTHOR_EMAIL": "contributor@example.org",
            "GIT_COMMITTER_NAME": "Flow Contributor",
            "GIT_COMMITTER_EMAIL": "contributor@example.org",
        }
        self.git("init", "--quiet", "--template=", "--initial-branch=main")
        self.tree = self.git("write-tree")
        self.fork = self.commit("Shared history")

    def git(self, *args):
        return subprocess.run(
            ["git", *args], cwd=self.repo, env=self.env, check=True,
            capture_output=True, text=True,
        ).stdout.strip()

    def commit(self, subject, *parents, signed=False):
        args = ["commit-tree", self.tree, "-m", subject]
        for parent in parents:
            args.extend(["-p", parent])
        if signed:
            args.extend(["-m", SIGNOFF])
        return self.git(*args)

    def checkout_merge(self, *parents):
        synthetic_merge = self.commit("GitHub test merge", *parents)
        self.git("checkout", "--quiet", "--detach", synthetic_merge)
        return synthetic_merge

    def check(self, base, head, repo=None, *, merge_ref=MERGE_REF, merge_sha=None):
        repo = repo or self.repo
        if merge_sha is None:
            merge_sha = self.git("-C", str(repo), "rev-parse", "HEAD")
        return subprocess.run(
            [sys.executable, str(EVALUATOR), "--pr-dco", merge_ref, merge_sha, base, head],
            cwd=repo, env=self.env, capture_output=True, text=True,
        )

    def test_accepts_signed_contributions_from_checkout_of_unsigned_synthetic_merge(self):
        first = self.commit("First contribution", self.fork, signed=True)
        head = self.commit("Second contribution", first, signed=True)
        base = self.commit("Base advanced independently", self.fork)
        self.checkout_merge(base, head)

        result = self.check(base, head)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_reports_unsigned_interior_side_branch_and_merge_commits_with_signed_head(self):
        interior = self.commit("Unsigned interior commit", self.fork)
        first_parent = self.commit("Signed first parent", interior, signed=True)
        second_parent = self.commit("Unsigned side branch", self.fork)
        merge = self.commit("Unsigned contribution merge", first_parent, second_parent)
        head = self.commit("Signed tip", merge, signed=True)
        self.checkout_merge(self.fork, head)

        result = self.check(self.fork, head)
        self.assertNotEqual(result.returncode, 0)
        output = result.stdout + result.stderr
        self.assertIn(interior, output)
        self.assertIn(second_parent, output)
        self.assertIn(merge, output)

    def test_requires_full_event_ids_and_both_matching_parents_in_order(self):
        first = self.commit("First signed contribution", self.fork, signed=True)
        head = self.commit("Signed tip", first, signed=True)
        self.checkout_merge(self.fork, head)
        pairs = [
            (first, head), (self.fork, first), (head, self.fork),
            (self.fork[:12], head), (self.fork, "HEAD^2"), (self.fork, "f" * 40),
            (self.fork, ""), ("", head),
        ]
        for base, tip in pairs:
            with self.subTest(base=base, head=tip):
                self.assertNotEqual(self.check(base, tip).returncode, 0)
        extra = self.commit("Third parent", self.fork, signed=True)
        self.checkout_merge(self.fork, head, extra)
        self.assertNotEqual(self.check(self.fork, head).returncode, 0)
        self.assertNotEqual(self.check("", "").returncode, 0)

    def test_empty_payload_is_bound_to_the_triggering_merge_ref_and_sha(self):
        head = self.commit("Signed contribution", self.fork, signed=True)
        merge = self.checkout_merge(self.fork, head)
        other_merge = self.commit("Other merge with the same parents", self.fork, head)
        for sha in (other_merge, merge[:12], ""):
            with self.subTest(sha=sha):
                self.assertNotEqual(self.check("", "", merge_sha=sha).returncode, 0)
        for ref in ("refs/heads/main", "refs/pull/173/head", "refs/pull/x/merge", ""):
            with self.subTest(ref=ref):
                self.assertNotEqual(self.check("", "", merge_ref=ref).returncode, 0)

    def test_rejects_empty_range_when_checkout_parents_match(self):
        head = self.commit("Signed contribution", self.fork, signed=True)
        base = self.commit("Base already contains the contribution", head)
        self.checkout_merge(base, head)
        self.assertNotEqual(self.check(base, head).returncode, 0)

    def test_rejects_missing_interior_commit_in_otherwise_complete_checkout(self):
        interior = self.commit("Signed interior commit", self.fork, signed=True)
        head = self.commit("Signed tip", interior, signed=True)
        self.checkout_merge(self.fork, head)
        loose_object = self.repo / ".git/objects" / interior[:2] / interior[2:]
        loose_object.rename(self.repo.parent / "unavailable-object")
        self.assertNotEqual(self.check(self.fork, head).returncode, 0)

    def test_rejects_shallow_history_even_when_both_endpoint_objects_exist(self):
        hidden = self.commit("Unobserved unsigned contribution", self.fork)
        head = self.commit("Signed tip", hidden, signed=True)
        synthetic_merge = self.checkout_merge(self.fork, head)
        self.git("update-ref", "refs/heads/main", synthetic_merge)
        shallow = self.repo.parent / "shallow"
        self.git("clone", "--quiet", "--branch", "main", "--depth=2", self.repo.as_uri(), str(shallow))
        parents = self.git("-C", str(shallow), "rev-list", "--parents", "-1", "HEAD").split()
        self.assertEqual(parents, [synthetic_merge, self.fork, head])
        with self.assertRaises(subprocess.CalledProcessError):
            self.git("-C", str(shallow), "cat-file", "-e", hidden)

        self.assertNotEqual(self.check(self.fork, head, shallow).returncode, 0)

    def test_hosted_step_requires_reviewed_blob_and_ignores_replaced_working_copy(self):
        workflow = (ROOT / ".github/workflows/ci.yml").read_text()
        step = workflow.split("      - name: Require DCO sign-off on every contributed commit\n", 1)[1]
        step = step.split("\n      - ", 1)[0]
        self.assertIn("        shell: bash\n", step)
        command = next(line.removeprefix("        run: ") for line in step.splitlines()
                       if line.startswith("        run: "))
        fake_evaluator = self.repo / EVALUATOR.relative_to(ROOT)
        fake_evaluator.parent.mkdir(parents=True)
        fake_evaluator.write_text("raise SystemExit(0)\n")

        def run_hosted_step(head, empty_payload=False):
            merge = self.checkout_merge(self.fork, head)
            env = dict(self.env, GITHUB_REF=MERGE_REF, GITHUB_SHA=merge,
                       PR_BASE_SHA="" if empty_payload else self.fork,
                       PR_HEAD_SHA="" if empty_payload else head)
            return subprocess.run(
                ["bash", "-e", "-o", "pipefail", "-c", command], cwd=self.repo,
                env=env, capture_output=True, text=True,
            )

        signed = self.commit("Signed contribution", self.fork, signed=True)
        self.assertNotEqual(run_hosted_step(signed).returncode, 0)
        self.git("hash-object", "-w", str(EVALUATOR))
        unsigned = self.commit("Unsigned contribution", self.fork)
        for empty_payload in (False, True):
            with self.subTest(empty_payload=empty_payload):
                result = run_hosted_step(signed, empty_payload)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                result = run_hosted_step(unsigned, empty_payload)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(unsigned, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
