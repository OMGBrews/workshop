---
name: task-finalize
description: Verify the given task against HEAD, orient the user before anything is asked of them, resolve its open questions interactively, write the recommended solution, and commit the finalized brief after readiness passes. Requires a task name or path — it never picks a task itself.
---

# Finalize Task

Prepare a task for execution by a later session: verify the task's claims against the codebase at HEAD, sketch the intended approach and red-team it with isolated subagents, bring the user back up to speed before anything is asked of them, settle its open questions one at a time in conversation, record the resolutions in a `## Decisions` section, write a `## Recommended solution` where the analysis determines one, and validate the task against the readiness rules.

**Run this on the strongest model available.** Finalization is the moment it earns its keep: this skill locks in the decisions and the design a later implementer will execute, and a weak call here is inherited by every session that picks the task up. If you are on a weaker model, say so and offer to switch before Phase 3.

**Arguments**: a task filename (with or without `.md`) or full path — **required**. This skill finalizes the task it is pointed at; it never picks one.

## Repo conventions (resolve first)

- **Tasks root**: `docs/work/tasks/` — written as `<tasks>/` below. If none exists, print "No tasks directory found — invoke the `task-create` skill to scaffold one." and stop.

Invoking this skill authorizes one local commit for a completed finalization. After readiness passes and the brief is in `<tasks>/finalized/`, commit the finalization changes and report the hash. Publishing is outside this skill.

---

## Phase 1 — Resolve the Task

**The task argument is required.** Resolve it against `<tasks>/{now,soon,later,finalized,parked}/`, accepting a bare name (with or without `.md`) or a path. Autonomous execution is retired. Recover a legacy queued brief through `task-move` after checking for surviving work before finalizing it.

One match → use it, printing the resolved path before continuing. Anything else — no argument, no match, or several — stop and say which it was.

Snapshot the brief’s pre-run state with `git status --porcelain -- <task-file>`. For an existing tracked brief, inspect `git diff HEAD -- <task-file>` to capture both staged and unstaged edits. Record whether the brief is new to HEAD. Phase 9 reports pre-run content included in the commit.

---

## Phase 2 — Parse the Task

Read the task file end-to-end. Identify:

- The `## Open questions` block (may be absent, empty, or contain free-form content).
- Existing `## Decisions` section, if any (we'll append to it rather than duplicating).
- The YAML frontmatter fields: `status`, `effort`, `priority`, `dependencies`.

Extract individual **open questions** from the Open questions section as best you can. The section is free-form, so be flexible:

- Bullet/numbered list items → one question per item.
- Paragraphs separated by blank lines → one question per paragraph.
- A single block of prose with multiple `?` → split sensibly.
- HTML comments (`<!-- ... -->`) are guidance, not real questions — skip them.

While parsing, resolve the bundled checker from this skill's **physical** directory, so a project-level `.agents/skills/task-finalize` or `.claude/skills/task-finalize` symlink never makes it inspect the `workshop/` worktree:

```bash
skill_dir="$(cd -P "$(dirname "$(readlink -f .agents/skills/task-finalize/SKILL.md)")" && pwd)"
checker="$skill_dir/check-task-readiness.sh"
history_helper="$skill_dir/task-history-baseline.sh"
readiness_rc=0
readiness_output="$(bash "$checker" "$task_file")" || readiness_rc=$?
printf '%s\n' "$readiness_output"
printf 'EXIT=%s\n' "$readiness_rc"
```

Read the checker's numbered `FAIL` and `WARN` records as the structural agenda. Exit 1 is expected at this point: open questions or the not-yet-written `finalized-at:` stamp are normal pre-finalization failures, not a reason to skip the interview. Exit 2 is a usage or repository-context error; stop and fix that before continuing. Structural gaps the checker reports — a placeholder Goal, no real acceptance criteria, empty stopping conditions — join the interview agenda (assembled in Phase 4a, settled in Phase 5), so they surface before the interview instead of as failures after it.

---

## Phase 3 — Verify the task against HEAD

The task document is a **cache of code observations made at some past commit**, and the codebase has moved since. Resolving open questions from the document's own premises risks locking in decisions against a stale worldview — and handing on a brief that instructs the implementer to build something that already exists (or no longer applies). Verify first, then ask. **This phase is mandatory**, even when there are no open questions.

**Scoped paths** below means: the paths named in `## Scope`, plus every file cited in `## Context` and the open questions.

1. **Record the inspected commit**: `git rev-parse HEAD`. Phase 6 derives the conservative baseline it stamps from this SHA. If `git status --porcelain -- <scoped paths>` reports uncommitted changes, the tree you are about to verify is not any commit the stamp can describe — say so, and either get that state committed first or carry the caveat into the Phase 9 report. (The task file's own pre-run state is Phase 1's snapshot, not this check.)
2. **Classify each scoped path before trusting anything git says about it** (`git ls-files --error-unmatch -- "<path>"`). Tracked here → the history probes below mean something. On disk but untracked here — gitignored, or another repository's file; hq tasks naming `workshop/` paths hit this every time → git in this repo says nothing about it: verify it by reading, and run any history probe in the repo that owns it. Absent entirely → that is a finding (the construct is gone, or the brief's path was always wrong), never a silent skip. This step exists because `git log` over a wrong path prints the same nothing as "no drift".
3. **Read every file the task cites** (in Context, Scope, and the open questions). For `file:line` references, confirm the cited construct is still there; where it moved, re-anchor by symbol + quote (see the drift rules below).
4. **Classify history before constructing a range.** For a `finalized-at:` value, run `bash "$history_helper" check "$task_repo" "$inspected_commit" "$finalized_at"`. `STATUS=usable` permits `git log --oneline <baseline>..HEAD -- <scoped paths>` and a matching `git diff`; `STATUS=reverify` means verify every claim, cited construct, recommended-solution premise, and acceptance criterion directly against current files, while stating the helper's reason. Never retry the unusable SHA through a fallback. For an unstamped brief, classify its creating commit with the same helper before using it; an uncommitted brief has no vintage and relies entirely on direct verification. A helper execution error must be reported; continue with direct verification only where current files remain inspectable, otherwise stop. Never substitute a date (`--since`), a nearby commit, or the commit that edited the stamp. Skim any usable-range commit that plausibly touches the task's claims.
5. **Spot-check the strongest factual claims** with grep — "X is never assigned", "nothing checks Y", "the only place that does Z". Absolute claims are exactly the ones that rot silently, and they are usually one `grep -rn` away from confirmation or refutation.
6. **Verify the contract, not just the narrative.** Walk the acceptance criteria against HEAD and note each as met, partially met, or no evidence — landed work that already satisfies a criterion is exactly the "build something that already exists" failure this phase exists to catch. A contract change (ticking, dropping, rewording a criterion) is proposed to the user in Phase 5, never applied silently. Then check `dependencies:`: the completion convention deletes finished briefs, so a slug matching no task file is ambiguous — disambiguate with `git log --diff-filter=D --oneline -- "<tasks>/**/<slug>.md"` (deleted-as-completed → propose removing it from the list; no deletion either → a typo to fix). A dependency still open means Phase 7 would be designing against code that does not exist yet; the brief must say so.
7. **Scale depth to `effort:`**: for `small`, reading the cited files suffices; for `medium`/`large`, also fan out an `Explore` subagent over the scoped subsystem so the verification isn't limited to the paths the (possibly stale) task happens to name.

Then act on what you found:

- **If verification shows the task is already done or no longer applies, stop finalizing** — Phases 4–9 assume a task worth handing on. Already done (the work is in the tree, the criteria are met, only the brief never closed) → say so and offer the `task-implement` skill, whose close-out path owns that state. Moot (the premise is gone, superseded, overtaken by other work) → present the evidence and recommend deletion or reprioritization — the proposal is the whole deliverable here: this skill deletes and moves nothing, and acting on the recommendation (removing the file, or re-bucketing via the `task-move` skill) is the user's, outside this run. Do not resolve open questions about work that should not happen. Either disposition message is also the user's first contact with this task in a long while — apply Phase 4b's context-first explanation and comprehension review to the disposition: explain the necessary arrangement before why the task is done or moot. Omit the interview agenda and readiness exits because no interview follows.
- **Rewrite `## Context` / `## Scope` so they are true at HEAD.** Say what changed and name the commits that changed it — the implementer should inherit the corrected history, not rediscover it. Prefer **durable anchors** — a symbol name plus a short greppable quote (`` `run_tools`'s `if isinstance(result, Exception)` branch ``) — over bare line numbers, which rot fastest; keep line numbers only as a secondary convenience.
- **If verification answers or moots an open question, don't silently drop the question.** Carry the evidence into the Phase 4a prep and let the user confirm the evidence-based resolution in Phase 5 — the answer changed because the ground changed, and the user should see that.
- **Re-check `effort:` and `priority:`** against the corrected picture. If verification resized the task (machinery already landed; the problem grew), propose the change alongside the Phase 5 questions.

---

## Phase 4 — Prepare the interview, then orient the user

An empty agenda skips this phase and Phase 5 — but the agenda is not known
until 4a's solution review has run. Zero open questions and no Phase 2–3
proposals (structural gaps, contract, effort, priority, dependencies) only
says the *author* asked nothing; for a `medium`/`large` task, 4a's sketch and
review still run, and can put items on that empty agenda. Skip exactly when
nothing comes out of them either — and immediately for a `small` task, which
gets no review.

Invoking this skill is usually the user's first look at the task in weeks. The
interview asks them to decide things, and a decision made without footing is a
coin flip recorded as a decision — so before any question is asked, this phase
builds the footing. Until 4b, nothing here is shown to the user, and the task
file is edited in exactly one case: a brief defect adopted from the review's
evidence (4a).

### 4a — Sketch the solution, red-team it, then prepare the interview (internal)

First, sketch the intended approach end-to-end, internally: which constructs
change, in what order, what each change does — working notes, not the Phase 7
section. The sketch exists because forks surface when the road is walked, not
when it is described. Phase 7's loopback already catches them, but only after
the interview is over; walking the road now moves that discovery to where the
user is still in the room.

For a `medium`/`large` task, dispatch two read-only subagents (`Explore`)
against the sketch — `small` tasks skip them, as with Phase 3 step 7's
fan-out. Both prompts carry the same two clauses: **every finding must cite
file and line**, and **"no findings" is a success state, not a failure to
perform** — the subagent is checking an approach, not justifying its
dispatch.

- **Refutation** — gets the sketch and the task file. Its one job: find a
  concrete reason this approach fails against HEAD.
- **Blast radius** — gets the change surface (the files and symbols the
  sketch touches). Its one job: walk one hop outward — callers, consumers,
  integration points — and report what the change would affect that the
  brief never mentions.

Adjudicate the returns yourself; raw subagent output never reaches the user.
A finding without code evidence dies. Sort each survivor by what it is:

- **A genuine fork** — two reasonable implementers would deliver materially
  different things, and neither code nor repo convention settles which —
  joins the agenda as a question.
- **A design wrinkle** — real, but any competent design just handles it — is
  held for the `## Recommended solution`, which already owes the implementer
  its wrinkles (Phase 7).
- **A defect in the brief** — a wrong path, a stale claim Phase 3 missed —
  is fixed in the document now.
- Everything else is discarded, unrecorded.

The fork bar is deliberately high: every question the review adds spends the
scarcest resource this skill manages, the user's attention. When in doubt,
record the design wrinkle in Phase 7.

Then work every agenda item — the open questions, Phases 2–3's proposals,
and the review's surviving questions — to a presentable state *before*
anything is shown to the user:

- Assemble the evidence the item turns on from Phase 3's findings; where the
  analysis needs a read or grep Phase 3 didn't make, make it now, not
  mid-interview.
- Enumerate the candidate answers with genuine trade-offs and form a
  recommendation with its reasoning — the material 5a's question messages are
  built from.
- Note the facts the item's discussion will rely on.

Prepare the explanatory prerequisites alongside those decision facts: what the
relevant system does, whom it serves, how its normal operation works, and why
the arrangements the problem depends on exist. Identify the concepts a reader
must understand before the problem or any remaining choice makes sense. Ground
this context in Phase 3 evidence; make additional reads now where necessary.

Put necessary understanding into the orientation even when it supports only
one remaining decision. Keep option-specific facts, trade-offs, and advocacy
for that question's interview turn. The distinction is explanatory context
versus choosing an option, not how many agenda items use a fact. Omit background
that helps explain neither the problem nor the decisions.

Order the agenda by leverage: Phases 2–3's proposals first — they change the
premises the questions stand on — then the question whose answer constrains
the most others. Prep for later items is provisional: earlier answers reshape
them, and 5a revises before presenting rather than presenting as planned.

Nothing from this step is shown yet, and the card must not front-run the
interview: recommendations, trade-offs, and advocacy stay in Phase 5. Tailored
means the *context* is chosen for the decisions ahead — not that the decisions
arrive pre-argued.

### 4b — Orient the user

Present one orientation, then stop and let the user set the pace. The
“orientation card” can use whatever layout and length the task warrants. Assume the user remembers neither
the task nor the subsystem. Use established understanding from this conversation
to avoid repetition, never the apparent recency of the task file.

Build understanding before asking for a decision. Explain in this order:

- **Necessary context:** What does this part of the system do, for whom, and
  how does the relevant mechanism work? Explain why the arrangements the
  problem depends on exist.
- **The problem:** What is missing, broken, or inconsistent, according to
  current evidence? Use `**In brief**:` as a starting point where present,
  corrected by Phase 3, not as a substitute for explanation.
- **Why it matters:** Explain the concrete effect on users, maintainers, or
  future changes. Distinguish observed defects from inferred or unestablished
  consequences where material; do not add a ritual disclaimer to every task.
- **The intended work:** Explain the outcome, scope boundary, and why an
  apparently obvious fix may be insufficient. Integrate relevant drift by its
  practical effect.
- **The remaining decisions:** Give the agenda in 4a's order and explain what
  each answer changes. Keep an explicit decision list for Phase 5's numbered
  turns, including when there is only one decision. Save recommendations and
  option-specific trade-offs for the interview.

This is an explanatory progression, not five required visible headings. Use
connected prose, introducing terms before relying on them and explaining
relationships as well as definitions. Prefer plain descriptions over
repository-specific names; include names and paths when they help the reader.
Scale length to necessary understanding, without screen or sentence caps.
Straightforward tasks should remain concise; complex tasks may need several
paragraphs. Do not withhold essential background until the user asks for it.

Before sending, review comprehension: could an unfamiliar reader explain the
current arrangement, the defect, why it matters, the intended outcome, and
what remains to decide from this message alone? Check concept ordering and
rewrite passages that depend on unstated technical or historical knowledge.
Optional depth can be offered after that footing is supplied.

These plain-language and comprehension rules also apply to Phase 3's early-exit
dispositions and Phase 5's question messages. Adapt the explanation to their
purpose; do not repeat the whole orientation on every question. Reader-side
trials are described in [the orientation fixture](orientation-fixture.md).

End the turn in prose with the three exits visible:

> Ask me anything about this, say **ready** for question 1 of N, or say
> **take your recommendations** to see the whole batch at once.

Loop on the user's questions until a clear affirmative — the 4a prep usually
already holds the answer; where it doesn't, go look rather than improvising.
**ready** (any clear affirmative) advances to Phase 5. **take your
recommendations** jumps to 5b's wholesale path: present every prepared
recommendation with a one-line reason, and on the user's confirmation give
each its own **Recording:** line.

---

## Phase 5 — Resolve open questions by discussion

Skipped exactly when Phase 4 was skipped. Proposals without open questions
still use 5a's shape — one per turn, evidence first, a **Recording:** line on
convergence.

Open questions are settled **in conversation, one question per turn** — never
through a question popup.

### 5a — Discuss, one question per turn

Follow the order Phase 4a prepared and the orientation presented — the user
saw that list and may have reordered or pre-answered against it; honor that.
The orientation already did the roadmap's job, so open directly with the first
question, numbering every turn against the orientation's decision list
("question 2 of 5").

Each question message assumes **the orientation card and nothing else** — not
the task document, not earlier threads beyond their **Recording:** lines. The
option-specific facts 4a held back arrive here, in the turn that needs them.
Necessary explanatory context was already supplied by the orientation; repair
any newly discovered gap before asking the user to choose.

For each open question, post one message containing:

1. **The question**, quoted from the task (trimmed, not paraphrased), and why it
   exists — what the decision impacts (cost, risk, scope, blast radius), in
   plain English, with paths where they help.
2. **Epistemic status**: what you **verified against code in Phase 3** versus
   what you are **assuming from the document**. If verification changed the
   question's premises or effectively answered it, lead with that evidence —
   "verified" versus "assumed" is the whole ballgame.
3. **The candidate answers**, each with genuine trade-off analysis — enough that
   the user could argue for any of them, not one-line labels.
4. **Your recommendation and its reasoning.**

Then **stop: end the turn in prose, no tool call after the context block**, so
the full picture is the last thing on screen and the user replies in the
conversation. Keep the block self-contained and skimmable.

Iterate until the question converges: answer follow-ups, sharpen or add
options, absorb corrections. Answers to earlier questions often reshape later
ones — that is the point of going one at a time; revise the later questions
before presenting them rather than presenting them as originally planned. An
answer that misreads a premise is an orientation gap, not a user error:
re-ground that one premise in plain terms, then re-ask.

Two ways out mid-phase, both legitimate. An answer that undermines the task's
premise — the work is moot, already done, or belongs elsewhere — ends the
interview: return to the Phase 3 disposition (close-out, deletion,
reprioritization) instead of resolving questions about work that should not
happen. And the user stopping early is a valid outcome, not a failed run:
record what converged, leave the rest open, and let readiness fail on them
(Phase 8) — the brief is partially decided and should say so.

### 5b — Record each resolution

When a question converges, restate the outcome in a single line before opening
the next question:

> **Recording:** <the decision, in one or two sentences>

That line is the decision record — Phase 6 copies its text into `## Decisions`
verbatim.
Decisions is read by a later session that does not have this conversation, so
the line states the decision itself — never a pointer like "as recommended" or
"per the above". If the user corrects a Recording line, re-issue it corrected,
and when a later answer contradicts an earlier Recording, surface the conflict
and re-issue that line too; the last version stands.

Special cases:

- The user answers in multi-paragraph prose worth preserving whole → mark it
  multi-paragraph for Phase 6 formatting and carry their words, not a summary.
- The user accepts your recommendations wholesale ("take your recommendations
  for the rest" — mid-interview, or from the orientation before any question
  was asked) → fine, but each remaining question still gets its own
  **Recording:** line stating the decision — one message may carry them all —
  so the Decisions diff stays complete.
- The user explicitly defers a question → **keep** it in the Open questions
  section and write no Decisions entry: the question staying open is the
  record, and a Decisions bullet would only duplicate when a later run
  resolves it. The task will fail readiness on it (Phase 8) — that's
  intentional. A deferred question the *review* raised (4a) was never in the
  section — Phase 6 adds it there, worded exactly as the conversation asked
  it.
- A decision spins off work that doesn't belong in this brief → create the
  follow-up as its own task file from the `task-create` skill's template,
  naming the new file in the question's **Recording:** line.

---

## Phase 6 — Record the resolutions

Edit the task file:

1. Insert (or extend) a `## Decisions` section. Placement: immediately after `## Stopping conditions`; if that section is absent, immediately before `## Out of scope`; if both are absent, at end of file. If the section already exists, append new entries to it.

2. Format each resolution as a single bullet:
   ```
   - **Q: <original question text>** — <the final **Recording:** line's text, verbatim>
   ```
   For multi-paragraph answers, use a sub-heading instead:
   ```
   ### <short version of the question>
   
   <user's multi-paragraph answer>
   ```

3. Remove from `## Open questions` **only what this run accounted for** — the questions resolved in Phase 5. Deferred questions stay, and so does anything else still sitting in the section; a deferred question the solution review raised (Phase 4a) is *added* here, worded exactly as the conversation asked it — deferral keeps a question in the brief, and a review question was never in the file to keep. Delete the heading itself only when those removals leave it empty — nothing left but whitespace and HTML comments, which readiness rule 6 (Phase 8) already treats as resolved — and take any leftover comments with it.

   Never clear the section wholesale. Leftover text means Phase 2's extraction missed a question, which was therefore never asked — leaving it in place fails rule 6 in Phase 8, and that failure is how it surfaces. Deleting the section would erase the question and pass.

4. Apply the contract and frontmatter changes the user confirmed through a **Recording:** line — a ticked, dropped, or reworded acceptance criterion, or any frontmatter field the discussion corrected (`status:`, `effort:`, `priority:`, `dependencies:`) — Phases 2–3's proposals, settled in Phase 5. A change with no Recording line behind it does not belong in this phase.

5. Select and stamp the comparison baseline. Run `bash "$history_helper" select "$task_repo" "$inspected_commit"`. The helper discovers the authoritative default remote through its unique remote-HEAD symbolic ref, fetches that branch, and returns the unique merge-base shared by the fetched tip and inspected commit. Set `finalized-at:` to its `BASELINE`. A conservative baseline may include already verified branch work in later comparisons; that deliberate repetition avoids losing post-finalization changes when branch commits are squash-merged, rebased, or amended. If discovery, fetch, complete history, or a unique merge-base is unavailable, the helper returns the inspected commit with `DURABILITY=limited`: stamp it, state the reason and that every consumer must fully re-verify if it becomes unusable. Do not guess a default branch, trust a stale tracking ref, create refs/hooks, amend commits, or repair credentials. Report the inspected commit and recorded baseline separately; the stamp never certifies uncommitted scoped changes.

---

## Phase 7 — Write the recommended solution

If the Phase 3 verification plus the resolved questions determine a concrete approach, write (or update) a `## Recommended solution` section. Placement: immediately after `## Context`, before `## Scope` (problem → design → footprint); when `## Context` is absent, immediately after `## Goal`.

Rules for the section:

- **Advisory, not contract.** The acceptance criteria remain what the implementer is graded on. The implementer follows this design unless the code at HEAD contradicts it, and notes any deviation — the shared execution-discipline rules state this; don't restate it in every task.
- **Ground every design point in what you verified.** Name the functions and files (durable anchors, per Phase 3), state why each piece goes where it goes, and flag any wrinkle the implementer would otherwise trip on. The bar: a fresh session should be able to implement without re-deriving the analysis.
- **Skip it when it would be padding.** A task whose approach is obvious from Goal + acceptance criteria (mechanical rename, config flip, doc fix) doesn't need one — an empty design section is worse than none.

Drafting is where unmade decisions surface. If writing the section exposes a fork the interview never settled, don't choose silently: return to Phase 5 with that one question, then resume here with the answer recorded.

For a `medium`/`large` task, one more subagent runs after this phase — even when the section itself was skipped as padding, because its subject is the whole brief: a **cold read**. Hand an `Explore` subagent the task file path and *nothing else* — not the sketch, not this conversation — because this session can no longer judge whether the brief stands alone: having run the interview, it fills every gap in the text from conversation memory without noticing. The subagent reads the brief with the repo at hand — exactly the implementer's situation at pickup — and reports each place it would have to guess between materially different deliverables, under 4a's two clauses (file-and-line evidence; empty findings are success). Adjudicate by 4a's rules: a genuine fork returns to Phase 5 as one question; a gap the design can settle sharpens this section; the rest is discarded. Phase 9 reports the outcome either way.

---

## Phase 8 — Validate readiness

Run the same bundled checker from Phase 2 after the brief is complete, and read all of its output plus its exit code. Its eight numbered records are the readiness verdict; do not reproduce or re-judge them in this skill. Exit 0 means every blocking rule passed, exit 1 means the printed `FAIL` records name what remains, and exit 2 is a usage or repository-context error to fix before reporting readiness.

One check warrants an interaction of its own: a missing `**In brief**:` paragraph or one that still holds the template comment — warn, do not fail. In brief serves human triage, not implementation correctness, so a missing one never blocks readiness; tasks predating the field are expected to lack it. Offer to write one (a yes/no capture — use the popup). If accepted, write it and rerun the checker against the completed brief.

### Move the passing brief

Only when the checker exits 0, move the task into `<tasks>/finalized/`. A task
already there stays in place. If the directory does not exist in an older task
tree, create it with a short `README.md` saying that briefs there passed
`task-finalize`, are ready for supervised implementation, and are defined by
`.agents/skills/task-create/bucket-definitions.md`; this keeps the directory
tracked after it empties. Support both tracked and untracked source files without losing staged content:

```bash
mkdir -p <tasks>/finalized
git add <source-task-file>
git mv <source-task-file> <tasks>/finalized/<task-name>.md
```

Update `task_file` to the destination. Retain the source path when the move removed a file present in HEAD. If readiness fails, leave the brief in place and report the outstanding items without committing.

---

## Phase 9 — Commit and report

After readiness passes, stage the finalized brief and each file this run created, including follow-up tasks and any new bucket README. Build an explicit list of those paths, adding the old brief path only if the move removed it from HEAD. A new brief has only a destination in the commit.

Inspect `git diff --cached -- <paths>`. If the scoped diff is empty, report that the brief is already finalized with no changes to commit. Otherwise run `git commit --only -m "docs(tasks): finalize <task-name>" -- <paths>` immediately. This leaves unrelated staged files in the index. Read the exit status and obtain the commit hash after success. If the commit fails, report the failure and the staged state.

Report:

- The commit outcome, the brief’s current path and its source bucket if moved, and any files created. Summarize any pre-run brief edits included, or say the commit added the whole brief if it was new to HEAD.
- The Phase 3 verification result: what had drifted and was corrected (with the commits responsible), or "no drift found". Name both the inspected commit and recorded `finalized-at` baseline, disclose limited durability when selected, and carry any Phase 3 caveat (the tree held uncommitted scoped changes at verification time).
- Number of open questions resolved.
- Whether any were deferred (and which).
- Whether a `## Recommended solution` was written or updated.
- The solution review's outcome, per pass (4a's refutation and blast radius, Phase 7's cold read): skipped for `small` effort, or what each raised and where it landed — interview question, design wrinkle, brief fix, or discarded. A pass that raised nothing is reported as "ran clean": that is a result, not an omission.
- Readiness: the bundled checker's `PASS` / `FAIL` / `WARN` records and exit code, plus the In-brief outcome (Phase 8).
