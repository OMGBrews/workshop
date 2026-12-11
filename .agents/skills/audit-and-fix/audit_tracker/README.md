# audit_tracker

Tracks which files and directories in **your** repo have been audited, when,
and against which commit — so you can ask "what should I audit next?" for each
audit type. This is the engine behind the [`audit-and-fix`
skill](../README.md); read that first for consumer onboarding and the opt-in
config.

> **About to merge a branch?** Audit records are stored as text in
> `docs/work/audits/records/<type>.json` (and `records/<repository>/<type>.json`
> for declared nested repositories) so concurrent branches merge cleanly.
> See [Merging audit records](#merging-audit-records) below for the
> conflict-resolution playbook.

## Model

- **Audit types** are declared in the *consumer* repo's
  `docs/work/audits/config.toml` — its existence is the tracker's opt-in. Each
  type has `targets`: a list of `{kind, include, exclude}` rules. `kind` is
  `file` or `directory`. Includes/excludes are gitignore-style globs (`**`
  spans whole segments and needs at least one). The repository root is the
  path `.`, matched only by the literal pattern `"."`: a wildcard reaching it
  would have queued a whole-repository audit in every config written before
  the root was a candidate.
- **Paths** are every tracked file (from `git ls-files`) plus every parent
  directory, the root `.` included, regardless of audit type — **except paths owned by a submodule
  and all tracked symlinks**, which are dropped before anything else runs. Git
  history for a symlink follows the link blob rather than changes to the target
  an auditor reads, so even an in-repo link would produce misleading staleness.
  A link into a submodule is worse: fixes land in the submodule's working tree,
  go unstaged by an ordinary `git add` here, and can be overwritten by the next
  upstream publish. `git_utils.submodule_owned_paths()` resolves tracked links
  fully (including chains through directory symlinks) and drops anything
  landing inside a gitlink root, along with the roots themselves.
- **Applicability** is a per-type filter: a `(path, audit_type)` row exists
  iff the path matches one of the type's rules — **except that empty files are
  withheld from every type**. Auditing a zero-byte file can only ever conclude
  "it is empty", and repos full of empty `__init__.py` package markers
  otherwise queue them once per applicable type. `git_utils.empty_blob_paths()`
  reads emptiness out of the index (`git ls-files --stage` reports git's
  zero-length blob SHA) rather than matching on filename: a *non-empty*
  `__init__.py` is legitimately audit-worthy. Two deliberate asymmetries vs.
  the submodule rule: this filter drops rows from applicability rather than
  from `paths`, so audits already recorded against an empty path keep loading
  instead of being reported as orphans "no longer in git"; and it runs *after*
  directory derivation, so a directory whose only tracked file is an empty
  marker still appears in the directory-kind pools.
- **Audits** are one row per `(path, audit_type)` — the last time you audited
  that path for that type, a resolved commit SHA for provenance, a versioned
  content fingerprint, and an optional note.
- **Repositories.** Every path, applicability row, audit, and cached
  staleness result also carries the repository it belongs to: `self`, the
  control repository the process runs in, or a subject declared under
  `[repositories.<name>]` with a control-root-relative `path`. A target rule
  with `repository = "<name>"` applies to that subject, matching paths
  relative to the subject's own root. Each subject is read with its own
  `git ls-files`, drops its own gitlinks and symlinks, and is judged against
  its own HEAD and history. [`repositories.py`](./repositories.py) resolves
  a declaration and refuses it unless its path is exactly a Git worktree
  root with no symlink component and at least one commit — the single check
  that turns an uninitialized submodule, a plain directory, or a moved
  repository into an error rather than an empty pool. The README one level
  up has the consumer-facing example.

Freshness compares the reviewed content's fingerprint with the path at its
repository's current HEAD. Matching content is fresh even after a squash
merge, rebase, or fresh clone loses the provenance commit. An edit followed
by an exact revert is fresh too. Fingerprints read committed Git entries,
including path kind and executable mode, rather than the worktree or index.

A directory fingerprint covers every Git entry below it, regardless of the
audit type's file eligibility. In the control repository, declared subjects'
gitlink entries are excluded, as are entries under
`docs/work/audits/records/` for a directory strictly above that folder,
including root `.`. A path at or inside the records folder still sees those
changes. The fingerprint carries its version and exclusion policy; evidence
from an incompatible policy cannot prove freshness.

Legacy records without fingerprints load automatically. When their recorded
commit and path remain readable locally, the tracker derives content evidence
even if the commit is outside HEAD's ancestry. Queries do not rewrite the
committed JSON, so that fallback does not become durable until a new audit
write persists a fingerprint. Unrecoverable evidence means stale until
re-audit; no manual migration is needed.

History counts remain useful for ordering stale candidates and are computed
in a batched walk per repository, with derived results cached. Freshness is
independent of those counts: a clean exact revert may have a positive count,
and `commits_since_audit = 0` also represents an unavailable count when the
provenance commit is outside HEAD's reachable history.

## CLI

Run from your repo root. The canonical spelling goes through the skill's
launcher (which pins the Python floor and keeps bytecode out of the mount):

```bash
# Reconcile paths + applicability with the current git tree and config
python3 .agents/skills/audit-and-fix/tracker.py refresh

# What should I audit next?
python3 .agents/skills/audit-and-fix/tracker.py next code-quality
python3 .agents/skills/audit-and-fix/tracker.py next doc-quality -n 5
python3 .agents/skills/audit-and-fix/tracker.py next readme-quality --never

# Stable machine output: selected/empty/not-configured are distinct outcomes
python3 .agents/skills/audit-and-fix/tracker.py next code-quality --format json

# Restrict to files or directories only
python3 .agents/skills/audit-and-fix/tracker.py next code-quality --kind file

# Scope to a subtree (the path itself plus its descendants)
python3 .agents/skills/audit-and-fix/tracker.py next code-quality --under app/features/suggestions

# Summary / inventory
python3 .agents/skills/audit-and-fix/tracker.py status code-quality
python3 .agents/skills/audit-and-fix/tracker.py list-types

# Canonicalize and prove an explicit path is tracked, owned, and applicable
python3 .agents/skills/audit-and-fix/tracker.py validate-path ./app/features code-quality
python3 .agents/skills/audit-and-fix/tracker.py validate-path /absolute/path/in/repo code-quality --format json

# Mark something as audited (records current HEAD)
python3 .agents/skills/audit-and-fix/tracker.py done app/features/suggestions/engine.py code-quality
python3 .agents/skills/audit-and-fix/tracker.py done docs/architecture doc-quality --note "swept structure"

# A declared nested repository: paths are relative to its root
python3 .agents/skills/audit-and-fix/tracker.py next code-quality --repository library --under src
python3 .agents/skills/audit-and-fix/tracker.py validate-path src/core.py code-quality --repository library
python3 .agents/skills/audit-and-fix/tracker.py done src/core.py code-quality --repository library
```

### Exit codes

| Code | Meaning |
|------|---------|
| 0 | success (including `empty` and JSON `not-configured` outcomes) |
| 1 | `done` refused: path not applicable for that type, revision cannot resolve to a commit in the audited repository, or audited path is absent at that commit |
| 2 | bad arguments, or config missing on disk but explicitly passed / invalid, an unknown repository, `--under` without `--repository` when repositories are declared, or a declared repository that cannot be read (missing, uninitialized, moved, plain, symlinked, no commits) |
| 4 | **not opted in** in legacy text mode. JSON `next` reports `{"outcome":"not-configured"}` with exit 0; `validate-path` remains available without config. |

### Filters on `next`

- `--never` — only never-audited paths. Mutually exclusive with `--stale`.
- `--stale` — only paths whose content differs or whose evidence is unusable (matches the
  `stale=N` column in `status` output). Mutually exclusive with `--never`.
- `--kind file|directory` — restrict to one kind.
- `--under <path>` — restrict to a subtree. Must be repo-relative; leading
  `./` and trailing `/` are stripped, and absolute paths or `..` segments are
  rejected. When the config declares repositories it requires
  `--repository`, because the same subtree path means different things in
  each.
- `--repository <name>` — restrict to `self` or one declared repository.
  Without it every configured repository's paths compete in one queue, and
  every one of them must be readable. Also accepted by `status`;
  `validate-path` and `done` take it to mean "the path is in this
  repository" and default to `self`.
- `-n / --limit` — number of candidates to return (default `1`, must be `>= 1`).
- `--format json` — emit one structured result. `selected` contains a
  `candidates` array, each carrying its `repository` (`"self"` included);
  `empty` contains an empty one; an unconfigured repo gets the distinct
  `not-configured` outcome. Errors stay non-zero and never emit a
  success-shaped object.

### Explicit path validation

`validate-path <path> <type>` accepts `./` spellings and absolute paths inside
the repo, then prints the canonical repo-relative POSIX path; the repository
root canonicalizes to `.`. It rejects paths
outside the repo, every tracked symlink, untracked paths, submodule-owned
paths, kind mismatches, unknown audit types, and—when configured—paths outside
that type's applicability rules. Without a tracker config it performs the Git
ownership checks directly and verifies the shipped type/kind prompt without
creating a cache; JSON output marks this as `"configured": false`.

With `--repository <name>`, the path is relative to that repository's root
(absolute paths inside it are accepted) and the same checks run against its
own index. Without the flag, a path that lands inside a declared repository
is refused with an error naming `--repository <name>` and the
subject-relative spelling (`.` for the subject's root). JSON results carry
`repository`.

`done --commit <revision>` accepts any locally resolvable commit containing
the audited path, including a nonancestor commit, and stores its full SHA
and content fingerprint. This validation applies equally to the control and
declared repositories and happens before changing records. Omitting
`--commit` selects the audited repository's HEAD. The tracker never fetches;
the SHA identifies reviewed provenance and does not certify that work landed.

### Global options

Both come before the subcommand:

- `--db <path>` — SQLite cache path (default:
  `<git-dir>/audit-tracker/cache.sqlite3`, outside the committed tree).
  Repopulated from `docs/work/audits/records/*.json` (and each declared
  repository's `records/<name>/*.json`) on every invocation. The file carries
  a schema version and is dropped and rebuilt when it was written by another
  tracker version.
- `--config <path>` — audit config TOML path (default:
  `docs/work/audits/config.toml`). Passing one opts that invocation in even
  without the default file.

## Data

- Schema: [`schema.sql`](./schema.sql)
- Config: `<repo>/docs/work/audits/config.toml` (consumer-owned, hand-written)
- **Audit records (source of truth):**
  `<repo>/docs/work/audits/records/<audit-type>.json` — one file per audit
  type, committed. A declared nested repository's records sit in
  `records/<repository>/<audit-type>.json`, still in the control repository,
  with paths relative to that repository's root and `last_audit_commit` a
  full SHA from that repository, alongside `content_fingerprint`. Trackers that predate repository support read
  only the top-level files, so they ignore those folders.
- **Refresh state:** `<git-dir>/audit-tracker/refresh-state.json` —
  timestamp/commit plus config-content and Git-index fingerprints, written
  every time `refresh()` runs (explicit or implicit bootstrap). The control
  repository's state is at the top level; each declared repository's is
  under `repositories.<name>`, so refreshing one never marks another fresh. The extra
  fingerprints invalidate staged path/config changes before HEAD moves. It
  lives under the git dir, so it is
  never committed and never conflicts: when it lived beside the records as a
  tracked sibling, concurrent workers conflicted on it every iteration;
  gitignoring it still left a chore per consumer. The derived SQLite cache
  lives beside it.

### Why text records, not just the SQLite file?

Multiple branches audit different files in parallel. A binary SQLite file
conflicts on every merge; per-type JSON files merge as text. Each file is
written with sorted keys and a fixed indent, so:

- Two branches audit different paths under the same type → non-overlapping
  diffs, clean text merge.
- Two branches audit different types → different files, no conflict at all.
- Two branches audit the *same* path for the same type → text conflict, which
  is the correct semantic — a human picks which audit "wins."

The CLI reloads `records/*.json` into the SQLite cache on every invocation, so
manual edits or merge resolutions are picked up automatically without a sync
step. Writers take a per-type advisory lock around the read-modify-write cycle
and atomically replace the JSON file, preventing lost updates and partial reads
when processes in the same clone finish together.

## Orphan records

A record outlives its path: refresh drops a deleted path from the cache at
once, but the JSON record stays until something removes it. Every command
classifies each record whose key is not in the cache's `paths`, reading Git
rather than `paths` (see [`orphans.py`](./orphans.py)), and says on stderr
which of three things it is:

- **Mis-key** — the key names a known path spelled wrongly: a trailing `/`, a
  leading `./`, or different letter case (`./` is the root, `.`). The record
  is counted under the path it names, so its review takes effect, and
  reported on every run until someone fixes the key by hand. If the file
  also holds the correctly spelled key, that record wins and the mis-key is
  only reported; if several mis-keys name one path, the latest review counts;
  a key matching more than one path by case is reported and not counted. A
  mis-key is never swept.
- **Still tracked** — Git tracks the key exactly as spelled, or a near-miss
  of it, but the tracker does not audit it: a symlink, a submodule's root or
  anything under it, or a path under a declared subject's root. A symlink
  whose name differs from an audited file only by case is this, not a
  mis-key. Skipped with a warning, never swept.
- **Orphan** — neither the index nor `HEAD` tracks the path (for a directory
  key, nothing tracked lies under it). Skipped with a warning.

**`done` sweeps orphans.** When `done` writes a type's record file it also
removes, in the same locked write, every orphan in that file whose path the
**default branch** has lost as well, and prints each removed path on stderr.
The default branch is read from the local `refs/remotes/<remote>/HEAD`
symbolic ref, never fetched; when no remote names one, the remotes disagree,
or the ref does not resolve, nothing is swept and `done` says so
(`git remote set-head <remote> --auto` records one). An orphan the default
branch still tracks is kept until a later `done` after the deletion lands.
For a declared subject both checks run in the subject's own repository.

Consequences worth knowing:

- **A rename is a deletion.** No rename detection and no transfer: the old
  path's record is swept like any other orphan and the new path starts as
  never audited.
- **The sweep covers only the type being recorded.** A rarely audited type
  keeps its orphans, and its warning, until its next `done`.
- **The resulting diff** is the upserted record plus whole-record deletions;
  every other record in the file is rewritten byte for byte.

## Merging audit records

**TL;DR for resolving a conflict mid-merge:**

| Conflict marker is on… | Resolve to… |
|------------------------|-------------|
| Same `(path, audit_type)` audited twice | the **later** `last_audited_at` (unless one branch obviously did a deeper review) |
| Sort order rewritten by hand | accept either side; next CLI write rewrites in sorted order |

After resolving, do nothing else. The next CLI invocation rebuilds the cache
from the merged JSON automatically, refreshing first whenever `HEAD` or the
index has moved. Run `refresh` by hand only if files were added or renamed on
the merged branch and you want the reconciliation reported; it refreshes
before loading records, so even on a cold cache it reports only real orphans.

When you merge a branch that ran audits, expect the following:

### What auto-merges (no action needed)

- **Different audit types.** Branch A audited code-quality, branch B audited
  doc-quality → different files, zero contact.
- **Different paths under the same type.** Branch A added `app/foo.py`,
  branch B added `app/bar.py` → both land in `code-quality.json` at sorted
  positions that don't touch each other. Git handles this with a normal
  three-way text merge.

### What conflicts (and what to do)

**1. Same `(path, audit_type)` audited on both sides.**

This is rare and almost always means two people parallel-audited the same
file. Pick whichever audit reflects the deeper review — usually the **later
timestamp** (or the one whose commit actually fixed findings rather than just
recorded a no-op pass).

Keep the selected review's timestamp, commit, fingerprint, and note together.
After resolving, the path is fresh only if its current content matches that
review's fingerprint. If the merge combines additional changes to the audited
path, a re-audit is needed.

**2. Same path appears in different sorted positions (shouldn't happen).**

Records files are always written sorted by path; if a hand-edit broke sorting
on one side, you'll see a conflict that looks like the file was rewritten.
Resolve by accepting either side, then run any `done` on that file — the next
CLI write rewrites the JSON in sorted order.

### After the merge

1. **Don't touch the cache.** It's under the git dir. The next CLI invocation
   rebuilds it from the merged JSON automatically.
2. **Run `refresh` if files were added, renamed, or deleted on the merged
   branch.** This reconciles `paths` and applicability against
   `git ls-files`.
3. **Sanity-check counts:** `status code-quality` — the `audited=N` figure
   should equal the number of paths the records count for: the record count
   in `code-quality.json`, less every record the run reported as not counted
   (orphans, still-tracked records, and ignored or ambiguous mis-keys), with
   each group of mis-keys that name one path counted once.

### Pre-merge inspection

```bash
git diff main..feature-branch -- docs/work/audits/records/
```

## Design notes

- Renames drop audit history. The cache row goes at once (cascade delete when
  a path disappears from `git ls-files`); the JSON record survives until the
  next `done` for that audit type sweeps it as an orphan (see
  [Orphan records](#orphan-records)). Re-audit after a rename.
- A nested repository's snapshots and provenance are read in that repository;
  its records remain owned by the control repository. Identical path names in
  different repositories or audit types never share reviewed evidence.
- A control commit that only moves a declared subject's gitlink does not stale
  a control directory audit that contains it: the subject's change belongs to
  the subject's own records. (An undeclared submodule's gitlink still counts,
  as it always has.) Git commands run in a subject drop the caller's
  repository-local variables (`GIT_DIR`, `GIT_INDEX_FILE`, …), which describe
  the control repository, for instance inside a hook.
- Removing a `[repositories.<name>]` declaration prunes its cache rows on the
  next refresh; its committed `records/<name>/` folder stays until a human
  deletes it.
- `done` on an empty file fails with `not applicable … run refresh or check
  the config`, because `done()` gates on applicability. That is the exclusion
  working, not a stale cache — `next` no longer offers such a path.
- The config lists what's *auditable*, not what's *audited*. Adding or
  removing an audit type only changes applicability — existing audit rows are
  preserved.
- Legacy records may still contain `pick_counter`. The tracker reads and
  preserves that field but no longer advances or creates it. Candidate order
  is deterministic, while completing an audit naturally moves that path behind
  older work. Removing the shared mutation prevents otherwise independent
  branch audits from conflicting at the top of every records file.
- **Don't hand-edit records to break sort order.** The CLI rewrites in sorted
  order on every `done()`, but a manual unsorted edit lingers until the next
  write to that file and produces noisy diffs in the meantime.

## Tests

The suite lives in the Workshop checkout, not in consumer repos:
`tests/audit-tracker/`, driven by `tests/test-audit-tracker.sh` under
`make check`.
