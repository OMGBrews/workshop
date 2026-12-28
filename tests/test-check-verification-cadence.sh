#!/usr/bin/env bash
# Regression coverage for the verification-cadence warnings: what the workflow
# files declare, what observed pull request runs took, and the exit contract.
# shellcheck disable=SC2016 # Backticks in expected warnings and fixtures are literal bytes.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
check="$root/Tools/check-verification-cadence.sh"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
fail() { echo "FAIL: $1" >&2; exit 1; }

# run <log> <expected exit> <args...>: capture the output and the status together.
run() {
  local log="$1" want="$2" rc=0
  shift 2
  bash "$check" "$@" > "$log" 2>&1 || rc=$?
  [[ "$rc" -eq "$want" ]] || { cat "$log"; fail "exit $rc, expected $want: $*"; }
}
has() { grep -qF -- "$2" "$1" || { cat "$1"; fail "missing: $2"; }; }
lacks() { if grep -qF -- "$2" "$1"; then cat "$1"; fail "unexpected: $2"; fi; }

# 1. A repository with no workflows says so by name and is not a fault.
mkdir -p "$work/none"
run "$work/none.log" 0 "$work/none"
has "$work/none.log" 'verification cadence: 0 warning(s) in 0 workflow file(s); the repository has no workflows'
echo "ok 1 - no workflows is a named state"

# 2. A workflow that follows the guidance is silent, and the silence is earned:
# the same file with its limit removed warns (case 3).
mkdir -p "$work/good/.github/workflows" "$work/good/docs/work"
cat > "$work/good/.github/workflows/ci.yml" <<'YAML'
name: ci
on:
  pull_request:
  push:
    tags: ['v*']
jobs:
  checks:
    name: Hildir's checks  # an apostrophe in a plain scalar
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - uses: actions/checkout@v4
      - name: A block scalar that looks like YAML
        run: |
          on: push
          jobs:
            other:
              timeout-minutes: 90
YAML
cat > "$work/good/.github/workflows/full.yml" <<'YAML'
name: full
on:
  schedule:
    - cron: '23 * * * *'
  workflow_dispatch:
jobs:
  suite:
    runs-on: ubuntu-latest
    steps:
      - run: make check
YAML
printf '# Definition of done\n\n## Scheduled verification\n\n- **Hourly suite**\n  - Runs in: `.github/workflows/full.yml`\n' \
  > "$work/good/docs/work/definition-of-done.md"
run "$work/good.log" 0 "$work/good" --strict
has "$work/good.log" 'verification cadence: 0 warning(s) in 2 workflow file(s)'
echo "ok 2 - a conforming repository is silent, even under --strict"

# 3. Each static warning fires, and none stops the run without --strict.
mkdir -p "$work/bad/.github/workflows" "$work/bad/docs/work"
cat > "$work/bad/.github/workflows/ci.yml" <<'YAML'
name: ci
on: [push, pull_request]
jobs:
  unlimited:
    runs-on: ubuntu-latest
    steps: &steps
      - run: make check
  slow:
    runs-on: ubuntu-latest
    timeout-minutes: 30
    steps: *steps
  computed:
    runs-on: ubuntu-latest
    timeout-minutes: ${{ matrix.minutes }}
    steps: *steps
  fine:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps: *steps
  local:
    uses: ./.github/workflows/called.yml
  remote:
    uses: example/repo/.github/workflows/shared.yml@v1
YAML
cat > "$work/bad/.github/workflows/called.yml" <<'YAML'
name: called
on:
  workflow_call:
jobs:
  inner:
    runs-on: ubuntu-latest
    steps:
      - run: make check
YAML
cat > "$work/bad/.github/workflows/nightly.yaml" <<'YAML'
name: nightly
on:
  schedule:
    - cron: '0 3 * * *'
jobs:
  suite:
    runs-on: ubuntu-latest
    steps:
      - run: make check
YAML
printf '# Definition of done\n\n## Scheduled verification\n\nNone — nothing runs on a timer.\n\n## Other\n\nnightly.yaml is named outside the section.\n' \
  > "$work/bad/docs/work/definition-of-done.md"
run "$work/bad.log" 0 "$work/bad"
has "$work/bad.log" 'ci.yml: pull request job `unlimited` sets no `timeout-minutes`; the limit is 5'
has "$work/bad.log" 'ci.yml: pull request job `slow` sets `timeout-minutes: 30`, above the limit of 5'
has "$work/bad.log" 'ci.yml: pull request job `computed` takes `timeout-minutes` from an expression'
has "$work/bad.log" 'ci.yml: pull request job `remote` calls a workflow in another repository'
has "$work/bad.log" 'ci.yml: runs on pull requests and again on pushes to `main`'
has "$work/bad.log" 'called.yml: pull request job `inner` sets no `timeout-minutes`'
has "$work/bad.log" 'nightly.yaml: runs on a schedule, and the scheduled verification section'
lacks "$work/bad.log" 'job `fine`'
lacks "$work/bad.log" 'job `local`'
lacks "$work/bad.log" 'nightly.yaml: pull request job'
has "$work/bad.log" 'verification cadence: 7 warning(s) in 3 workflow file(s)'
run "$work/bad-strict.log" 1 "$work/bad" --strict
echo "ok 3 - every static warning fires; --strict alone turns warnings into exit 1"

# 4. Push filters decide the duplicate-run warning against the default branch.
mkdir -p "$work/push/.github/workflows"
cat > "$work/push/.github/workflows/ci.yml" <<'YAML'
on:
  pull_request:
  push:
    branches:
    - 'release/**'
    - trunk
jobs:
  checks:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - run: make check
YAML
run "$work/push-main.log" 0 "$work/push" --default-branch main
lacks "$work/push-main.log" 'checked twice'
run "$work/push-trunk.log" 0 "$work/push" --default-branch trunk
has "$work/push-trunk.log" 'again on pushes to `trunk`'
echo "ok 4 - a push filter that excludes the default branch is not a duplicate"

# 5. A scheduled workflow with no definition of done to declare it warns.
mkdir -p "$work/nodod/.github/workflows"
cp "$work/good/.github/workflows/full.yml" "$work/nodod/.github/workflows/full.yml"
run "$work/nodod.log" 0 "$work/nodod"
has "$work/nodod.log" 'full.yml: runs on a schedule, and there is no docs/work/definition-of-done.md to declare it'
echo "ok 5 - a schedule with no declaration warns"

# 6. A workflow this reader cannot follow is named and exits 2, never 0.
mkdir -p "$work/odd/.github/workflows"
printf 'on: pull_request\njobs:\n  a:\n    steps: !!seq\n      - run: true\n' > "$work/odd/.github/workflows/tagged.yml"
printf 'name: no triggers\njobs:\n  a:\n    runs-on: ubuntu-latest\n' > "$work/odd/.github/workflows/untriggered.yml"
cp "$work/good/.github/workflows/ci.yml" "$work/odd/.github/workflows/ci.yml"
run "$work/odd.log" 2 "$work/odd"
has "$work/odd.log" 'unreadable: .github/workflows/tagged.yml'
has "$work/odd.log" 'unreadable: .github/workflows/untriggered.yml: no `on:` key'
has "$work/odd.log" 'evaluation incomplete'
run "$work/missing.log" 2 "$work/does-not-exist"
echo "ok 6 - an unreadable workflow or a missing directory is exit 2"

# 7. Observed runs: a slow job and a costly run warn; shards count as one job;
# skipped jobs and jobs that never started are left out.
cat > "$work/runs.json" <<'JSON'
[
  {"workflow": "ci", "run": 1, "jobs": [
    {"name": "tests (1 of 2)", "conclusion": "success", "started_at": "2026-01-01T00:00:00Z", "completed_at": "2026-01-01T00:06:30Z"},
    {"name": "tests (2 of 2)", "conclusion": "success", "started_at": "2026-01-01T00:00:00Z", "completed_at": "2026-01-01T00:04:00Z"},
    {"name": "build", "conclusion": "success", "started_at": "2026-01-01T00:00:00Z", "completed_at": "2026-01-01T00:04:10Z"},
    {"name": "export", "conclusion": "success", "started_at": "2026-01-01T00:00:00Z", "completed_at": "2026-01-01T00:02:00Z"},
    {"name": "deploy", "conclusion": "skipped", "started_at": "2026-01-01T00:00:00Z", "completed_at": "2026-01-01T00:30:00Z"},
    {"name": "blocked", "conclusion": "failure", "started_at": "2026-01-01T00:00:00Z", "completed_at": "2026-01-01T00:00:00Z"}
  ]},
  {"workflow": "ci", "run": 2, "jobs": [
    {"name": "tests (1 of 2)", "conclusion": "success", "started_at": "2026-01-01T00:00:00Z", "completed_at": "2026-01-01T00:03:00Z"},
    {"name": "build", "conclusion": "success", "started_at": "2026-01-01T00:00:00Z", "completed_at": "2026-01-01T00:01:01Z"}
  ]},
  {"workflow": "docs", "run": 3, "jobs": [
    {"name": "links", "conclusion": "success", "started_at": "2026-01-01T00:00:00Z", "completed_at": "2026-01-01T00:05:00Z"}
  ]}
]
JSON
run "$work/observed.log" 0 "$work/none" --observed-json "$work/runs.json"
has "$work/observed.log" 'observed: workflow `ci` job `tests` ran 6.5 minutes on a pull request, above the limit of 5 (1 of 3 runs of the job were over)'
has "$work/observed.log" 'observed: workflow `ci` used 18 job minutes on one pull request run, above the limit of 15 (1 of 2 runs were over)'
lacks "$work/observed.log" 'job `build`'
lacks "$work/observed.log" 'job `deploy`'
lacks "$work/observed.log" 'workflow `docs`'
has "$work/observed.log" 'verification cadence: 2 warning(s) in 0 workflow file(s) and 3 pull request run(s)'
echo "ok 7 - observed durations warn per job and per run at the limits, not on them"

# 8. Observed data that cannot be read is unavailable evidence: exit 2.
printf 'not json\n' > "$work/broken.json"
run "$work/broken.log" 2 "$work/none" --observed-json "$work/broken.json"
has "$work/broken.log" 'unavailable: pull request runs could not be read'
run "$work/absent.log" 2 "$work/none" --observed-json "$work/absent.json"
echo "ok 8 - unreadable observed runs are exit 2"
