# Contributing to Workshop

Workshop is the hand-authored source of truth. Contributions are welcome
through the normal pull-request workflow.

Create a branch, make a focused change, and run `make check` in a standalone
clone before opening a pull request. Keep documentation links relative, retain
the standing rules linked from [AGENTS.md](AGENTS.md) and `.claude/rules/`, and
describe any user-visible change in [CHANGELOG.md](CHANGELOG.md).

Use [the shared verification terminology](docs/verification-terminology.md)
when changing checks, CI, definitions of done, release, or deployment guidance.

Workshop's landing gate includes the three platform-required statuses reported
as `check (Python 3.11)`, `check (Python 3.12)`, and `check (Python 3.13)` by the
`Workshop checks` workflow.

## Security reports

Do not open a public issue for a vulnerability. Follow
[SECURITY.md](SECURITY.md) instead.

## Verification pilot

The [checks workflow](.github/workflows/check.yml) also reports `verify`.
The three named Python jobs remain required during the pilot. Each reports
the interpreter it actually ran after setup, tools and `make check` succeed.
The final job checks all three results against the commit, run and attempt.
It retains `verdicts.json` for 14 days, including negative results when the
runner can upload them. Missing evidence or a failed upload needs investigation.
Rerun **all jobs** after a failure. Partial reruns can mix attempts.

Run `bash tests/test-verify.sh` to exercise the workflow decision locally.
Before switching any required status, use disposable pull requests to show
a green run and a blocked merge with one failing job. Also exercise a skipped
step, a cancelled job and missing evidence. Inspect the job names, the
artifact and GitHub’s actual merge decision. A locally passing suite does
not authorize publishing or changing rules.
