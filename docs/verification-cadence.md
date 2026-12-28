# Verification cadence

This document is guidance on when each kind of check runs, who runs it, and
how long it may take, so that a change is checked once at each point and
hosted CI minutes go where they add evidence. It is advisory: a repository's
[definition of done](definition-of-done.md) still records what is true there
today, and `Tools/check-verification-cadence.sh` reports departures as
warnings.

Read [`verification-terminology.md`](verification-terminology.md) first. It
owns the meanings of check, requirement, landing, and the outcome words used
here.

## The four tiers

| Tier | Runs | Run by | Holds | Size |
|---|---|---|---|---|
| **Commit check** | At each commit | The session making the change, through a hook or one command | Mechanical faults: lint, formatting, broken documentation links | Seconds |
| **Targeted tests** | While the change is being made | The person or agent making the change, who chooses them | The tests that exercise the code that changed | Whatever the change needs |
| **Pull request check** | On each pull request | CI | A fixed, fast set of checks | At most 5 minutes a job and 15 job minutes a run |
| **Timed check** | On a timer, when the default branch has changed | CI, or a machine that is reliably on | The full suite, including everything too slow for a pull request | Unbounded; the cadence is the control |

Each tier maps to a section of the
[definition-of-done schema](definition-of-done-schema.md): the commit check
is pre-commit feedback, the pull request check is a landing requirement with
its `CI status`, and the timed check is an entry under scheduled verification.
Targeted tests are a judgment made for each change and are not declared.

`None` remains a valid answer for any tier. A repository whose
[profile](verification-profiles.md) needs no CI gains none from this page.

## Rules

- **A pull request job finishes within 5 minutes.** Set `timeout-minutes: 5`
  on the job, so that a job which outgrows the limit fails where someone sees
  it. The answers to a job that is too slow are to make the check faster, to
  move it to the timed check, or to split it into shards. Raising the limit
  is not one of them.
- **A pull request run uses at most 15 job minutes.** Count each job rounded
  up to a whole minute, as hosted runners bill it. Shards keep each job inside
  its limit and multiply the minutes; this second limit keeps that visible.
- **A change is checked once at each point.** A workflow that runs on pull
  requests does not run the same jobs again on the push that merges one. The
  timed check is the run on the default branch.
- **A direct push runs the pull request check's commands first.** A session
  that lands without a pull request has no CI run before landing, so it runs
  the same commands itself. The definition of done names them.
- **A docs-only change may skip the pull request check** where the commit
  check already covers the repository's declared
  [docs-only surface](definition-of-done-schema.md#docs-only-surface).
- **The timed check runs only when something changed.** It names the inputs
  that decide a skip, reports a skip as skipped, and delivers a failure to
  someone, as the schema's
  [scheduled verification](definition-of-done-schema.md#scheduled-verification)
  section requires. Hourly, nightly, and weekly are all reasonable; choose by
  how long a fault may sit on the default branch before someone is told.

The consequence of the limits is deliberate and worth stating: a fault that
only the full suite can see reaches the default branch and stays there until
the next timed check. A repository that cannot accept that for some check
keeps the check in the pull request tier and makes it fast enough to fit.

A run that watches state no commit records, such as external links or
platform rules, is a
[monitor](verification-terminology.md#supporting-mechanisms). It is
unconditional by nature and is not a timed check in this sense.

## Warnings

```bash
bash workshop/Tools/check-verification-cadence.sh .               # the workflow files
bash workshop/Tools/check-verification-cadence.sh . --observe 20  # and recent pull request runs
```

From the workflow files under `.github/workflows/`, the tool warns when:

- a job in a workflow that runs on pull requests sets no `timeout-minutes`,
  sets one above 5, or takes it from an expression that cannot be compared;
- a workflow runs on pull requests and also on pushes to the default branch,
  and has a job that runs on both; the warning names those jobs;
- a workflow runs on a schedule, the scheduled verification section of
  `docs/work/definition-of-done.md` does not name its file, and the file is
  not marked as described below.

A workflow that a pull request workflow calls counts as running on pull
requests.

**A job that runs only on pushes** is not a pull request job. A deployment,
a publication, or a failure report on the default branch draws neither the
time limit warnings nor the repeat warning when its `if:` says so in the one
form the tool recognises:

```yaml
jobs:
  deploy:
    if: github.event_name == 'push'
```

The comparison may be joined to other conditions with `&&` and may sit inside
`${{ }}`. Nothing looser is recognised: a condition that uses `||`, `!=`,
`contains()`, or `github.ref` leaves the job reported, and so does a job that
merely `needs` a push-only job. Give each such job its own condition.

**A scheduled workflow that verifies nothing**, such as one that prunes old
artifacts or tears down idle infrastructure, is not a timed check and has
nothing to declare. Mark it with a comment line in the workflow file that
gives the reason:

```yaml
# verification-cadence: not verification — prunes old container images
```

A marker without a reason is ignored. Do not mark a workflow that runs tests
or reports on the state of the code: that is a timed check or a monitor, and
it belongs in the definition of done.

With `--observe N` it also reads the last N completed pull request runs
through the GitHub CLI and warns when a job took longer than 5 minutes or a
run used more than 15 job minutes. This is the only evidence of how long a job
without a limit really takes. It needs `gh` with read access to the
repository's Actions; `--observed-json FILE` reads the same data from a file.

| Exit | Meaning |
|---|---|
| 0 | The workflows were read. Warnings, if any, are printed; the last line counts them. |
| 1 | Only with `--strict`: there was at least one warning. |
| 2 | Evaluation incomplete: a workflow could not be read, or the runs could not be fetched. The line naming the cause begins `unreadable:` or `unavailable:`. |

Nothing requires a repository to be free of warnings. Bring one into line a
warning at a time; the change that adds `timeout-minutes: 5` to a job is the
point at which the limit stops being guidance for that job. A repository that
wants the guidance enforced adds the `--strict` form to its own checks.

## See also

- [`verification-profiles.md`](verification-profiles.md) — which baseline a
  repository's role and risk call for
- [`definition-of-done-schema.md`](definition-of-done-schema.md) — where each
  tier is declared
- [`signal-hygiene.md`](signal-hygiene.md) — what makes a result trustworthy
