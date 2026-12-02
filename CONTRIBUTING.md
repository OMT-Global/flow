# Contributing

Contributions should start from a GitHub issue that is assigned or explicitly enabled by Pheidon. Keep changes scoped to that issue, work on a feature branch, and link the issue from the pull request.

## Local Setup

- Install dependencies for the selected stack before changing code.
- Enable repo hooks with `git config core.hooksPath .githooks`; they block direct commits to `main` and catch committed runtime env files.
- Use `project.bootstrap.yaml` as the source of truth for governance, CI, environments, and bootstrap-managed guidance files.
- Review `docs/bootstrap/onboarding.md` before the first merge after governance changes.

## Change Expectations

- Keep implementation changes minimal and relevant to the governing issue.
- Use `git commit -s` to certify each contributed commit under the [DCO 1.1 rule](docs/contribution-lifecycle-policy.md). The required `CI Gate` reports any commit missing its sign-off.
- Add or update tests for interactive, branching, or operator-facing behavior changes.
- Keep fast PR checks cheap and shell-safe; move heavyweight validation to `scripts/ci/run-extended-validation.sh`.
- Do not commit real secrets, runtime auth, generated credentials, caches, or machine-local env files.

## Validation

- Run `bash scripts/ci/run-fast-checks.sh` before opening a PR.
- Run `bash scripts/ci/run-extended-validation.sh` for release, policy-package, or mainline validation changes.
- For this bootstrap contract, the required PR check surface is `CI Gate`.
- Document any skipped checks in the PR with a concrete reason.

## Pull Requests

- Use `.github/PULL_REQUEST_TEMPLATE.md`.
- Link the governing issue with a closing keyword when the PR should close it.
- PR authors may not approve their own PRs.
- A healthy PR should converge toward auto-merge after required checks pass or are intentionally skipped, approvals are satisfied, and no blocking review state remains.
- When GitHub plan limits make auto-merge unavailable for a private repo, use the fallback merge-readiness policy: required checks pass or are intentionally skipped, approvals and conversation resolution are satisfied, no blocking review state remains, and a maintainer performs the merge manually.

## Conduct and Security

- Follow the [Code of Conduct](CODE_OF_CONDUCT.md); OMT-Global maintainers are the enforcement authority.
- Report vulnerabilities privately through [SECURITY.md](SECURITY.md); never in public issues, discussions, or pull requests.
- This repository is MIT-licensed ([LICENSE](LICENSE)); the approved legal input lives in `legal/`, and Bootstrap projects the managed legal outputs.
