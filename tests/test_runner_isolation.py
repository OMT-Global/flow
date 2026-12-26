"""Mutation and executable aggregate-gate controls for the reviewed workflow pair."""
import importlib.util
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('contract', ROOT / 'scripts/ci/validate_repository_contract.py')
contract = importlib.util.module_from_spec(spec)
spec.loader.exec_module(contract)


class RunnerIsolationTests(unittest.TestCase):
    def test_pr_and_untrusted_event_mutations_are_rejected(self):
        cases = [
            ('trusted-flow.yml', "github.event_name == 'push'", "github.event_name == 'pull_request' || github.event_name == 'push'"),
            ('trusted-flow.yml', "github.repository == 'OMT-Global/flow'", 'true'),
            ('trusted-flow.yml', "github.ref == 'refs/heads/main'", 'true'),
            ('trusted-flow.yml', 'persist-credentials: false', 'persist-credentials: true'),
            ('trusted-flow.yml', 'runs-on: ubuntu-24.04', 'runs-on: [self-hosted, Linux, X64, shell-only]'),
            ('ci.yml', 'runs-on: ubuntu-latest', 'runs-on: [self-hosted, linux, public]'),
            # Exact reviewed caller pin after the #60 bump; keep in sync with ci.yml.
            ('ci.yml', '@2472f87f62fe2c1960680d0ee59476afd06eda9e', '@main'),
            ('ci.yml', 'permissions:\n      contents: read', 'secrets: inherit\n    permissions:\n      contents: read'),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for p in ['.github', 'docs', 'AGENTS.md', 'project.bootstrap.yaml']:
                src = ROOT / p
                if src.is_dir(): shutil.copytree(src, root / p)
                else: shutil.copy2(src, root / p)
            self.assertEqual(contract.check_runner_contract(root), [])
            # Independent pin-only control: the whole-file digest binds decoy
            # comments too, so the combined case below cannot by itself
            # attribute rejection to the caller mutation. Mutate only the
            # active caller pin to @main from this clean baseline.
            caller = root / '.github/workflows/ci.yml'
            baseline = caller.read_text()
            pin = next(old for fn, old, new in cases if fn == 'ci.yml' and new == '@main')
            uses = 'uses: OMT-Global/flow/.github/workflows/trusted-flow.yml'
            self.assertEqual(baseline.count(pin), 1)
            self.assertEqual(baseline.count(uses + pin), 1)
            mutated = baseline.replace(pin, '@main', 1)
            self.assertNotEqual(mutated, baseline)
            self.assertNotIn(pin, mutated)
            self.assertEqual(mutated.count(uses + '@main'), 1)
            before_lines = baseline.splitlines()
            after_lines = mutated.splitlines()
            self.assertEqual(len(before_lines), len(after_lines))
            changed = [(a, b) for a, b in zip(before_lines, after_lines) if a != b]
            self.assertEqual(len(changed), 1)
            self.assertEqual(changed[0][0].strip(), uses + pin)
            self.assertEqual(changed[0][1].strip(), uses + '@main')
            self.assertFalse(changed[0][1].lstrip().startswith('#'))
            caller.write_text(mutated)
            self.assertEqual(
                contract.check_runner_contract(root),
                ['unreviewed runner contract bytes: .github/workflows/ci.yml'])
            caller.write_text(baseline)
            self.assertEqual(contract.check_runner_contract(root), [])
            for filename, old, new in cases:
                with self.subTest(filename=filename, mutation=new):
                    path = root / '.github/workflows' / filename
                    original = path.read_text()
                    self.assertIn(old, original)
                    # Each rejection must start from a valid reviewed baseline;
                    # an already-invalid baseline would make rejection a false pass.
                    self.assertEqual(contract.check_runner_contract(root), [])
                    mutated = original.replace(old, new, 1)
                    # The replacement must actually change the caller bytes; a
                    # no-op mutation from a stale target would also be a false pass.
                    self.assertNotEqual(mutated, original)
                    if new == '@main':
                        # The exact reviewed caller pin occurs once, so replacing
                        # it with @main mutates the intended caller exactly once.
                        self.assertEqual(original.count(old), 1)
                        self.assertEqual(mutated.count('@main'), 1)
                        self.assertNotIn(old, mutated)
                    path.write_text(mutated + '\n# decoy: ' + old.replace('\n', ' ') + '\n')
                    self.assertIn('unreviewed runner contract bytes', '\n'.join(contract.check_runner_contract(root)))
                    path.write_text(original)
            self.assertEqual(contract.check_runner_contract(root), [])

    def test_aggregate_checks_require_success_and_reject_skipped_failure(self):
        workflow = (ROOT / '.github/workflows/ci.yml').read_text()
        scripts = re.findall(r'        run: \|\n((?:          .*\n)+)', workflow)
        self.assertEqual(len(scripts), 3)
        for indented in scripts:
            script = '\n'.join(line[10:] for line in indented.splitlines())
            for trusted in [True, False]:
                for result in ['success', 'failure', 'cancelled', 'skipped']:
                    with self.subTest(trusted=trusted, result=result):
                        env = dict(os.environ, TRUSTED_EVENT=str(trusted).lower(),
                                   TRUSTED_RESULT=result if trusted else 'skipped',
                                   HOSTED_RESULT='skipped' if trusted else result)
                        proc = subprocess.run(['bash', '-e', '-c', script], env=env, capture_output=True)
                        self.assertEqual(proc.returncode == 0, result == 'success')
            # Contradictory scheduling must not appear green either.
            env = dict(os.environ, TRUSTED_EVENT='true', TRUSTED_RESULT='success', HOSTED_RESULT='success')
            self.assertNotEqual(subprocess.run(['bash', '-e', '-c', script], env=env).returncode, 0)

    def test_callee_has_no_inputs_or_secrets_and_checkout_is_fixed_on_bootstrap(self):
        text = (ROOT / '.github/workflows/trusted-flow.yml').read_text()
        self.assertNotIn('inputs:', text)
        self.assertNotIn('secrets:', text)
        self.assertIn("github.ref == 'refs/heads/main' && github.sha || '165ff16e2cb3cbc176a107eb1c1f99f4f925438d'", text)
        self.assertNotIn("github.event_name == 'pull_request'", text)
        for command in ['bash scripts/ci/run-fast-checks.sh', 'go run github.com/rhysd/actionlint/cmd/actionlint@v1.7.7', 'bash scripts/ci/run-extended-validation.sh']:
            self.assertIn(command, text)

if __name__ == '__main__': unittest.main()
