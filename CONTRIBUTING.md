# Contributing to Workshop

Workshop is the hand-authored source of truth. Contributions are welcome
through the normal pull-request workflow.

Create a branch, make a focused change, and run `make check` in a standalone
clone before opening a pull request. Keep documentation links relative, retain
the standing rules linked from [AGENTS.md](AGENTS.md) and `.claude/rules/`, and
describe any user-visible change in [CHANGELOG.md](CHANGELOG.md).

Use [the shared verification terminology](docs/verification-terminology.md)
when changing checks, CI, definitions of done, release, or deployment guidance.

Workshop requires the GitHub Actions status `verify`. The
[checks workflow](.github/workflows/check.yml) runs `make check` under
Python 3.11, 3.12 and 3.13. All three jobs must succeed and report their
actual interpreter versions for the same commit, run and attempt.

## Security reports

Do not open a public issue for a vulnerability. Follow
[SECURITY.md](SECURITY.md) instead.

## Reading verification results

If `verify` fails, inspect each Python job and `verdicts.json` in the
run artifact. GitHub retains the report for 14 days when the upload succeeds.
A missing result can indicate a skipped step even when the job is green.
Rerun **all jobs** after a failure. Partial reruns can mix attempts.
Each job has a five-minute limit; one stopped at the limit does not succeed,
so `verify` fails. Rerun all jobs, and if it recurs make the suite faster
instead of raising the limit.

Run `bash tests/test-verify.sh` to exercise the decision locally. When
changing the workflow, test success, failure, cancellation, skipped work
and missing evidence on disposable pull requests. Confirm the actual merge
decision before changing any required status.
