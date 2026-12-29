# Changelog

This file records user-visible Workshop milestones. Maintainers update it when
they create a manually initiated milestone tag or GitHub Release.

- **Workshop's own checks follow the cadence guidance.** Each job in the
  checks workflow has a five-minute limit, the workflow runs on pull requests
  and tag pushes and no longer on pushes to `main`, and `make check` runs
  `Tools/check-verification-cadence.sh . --strict`, so a later departure fails
  there. Nothing changes for a repository that mounts Workshop.

- **Verification cadence guidance, with warnings.**
  [`docs/verification-cadence.md`](docs/verification-cadence.md) sets out four
  tiers: a commit check, targeted tests, a pull request check, and a timed
  check that runs only when the default branch changed. A pull request job has
  5 minutes and a pull request run 15 job minutes. It is guidance:
  `Tools/check-verification-cadence.sh <repo-root>` prints warnings and exits
  0, `--observe N` adds what recent pull request runs took, and `--strict`
  is there for a repository that wants the limits enforced. On adoption,
  nothing fails; run the tool and take the warnings one at a time. A job whose
  `if:` pins it to pushes is not counted as a pull request job, and a
  scheduled workflow that verifies nothing can be marked in the file; the
  guidance gives both forms.

- **Workshop requires the `verify` status.** The three Python
  checks keep their existing names. The new job retains individual verdicts
  and rejects missing evidence. See the [verification guide](CONTRIBUTING.md#reading-verification-results).

- **The audit tracker sweeps dead records and reports mis-keyed ones.** `done`
  now removes, from the record file it writes, every record whose path is gone
  from both the checkout and the default branch (the local
  `refs/remotes/<remote>/HEAD`, never fetched; with no unique answer nothing is
  removed), and prints each removed path. A record keyed by a near-miss of a
  tracked path (trailing slash, `./`, letter case) is reported as a mis-key,
  counted under the path it names, and never removed; records for symlinks,
  submodule paths and declared subjects are kept. An explicit `refresh` on a
  cold cache no longer reports every record as an orphan. On adoption, decide
  whether the repository's audit policy delegates these removals to the audit's
  metadata commit, and run `git remote set-head origin --auto` in clones that
  lack `refs/remotes/origin/HEAD`.

- **Task finalization commits automatically.** After readiness passes,
  `task-finalize` commits the finalized brief and related files locally. Cloud
  launches invoke the same skill and pause for the owner when decisions arise.

- **The definition-of-done checker can report what a page declares.**
  `Tools/check-definition-of-done.sh <repo-root> --records FILE` writes the
  profile keys, every stage's requirements or answer, the known gaps, and
  scheduled verification as tab-separated records, read by the same parse that
  produces the verdict, with the validated word beside each value checked
  against a fixed list. Every run that reaches a verdict writes a format line
  and an outcome line; values follow only for a conformant or incomplete page.
  Stdout and exit status are unchanged, with or without the option. The form is
  described under "Records" in `docs/definition-of-done-schema.md`. Nothing to
  adopt: consumers that want the values pass the option.

- **The `ship` skill is now `land`.** Claude Code 2.1.331 added a built-in
  listed as `ship-local (ship)` that shadows a project skill of the same name, so
  typing the command ran the built-in, which always opens a pull request, never
  merges, and reads no repository policy. The new name is also the word the
  verification terminology already uses for this step. Repository policy moves
  from `docs/work/ship/` to `docs/work/land/`, with no fallback: the `land` skill,
  for the current repository and each parent, and the shared cloud dispatcher stop
  and name every file still under `docs/work/ship/`. `docs/shipping-conventions.md`
  is now `docs/landing-conventions.md`. No compatibility redirect is kept under the
  old name. `session-land` keeps its name and now says it commits locally and
  leaves publishing to `land`. On adoption, in the same commit as the Workshop
  pointer: move every file under `docs/work/ship/` to `docs/work/land/`; rerun
  `Tools/sync-skill-symlinks.sh .` so the dangling `ship` links are removed and
  `land` links added; and re-copy
  `docs/templates/cloud-sessions/agent-session-start.sh` over
  `scripts/agent/session-start.sh`, whose live message now names `/land`. The other
  two cloud-session scripts are unchanged.

- **Codex cloud supports an explicit manual launch route.** Repository-owned
  declarations separate stable configuration/version identity, local validation
  and live evidence. The validator renders setup and per-command startup without
  executing it; cloud skills preserve Claude as default and prepare Codex prompts
  only on explicit selection. Automatic startup and CLI dispatch remain unproven
  or deferred. Consumers adopt tracked instructions and verify each environment.

- **Devcontainer images build without keyservers.**
  `Tools/devcontainer/install-toolchain.sh` installs Git LFS, and on request
  Python and Ruby, from pinned upstream releases verified by SHA-256 digests in
  the script. It replaces the `git-lfs`, `python`, and `ruby` Dev Container
  features, which fetch GPG keys from public keyservers and fail the build when
  those are unreachable. On adoption, add the `COPY` and `RUN` lines from the
  devcontainer README directly after `FROM` and remove the matching features
  and lockfile entries in the same commit.

- **The Markdown link check spends its time on links.** Sources are scanned by
  one `rewrite-moved-markdown-links.sh --extract-batch` process per batch instead
  of five processes per file, using the same awk grammar as `--extract` and the
  rewriter, and target repositories' Git listings run concurrently, one submodule
  depth at a time. Output, diagnostics and exit statuses are unchanged; an
  unparseable source still exits 2 without hiding the rest of the repository.

- **Problems own their retirement.** `problem-resolve` verifies and retires
  problem records without requiring Kaizen adoption. Journal evidence survives;
  pending receipts give `kaizen-review` a bounded retention inbox independent of
  its date window. `task-implement` invokes problem verification for linked
  resolved flaws during close-out. `kaizen-resolve` is a compatibility redirect. On adoption,
  refresh skill links and reconcile seeded problem/Kaizen READMEs with
  `docs/problem-lifecycle.md`; do not retain the former same-commit problem
  cascade. Existing journal contents remain unchanged.

- **Target repositories cost what their links use.** An explicit
  `--target-repository` is listed from Git and each linked path is checked on
  disk when a link first refers to it, instead of copying every file in the
  target. A target file is read on first use and keeps those bytes for the
  run; other concurrent changes to a target are not detected. Link outcomes
  are unchanged.

- **Documentation checks evaluate one repository view.** The shared provider
  exposes stable working-tree and exact-index snapshots to shell and Python
  consumers. The Markdown checker now includes non-ignored new files, omits
  unstaged deletions, and reads targets and skip configuration from the same
  view. Submodule targets follow the selected view; unavailable index objects
  are evaluation errors.

- **Journal citations survive retirement.** New entries cite task briefs,
  problem records, and kaizen patterns by slug. Consumers adopt existing entries
  through a recorded one-time migration before moves or retirement, keeping
  journal evidence links and strict whole-tree link checks intact.

- **Parked tasks require a reason and a return condition.** Task moves collect
  the canonical parking note and require a status correction for active work;
  rejected briefs need an individual confirmed move out. Task reports flag
  missing notes, contradictory status, and evidence that return conditions are
  met. Readiness and document conformance reject incomplete notes, including
  on unfinalized drafts. Consumers backfill existing notes when adopting.

- **The retired task-queue skill directory is removed entirely.** Recovery
  guidance now lives in `docs/task-queue-retirement.md`. Consumers refresh
  both skill surfaces after adoption and remove any legacy audit-helper links
  and corresponding local checks before advancing their pin.

- **Work documents share an optional Issues line.** Task, problem, and idea
  templates and authoring guidance link GitHub issues with full URLs, issue
  numbers and titles, and a ` · ` separator. The line stays in the document
  body, and issue closure remains separate from the document's lifecycle.
  Consumers adopt the templates through a Workshop pin update; existing seeded
  README guidance needs a local edit.

- **Task dependency graphs have a standalone strict check.**
  `Tools/check-task-dependencies.sh <repo-root>` reports missing and ambiguous
  prerequisites using the readiness parser. `task-audit` repairs only entries
  whose completion is proven by acceptance and implementation history, preserving
  dependent metadata and reporting unresolved and newly unblocked work.

- Current guidance, tools, and fixtures now use Workshop's public source-of-truth
  terminology. Kaizen graduation guidance requires explicit adoption by pinned
  consumers, mount discovery remains independent of the checkout name, and
  legacy bootstrap and skill-link layouts remain supported.

- **Attribution checks refuse explicit assistant credit.** Adopted Git hooks
  check commit messages; an optional Claude adapter checks supported PR commands.
  Both share a default-on repository opt-out. Container setup seeds missing
  attribution settings while preserving existing preferences.

- **Implementation and shipping guidance use the definition-of-done schema.**
  Readers name the declaration sections they consume, and interactive execution
  discipline now lives under `task-implement` rather than the retired queue.

- **The work-directory contract lists the handoff outbox and parent declaration.**
  `docs/work/handoffs/` and `docs/work/consumed-by.md` now have explicit
  purposes and owners; directory rows cover their documented descendants.

- **Markdown section links are checked by default.** Relative and same-file
  fragments must resolve to GitHub-style headings or explicit HTML anchors.
  Python 3 and a bundled, licensed Mistune parser support offline checking.
  URI and non-Markdown fragment skips are named; fence extraction respects
  opening delimiter and length.

- **Task finalization builds understanding before decisions.** Orientations
  explain the necessary system context before the problem, scale length to
  the reader's needs, and check concept ordering before presenting the decision
  agenda. The interview pause and one-question flow are preserved.

- **Task moves repair links before reporting success.** `task-reprioritize`
  and `task-move` share a procedure that prefers repository-local repair tools,
  preserves inbound and outbound targets across a complete move map, stages
  repairs with renames, and runs the existing link check. Repositories without
  optional tooling use manual verification; repair/check failures stop the move
  workflow. Consumers receive the instructions by advancing their Workshop pin.

- **Audit freshness survives squash merges and rebases.** New records store
  a versioned content fingerprint and resolved provenance SHA. Equal content
  stays fresh even when the original commit disappears, including after an
  exact revert. Explicit revisions must resolve locally and contain the
  audited path; nonancestor commits are accepted for every repository. Legacy
  records derive evidence when readable and otherwise remain stale until
  re-audit, without a manual migration. Directory coverage and bookkeeping
  exclusions are preserved; derived caches rebuild automatically.

- **The devcontainer kit installs an `update-harnesses` alias** in Bash and
  Zsh. It runs the updater from the mounted Workshop checkout, using
  `WORKSPACE_DIR` or `/workspace`, when requested interactively.

- **Workshop setup and pointer-bump guidance names both link generators.**
  Refresh shared skills and standing-rule links together, and commit both
  generated surfaces with the pointer. The new-adopter instructions also
  state the agent-directory and `AGENTS.md` prerequisites.

- **The `never/` problem bucket is renamed `parked/`.** Problem creation,
  discovery, planning, ranking, audit, status, and retirement use `parked/`.
  Existing acceptance decisions and parking reasons retain their meaning;
  automatic ranking still neither parks nor unparks records. Consumers move
  `docs/work/problems/never/` to `parked/` and repair live references in the
  same commit as their Workshop pin advance. The inventory and conformance
  clause 18 reject a leftover old bucket, including an empty one. Historical
  journal entries remain unchanged.

- **The `never/` task bucket is renamed `parked/`.** The bucket held deferred
  work, not rejected work, and its old name led readers to treat its briefs as
  retired. `parked/` holds deferred work nobody is watching; every brief in it
  carries a `## Parked` section stating **Why** and **Unpark when**, with an

- Allow explicitly registered independent repositories to supply captured Markdown link targets in workspace indexes.

  optional `unpark-after: YYYY-MM-DD` frontmatter date, and a parked brief's
  filename never changes. Rejected briefs are deleted with the rationale in the
  commit message, and `blocked` stays a status rather than a bucket. The task
  skills, the readiness search, and `check-docs-work-conformance.sh` read
  `parked/`; the checker's new clause 17 fails on a leftover
  `docs/work/tasks/never/`. The problem-records `never/` bucket is unchanged.
  Consumers adopt the rename by advancing their Workshop pin and, in the same
  commit, running `git mv docs/work/tasks/never docs/work/tasks/parked`,
  rewriting `<tasks>/README.md` and `parked/README.md`, adding a `## Parked`
  section to every brief in it, and deleting briefs that were rejections; hq,
  which reads Workshop `main` without a pin, renames first.

- **Task history checks accept Git revision names.** The inspected commit may
  be `HEAD`, an unambiguous short hash, or a branch name. Both modes resolve it
  to a full commit SHA before comparisons or fallback output; recorded
  `finalized-at` stamps still require a lowercase 40-hex SHA.

- **Legacy service/context hint helpers remain available beside the session
  detector.** `harness_remote`, `harness_project_dir`, and
  `harness_agent_shell` resolve current neutral values and vendor fallbacks
  without changing the detector's classification or authority. The normalized
  remote `unknown` sentinel permits fallback; undeclared hints remain empty.

- **Setup validation reads both global Git configuration files.** A host
  identity file no longer hides the LFS defaults written to the XDG global
  file. Global precedence is preserved, and repository-local settings cannot
  satisfy missing global filters or identity.

- **The build kit installs Python before configuring the Claude launcher.**
  The root package phase supplies `python3`, so launcher installation and PATH
  finalization work before Python Dev Container features are applied.

- **Claude's launcher keeps priority after shell startup.** The build kit
  finalizes its PATH hooks after all harness installers, retaining launcher
  selection when another installer or a login profile prepends native binary
  directories. The image PATH companion edit is still required for commands
  that do not load shell startup files.

- **Three cloud dispatch skills fan a bucket out to Claude Code on the web.**
  `problem-plan-cloud`, `task-finalize-cloud`, and `task-implement-cloud` give
  every eligible record in one bucket its own cloud session running the matching
  stage skill, from a cloud session through the session tools or from a local
  session through `claude --cloud`. They read the records from the default
  branch, skip work already decided, planned, or in flight, print the plan
  before anything launches, verify each session, and report its link.
  `task-implement-cloud` classifies each remaining acceptance criterion against
  the consuming repository's `docs/work/claude-code-web.md`, which must carry a
  "What a cloud session can do" section and may add its own table of examples.
  The shared launch procedure is `problem-plan-cloud/cloud-dispatch.md`.
  Consumers get the skills by advancing their Workshop pointer and re-running
  `Tools/sync-skill-symlinks.sh`; a project that carried local copies deletes
  them first.

- **The local Claude launcher excludes ancestor standing-rule links per
  process.** The devcontainer build kit installs a separate PATH shim that
  preserves native settings and updates; consumers adopt it with an explicit
  image PATH change and a rebuild. It retains each checkout's own rules and
  clean-library inheritance without writing layout-dependent checkout
  settings. Fresh trusted-import runtime evidence is required before rollout;
  the shared regression suite checks argument and settings preservation.

- **Autonomous task execution is retired.** The task-queue command now refuses
  to launch, and shared skills use `task-next` → `task-finalize` →
  `task-implement`. Recover any surviving queued briefs before removing the
  legacy bucket. Interactive execution guidance and the separate audit runner's
  termination helper remain available at their compatibility paths. Consumers
  adopt the retirement by advancing their Workshop pin.

- **`/problem-plan` adds the problem lifecycle's decide stage.** Given one
  record, it gates on the record's current status and any existing plan, widens
  the candidate fixes with a small read-only fan-out when the fix is not
  settled, agrees the approach with the user one question at a time, and hands
  the decision to one or more tasks, a cross-repo handoff, a design, an idea, or
  a `**Disposition**:` line for a flaw the user chose to live with. Accepted
  records park in `never/`. The problem template and problems README seed define
  the Disposition line, and `/problem-status` reports it. Consumers get the
  skill by advancing their Workshop pointer and re-running
  `Tools/sync-skill-symlinks.sh`; seeded problems READMEs do not update
  themselves.

- **Session environment detection has one shared implementation.** Shipping and
  bootstrap use the canonical detector's local/cloud/unknown result and signal
  provenance, preserving source-call compatibility and separating cloud location
  from disposable-checkout permission. The cloud-session kit now includes a
  checked detector seed; adopt it with both bootstrap scripts. Existing pins
  retain their kit contract. Local launchers must declare their environment;
  missing cloud markers no longer imply local execution.

- **Problem records now support attention-horizon buckets.**
  `problem-reprioritize` ranks flaws into now, soon, and later in one staged
  pass, with a read-only dry run and explicit-only parking in never. Creation,
  status, audit, and retirement share an inventory that includes legacy flat
  records and all buckets, rejects duplicate slugs, and includes untracked
  records. Existing collections remain readable; adoption repairs live links
  while preserving immutable journal citations. Consumers adopt through a
  requested Workshop pointer update; no fleet migration is automatic.

- **`/kaizen-resolve` requires justified evidence for each observable.**
  Deterministic checks state cases and coverage; intermittent checks declare a
  case-specific observation plan before testing and report every result. Clean
  samples without sufficient justification cannot authorize retirement. Verified
  fixed problems are deleted despite surviving immutable journal citations;
  consumed journal entries retain their separate citation protection. Lifecycle
  resolution supports an already seeded local README and stops if no source is
  available. Consumer link checks that reject historical links remain adoption
  blockers. Existing consumers need a pinned Workshop update and local policy
  verification to adopt these rules.

- **`/ship` defers a parent pull request that depends on an unmerged child.**
  A parent's checks now run against the gitlinks its candidate commit records
  (`git submodule update --checkout`), as CI sees them. A parent that passes
  only with the child's unmerged commit checked out is a dependent parent: its
  branch is pushed but its PR opens only after the child merges and the
  pointer records the post-merge SHA, and it then waits for its own go-ahead.
  An owning repository's documented pointer or propagation ordering overrides
  the skill's generic timing. `tests/test-ship-skill-rules.sh` guards all
  three rules. The cloud-sessions kit template's `/ship` line says the same;
  copies already placed in consuming repositories are not updated by this
  change.

- **`Tools/check-definition-of-done.sh` checks a definition of done against
  the schema.** A page carrying `## Repository profile` must have the six
  sections in order, the seven profile keys, requirement bullets in the schema
  grammar with values from its vocabulary, a landing enforcement equal to the
  strongest landing requirement, a dated observation citation for any
  `platform-enforced` declaration, one docs-only form under
  `### Docs-only surface`, and a known-gaps list. Every `Command:` must name an
  artifact the repository tracks: a `Makefile` target, a tracked path, or the
  `run:` value of a tracked workflow step; a bare tool invocation such as
  `uv run pytest` fails. A path inside an uninitialized submodule is reported
  `unavailable` (exit 0, an incomplete verdict). An older single-table page is
  reported as transitional. `--conformant` makes transitional and incomplete
  exit 1; Workshop's own `make check` uses it. Clause 6 of
  `Tools/check-docs-work-conformance.sh` now delegates to this checker, so
  **an adopter whose page is already in the schema shape is checked strictly
  on its next Workshop pointer advance**: wording outside the vocabulary,
  a `Commands:` label, or a command naming no tracked artifact turns clause 6
  red. Older pages keep passing clause 6 as transitional. The same change
  resolves the conformance script's bundled siblings before it enters the
  repository root, so it also works when invoked by a relative path with a
  root other than `.`.

- **`CLAUDE.md` is retired.** A repository now carries `AGENTS.md` plus
  `.claude/rules/` links to the three standing rules
  (`.claude/rules/<rule>.md -> ../../<mount>/docs/<rule>.md`), with Claude-only
  content in real topic files beside them and no `CLAUDE.md` at all.
  `Tools/check-agent-surfaces.sh` checks that layout: check 1 fails on a
  `CLAUDE.md`, `.claude/CLAUDE.md`, or `CLAUDE.local.md` anywhere from the
  repository root up to `/` (per-user `~/.claude/CLAUDE.md` exempt), check 2 on
  a standing-rule link that is missing, dangling, or opens with the wrong
  heading, check 3 on a rules link with no plain link in `AGENTS.md`, and check
  5 measures `AGENTS.md` plus every rule file without `paths:` frontmatter and
  never skips. Check 14 is retired into check 2. **An adopter's next Workshop
  pointer advance fails its agent-surfaces check until it converts:** delete
  `CLAUDE.md`, run the new generator `bash <mount>/Tools/sync-rules-symlinks.sh .`,
  move Claude-only sections into `.claude/rules/<topic>.md`, and link any
  repo-local `@` import by hand. The cloud-sessions kit's
  `claude-md-cloud-section.md` is now `cloud-sessions-rule.md`, deployed as
  `.claude/rules/cloud-sessions.md`. In `docs/harness-agnostic-repos.md`,
  "Why the bridge still exists" is now "Why the rules links exist"
  (`#why-the-rules-links-exist`); repoint links to the old anchor. The
  devcontainer kit's Claude settings now set
  `pluginConfigs.cc-plugin-agents-md@builtin.options.instructionFiles` to
  `claude-md-and-agents-md`, which a container picks up on its next rebuild.

- `Tools/check-markdown-links.sh` percent-decodes targets before testing that
  they exist, so `[guide](my%20docs/guide.md)` finds `my docs/guide.md`; the
  shared extractor still returns targets byte for byte. A repository may list
  sources to skip in a root `.markdown-links-skip` file — one plain path per
  line, a trailing `/` for a directory, `#` comments for the reason — and each
  skipped source is named. Wildcards, absolute paths, and `..` entries exit 2;
  an entry that matches no tracked Markdown file fails the check. A source
  outside the link grammar still exits 2, but no longer stops the run: every
  other source is checked and reported first. The final `Markdown links valid`
  line is unchanged.
- `Tools/rewrite-moved-markdown-links.sh` no longer reads footnote definitions
  (`[^1]:`) as reference definitions, in either mode; links in footnote text
  are handled like any other inline link. Rewrite mode no longer corrupts an
  inline link that does not start its line: it used to copy stray bytes of the
  old target in front of the rebased one (`See [a](../x.md)` could become
  `See [a](../x../../x.md)`). Documents moved by an earlier rewrite, including
  kaizen journals migrated by `Tools/migrate-kaizen-journal.sh`, may carry such
  links and are worth a link check.

- `Tools/check-command-signal-hygiene.sh` judges a command verdict-bearing only
  when the verdict-bearing program is what actually runs. Reading a test script
  (`grep -n x tests/verify-a.sh | head`, `cat tests/test-x.sh | head`) or naming
  a runner as an argument (`grep -n pytest notes.txt | head`) is no longer
  denied by the f1 or f3 screen. Runs reached through a subshell, substitution,
  assignment, `env`/`time`/`timeout`/`nice`/`sudo`, an interpreter
  (`bash -x script.sh`), `python -m`, or a package runner (`uv run`, `npx`,
  `pnpm <bin>`) are still denied. Consumers get the narrower screen on their
  next Workshop pointer advance.

- A repository's root is now an audit target: the directory `.`, selected only
  by the literal include pattern `"."` (no wildcard reaches it, so existing
  configs gain no new candidates). `include = ["."]` on a `readme-quality`
  directory rule audits the top-level `README.md`, of the control repository or
  — with `repository = "<name>"` — of a declared nested repository, which
  `--repository <name> --path .` also targets. A root audit is stale after any
  content commit, but in the control repository a commit that only changes
  audit records no longer stales the root or any directory above
  `docs/work/audits/records/`. The tracker's derived cache rebuilds itself once
  on upgrade.

- The audit skill family can audit a separately versioned repository nested
  inside the one that holds the audit config — a submodule or a plain nested
  clone — without installing anything in it. Declare it under
  `[repositories.<name>]` in `docs/work/audits/config.toml`, point target
  rules at it with `repository = "<name>"`, and pass `--repository <name>` to
  `audit-and-fix`, `audit-next`, `audit-done`, the selector, or the tracker's
  `next`, `status`, `validate-path`, and `done`. Its records join the existing
  `docs/work/audits/records/<type>.json` layout one level down, at
  `records/<name>/<type>.json`, still committed in the control repository, and
  its staleness follows its own history. A missing or uninitialized nested
  repository is an error, never an empty queue. JSON results now always carry
  a `repository` field (`"self"` for the control repository), and the tracker's
  derived cache rebuilds itself once on upgrade. Single-repository configs,
  records, commands, and selection order are unchanged.

- Added the `thought-create` and `thought-finalize` skills for a repository's
  `docs/work/thoughts/` folder. `thought-create` captures a note there,
  creating and seeding the folder where it is absent. `thought-finalize`
  decides with the user what a thought becomes — a task, a problem record, an
  idea document, a record, an amendment, a kaizen entry, or nothing — hands it
  to that artifact's owner, and deletes the thought in the same commit. The
  thoughts-folder seed is `docs/templates/thoughts/README.md`. A new
  idea-document genre ships with them: `docs/templates/idea-doc.md`, a
  `docs/templates/ideas/README.md` seed for `docs/planning/ideas/`, and a
  matching section in the documentation style guide.

- `Tools/claude-code-web.py validate` now accepts a Claude Code on the Web
  session's proxy origin, `http://local_proxy@127.0.0.1:<port>/git/<owner>/<repo>`.
  Inside a session, `git remote get-url origin` returns that address, so every
  configured repository failed validation in its own cloud session with "origin
  is not a supported GitHub repository URL".

- `Tools/cloud-git-lfs.sh hydrate` now also requires the index to agree with
  the hydrated files. `git lfs pull` exits 0 even when its index update fails,
  which leaves `git status` listing every pulled file as modified. A pull now
  repairs those entries, and `--verify` reports them. The census also stops
  counting uncommitted edits to LFS files as unhydrated placeholders.

- Added `Tools/cloud-git-lfs.sh` and `docs/cloud-git-lfs.md` for repositories
  that track files with Git LFS in Claude Code on the Web. One `session` call
  installs the credential fallback git-lfs needs before the session proxy can
  authorize it, installs git-lfs's `pre-push` hook under Workshop's
  `core.hooksPath`, and hydrates with a positive census. It is meant to replace the
  per-repository copies of plunk-godot's fallback helper once consumers adopt it.

- Added a canonical prose template and the `problem-create`, `problem-status`,
  and `problem-audit` skills for recording and reassessing flaws that exist
  today. Kaizen routing and the seeded problems guide now share that template,
  while retirement remains evidence-gated through `kaizen-resolve`.

- Reshaped the definition-of-done convention into a short always-loaded rule
  and an on-demand schema, `docs/definition-of-done-schema.md`. Every
  repository's `docs/work/definition-of-done.md` now answers six questions in a
  fixed order — repository profile, pre-commit feedback, landing requirements,
  release requirements, deployment requirements, known gaps — with
  applicability, evidence type, enforcement, and evidence state as separate
  fields, per-clone preconditions inside the verdict, and the `DOCS-ONLY`
  block in a defined position. A canonical template and a scratch-repository
  test ship with it, and Workshop's own page is the first migrated example.

- Moved the task queue out of the public repository. Maintainer planning for
  Workshop work, including cross-repo handoffs addressed to Workshop, now lives
  in the private `OMGBrews/workshop-dev` wrapper; `docs/work/` keeps only the
  definition of done and the consumed-by declaration.

- Made standard cloud-session bootstrap adoption a validated invariant. A
  `configured` repository that declares the public Workshop submodule must now
  carry both canonical kit scripts byte-for-byte, both executable, and register
  the wrapper as a complete `SessionStart` hook object. The relationship is read
  from `.gitmodules` rather than a resolved symlink, so an uninitialized mount —
  the shape that leaves every shared skill silently unregistered for a whole
  session — is a failure rather than an exemption, and both public Workshop URL
  spellings are recognized.

- Standardized cloud setup scripts on `scripts/agent/cloud-setup.sh`, with a
  versioned absolute-path dialog stub and validator coverage for the stub and its
  executable target.

- Defined four proportionate verification profiles for content or scaffold,
  active local software, shared or released software, and production or
  deployed systems. The guidance selects by current role and risk, strengthens
  defaults for sensitive or difficult-to-recover work, and avoids inventing
  automation for lifecycle stages a repository does not perform. A reusable
  classification fixture and checked bidirectional navigation support
  reader-side trials.

- Standardized `docs/work/tasks/focus.md` as a compact direction document with one
  public contract, a `focus-update` writer skill, and mechanical conformance checks for
  its 15-line ceiling, labelled deferrals, dates, and task-brief links. Task selection,
  reprioritization, and session landing now share the artifact definition without
  sharing their distinct ranking behavior.

- Published the `ship` skill. Coordinated pull-request delivery — child-first
  merges, post-merge pointer bumps, and the parent declarations in
  `docs/work/consumed-by.md` that drive them — is now a shared skill any
  consumer receives by moving its Workshop pin and re-running
  `Tools/sync-skill-symlinks.sh`. `Tools/normalize-remote.sh` and its
  regression test came with it, so the skill has no dependency outside this
  repository, and `docs/session-return-durability.md` publishes the
  cloud-session return measurements its Phase 5 rules rest on. The
  `consumed-by` grammar narrowed at the same time: a declaration line is an
  `owner/repo` pair, and the unused `fleet` reserved word is gone from both
  the skill and `check-docs-work-conformance.sh`.

- Added the repository-owned Claude Code Web environment standard. Every fleet
  repository can now archive a configured or explicit negative state at
  `docs/work/claude-code-web.md`; the shared validator checks its sentinel JSON,
  secret-safe variable declarations, network policy, exact setup script, and
  Claude settings projection, and can render human or normalized fleet views.
  The narrow `claude-web-session` skill uses that declaration for environment
  and repository selection without implying permission to launch or apply it.

- Added the fleet's canonical verification terminology: checks produce
  evidence, definitions of done state requirements, and boundary-qualified
  gates control commit, landing, release, or deployment transitions. Standing
  instruction delivery, cloud-session recovery, conformance checks, shared
  task guidance, and a reusable classification fixture now use and enforce the
  same vocabulary.

- The devcontainer build kit now gives Claude Code, Codex, and Oh My Pi the
  same prompt-entry behavior: `Enter` inserts a newline and `Shift+Enter`
  submits. Existing harness configuration is preserved, startup validation
  checks the mappings, and the devcontainer guide documents live application
  plus VS Code's one-time host-terminal binding.

- `sync-skill-symlinks.sh` now generates `.claude/skills/README.md` in each
  consumer, the signpost saying that folder is symlinks and that skills are
  authored in `.agents/skills/`. It names the shared tree as actually mounted
  and is rewritten on every run, so the text cannot drift between repos.
  `check-agent-surfaces.sh` and `check-skill-roster-freshness.sh` now count
  skills — directories and the symlinks standing in for them — so a plain file
  on either surface is neither reported as a broken bridge link nor announced
  as a stale skill roster.

- `migrate-kaizen-journal.sh` now rebases supported relative Markdown links as
  it relocates entries, with an atomic refusal for ambiguous active link syntax.
  `check-markdown-links.sh` shares that bounded grammar, skips and names
  repository-escaping targets and unavailable submodule mounts, and validates
  populated submodule targets.

- Shipped the fleet's public shipping convention: `docs/shipping-conventions.md`
  states how finished code and docs land — gates first, direct push from an
  authorized local session or a PR where one is required, consent never implied
  — and is summarized in the standing `docs/definition-of-done.md` so every
  standing-rule importer receives it through its existing Workshop mount.
- Retired the legacy whole-tree documentation audit skill. Its judgment half is owned by the
  `audit-and-fix` skill's `doc-quality` and `readme-quality` lenses, and
  whole-tree link integrity by `Tools/check-markdown-links.sh`; the auto-fix
  pass and the guaranteed style-source fallback were dropped by decision.
- Workshop is now the hand-authored source of truth; public contributions use

- Workshop is now the hand-authored source of truth; public contributions use
  the pull-request workflow and private vulnerability reporting.
- `Tools/devcontainer/` publishes a project-neutral `install-packages.sh` and a
  mount-agnostic `post_install.sh`, so a consuming image can source its whole
  container layer from Workshop instead of keeping a private copy.
- New `audit-and-fix` skill family — `audit-and-fix`, `audit-next`, and
  `audit-done` — with the audit tracker that powers them bundled inside the
  skill (`audit_tracker/`, stdlib-only Python ≥ 3.11, no venv needed). A repo
  opts in by committing `docs/work/audits/config.toml`; records live at
  `docs/work/audits/records/<type>.json` as text-mergeable JSON; the derived
  SQLite cache lives under the git dir. Repos without the config get a
  distinct "not opted in" outcome and validated `--path`-only audits. The
  tracker now exposes machine-readable selection and path validation, the
  workflow has sequential fallbacks for harnesses without subagents, and audit
  records are committed after the content commit whose `HEAD` they store.
- The `docs/work/` conformance checker gained clause 17: an opted-in
  `docs/work/audits/` must carry its declaring `config.toml` and parseable
  JSON records.

## Environment-aware shipping

The shared ship skill now supports local direct pushes and cloud pull requests,
with repository policy in `docs/work/ship/<environment>.md`. Repositories that
require PRs locally declare that route in `local.md`; bundled defaults never
override branch protection. The rewrite preserves dependent-parent deferral,
adds shared-working-tree safeguards, and requires explicit repository policy
for standing merge delegation. Consumers receive it by advancing their pin and
restoring the shared skill link; prototype hook details stay in local policy.

## Release policy

Tags and GitHub Releases are maintainer-initiated, immutable identifiers for
the exact checked commit. Continuous integration validates each pushed tag with
`make check`; Workshop makes no release-cadence or semantic-versioning
compatibility promise.
