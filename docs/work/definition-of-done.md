# Definition of done

The evidence required before a change to public Workshop counts as done. The
suite runs from a standalone clone and needs no private upstream, hq, or other
fleet repository. This page follows
[`../definition-of-done-schema.md`](../definition-of-done-schema.md).

## Repository profile

- Declared unit: `OMGBrews/workshop`, consumed as a pinned submodule mounted at
  `workshop/` in each fleet repository. `OMGBrews/workshop-dev`, the private
  maintainer wrapper, carries its own declaration and the cloud-session
  declaration; nothing is inherited in either direction.
- Profile: [shared or released software](../verification-profiles.md#profiles).
- Production evidence: Not applicable — shared or released software; consumers
  pin commits and operate nothing on Workshop's behalf.
- Default landing route: pull request.
- Landing enforcement: platform-enforced.
- Enforcement evidence: GitHub ruleset `main requires Workshop checks`
  (id 21099180), enforcement `active`, targeting the default branch with no
  bypass actors, requiring `verify` from GitHub Actions (integration 15368)
  under the strict up-to-date policy. The maintainer’s agent observed this on
  2026-12-14 through `gh api repos/OMGBrews/workshop/rules/branches/main`
  and `gh api repos/OMGBrews/workshop/rulesets/21099180`.
  [Control #92](https://github.com/OMGBrews/workshop/pull/92) was blocked
  with all three Python jobs green and missing completion evidence.
- Strengthened for: none.

## Pre-commit feedback

None — Workshop configures no hooks or commit-time checks; `make check` is fast
enough to run before a commit.

## Landing requirements

- **Public verification suite**
  - Command: `make check`
  - Pass condition: exit 0 from a standalone clone, after the public regression
    tests, agent-surface conformance, this page's conformance to the
    definition-of-done schema (strict: a transitional or incomplete verdict
    fails), the [verification cadence](../verification-cadence.md) check of
    Workshop's own workflow (strict: any warning fails), Markdown links, JSON
    validation, and the shellcheck allow-list.
  - Applies to: every change.
  - Evidence type: automated
  - Enforcement: platform-enforced
  - Evidence state: available
  - CI status: `verify`

The [aggregate](../../CONTRIBUTING.md#reading-verification-results) checks
the results and completion evidence from Python 3.11, 3.12 and 3.13.
Maintainer authorization to merge is separate from these results and is not a
requirement declared here.

The workflow runs on pull requests and on tag pushes, and not on pushes to
`main`: the ruleset admits a change only after `verify` passed on an
up-to-date branch, so a run on the merge would repeat it. Each job has a
five-minute limit. A job stopped at the limit does not succeed, so `verify`
fails and the run is rerun.

### Docs-only surface

No docs-only surface is declared: `make check` checks visible tracked and non-ignored untracked Markdown
through a working-tree repository view and lints its declared shell scripts, so every check is presumed to read every path.

## Release requirements

- **Verified release commit**
  - Command: `make check`
  - Pass condition: exit 0 at the exact commit being tagged; the same workflow
    runs it again on the tag push.
  - Applies to: every milestone tag.
  - Evidence type: automated
  - Enforcement: procedural
  - Evidence state: available
- **Immutable release identity**
  - Command: none
  - Pass condition: a maintainer creates the milestone tag and its GitHub
    Release by hand after the check passes, and the tag is never moved. Nothing
    is published to a registry — consumers pin commits — and there is no
    release cadence or semantic-versioning contract (`README.md`, "Checks and
    releases").
  - Applies to: every milestone tag.
  - Evidence type: manual
  - Enforcement: procedural
  - Evidence state: available

## Deployment requirements

Not applicable — Workshop deploys nothing; consumers mount a pinned commit and
carry their own deployment declarations.

## Known gaps

- The transitional reading of the older single-table shape ends when every
  fleet repository has migrated; no task owns that removal yet.
- Tag immutability is procedural: the ruleset listing observed on 2026-09-07
  holds only the `main` branch ruleset, and no tag-protection rule was seen.
- No tag push has yet run `.github/workflows/check.yml` on GitHub: the only
  tag, `v0.1.0`, is on a commit from before the workflow file existed. The
  release requirement's run on the tag push is to be confirmed at the next
  milestone tag; until then `tests/test-verify.sh` holds the trigger in place.

## Scheduled verification

None — `.github/workflows/check.yml` runs `make check` on pull requests and
tag pushes, and not on pushes to `main`; nothing runs on a schedule, and there
is no slower suite that landing leaves out.

## JSON discovery evidence

On Linux with Python 3.13, `make json` at `639a55cad9f5` returned 0
when find failed and when no JSON was present. With the Makefile change
a disposable directory containing valid JSON passed (exit 0). Failed
enumeration, an empty inventory, invalid JSON and unavailable Python
each exited 2. These controls left tracked inputs unchanged and skipped
no files. They cover the local recipe used by `check.yml`.

The change merged as `081613330714` (#94). Its recipe, run from that
revision on Linux 7.0 with GNU Make 4.3, GNU findutils 4.9.0 and Python
3.13.18 against disposable directories, repeated each result: valid JSON
exited 0, and a failing `find`, an empty inventory, invalid JSON and a
`PATH` without `python3` each exited 2.

Hosted evidence: `Workshop checks` pull-request run
[49407314731](https://github.com/OMGBrews/workshop/actions/runs/49407314731)
at head `d98ebff599b0`, whose tree `081613330714` matches, passed
`check` on Python 3.11, 3.12 and 3.13 and the `verify` aggregate. Push run
[49414417408](https://github.com/OMGBrews/workshop/actions/runs/49414417408)
at `081613330714` passed the same four jobs.
