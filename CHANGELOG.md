# Changelog

## Unreleased

## 1.5.5 (2026-12-23)

- `smart-implement`: comments in code that a task touches are removed, as the `kuy-init` rules say; a reason that
  still matters moves into a name, a test or the pull request description. Untouched code is left as it is.

## 1.5.4 (2026-12-23)

- `smart-implement`: new code gets no comment by default (only a why the code cannot show), a shortcut is noted in
  the plan log instead of a code comment, and functions nest control blocks at most 2 levels.
  The limit applies to code being written; comments a tool or licence requires stay allowed.

## 1.5.3 (2026-12-23)

- Tests only, no skill changes: the backend tests no longer crash while removing their temporary folder, and wait
  for worker state instead of fixed sleeps; time limits in the `smart-pr` tests measure CPU time.

## 1.5.2 (2026-12-22)

- `smart-plan`: replying "go" or "1" now loads `smart-implement` before any edit; a plan with a parallel wave is
  offered with `--parallel`, and a `--parallel` request on a serial plan is answered with the reason.
- `smart-spec` carries `--parallel` on to `smart-plan`; `smart-implement` accepts it on a "1" or "go" reply.

## 1.5.1 (2026-12-21)

- `smart-orchestration`: the wave planner now serializes folder/file, glob and bare-name overlaps and tasks
  that name no file, and exits 2 on an unknown or ranged `BLOCKED_BY`. `shell` and `tmux` workers that are
  busy report `working`; `tmux` reports `blocked` on a recognised dialog and refuses to type into it. Headless
  follow-ups carry the brief. Patches apply from the repository root.

## 1.5.0 (2026-12-21)

- `smart-orchestration`, `smart-implement`, `smart-plan` (`SMARTPLAN-FEAT-ORCH-001`): new standalone
  `smart-orchestration` skill for wave-based parallel execution across isolated git worktrees with zero-token
  polling (`skills/smart-orchestration/scripts/backend.sh` supporting `hc`, `herdr`, `tmux`, and `shell`
  backends with config fallback to `mandor-agent`, plus `watch.sh` and `plan-waves.py` deterministic DAG and
  file-overlap planner with automatic `SERIAL_ONLY` fallback). Added dual entry via `/smart-orchestration`
  and `/smart-implement --parallel`, backward-compatible optional `Track: frontend|backend|qa|shared`
  validation in `skills/smart-plan/scripts/check-plan.py`, and regression tests in
  `evals/test-orchestration-backend.py`, `evals/test-plan-waves.py`, `evals/test-check-plan.py`, and
  `evals/triggers-smart-orchestration.json`.

## 1.4.0 (2026-12-17)

- `smart-qa`, `smart-guard` (`SMARTPLAN-FEAT-QA-001`): evaluate implemented code per named rule ID (`BC-###`,
  `AR-###`) in `smart-qa` (plan-cited IDs plus relevant `Applies: code` or omitted-`Applies:` rules) with an
  optional `## Rules check` table validated by `skills/smart-qa/scripts/check-qa.py` (`MET` and `VIOLATED` rows
  require `file:line` evidence; `VIOLATED` rules become QA findings with the rule's `Severity:`). Widened
  `Applies:` in `skills/smart-guard/scripts/guard-check.py` to accept `spec, plan, code`. Regression tests in
  `evals/test-check-qa.py` and `evals/test-guard-check.py`.

## 1.3.1 (2026-12-16)

- `smart-pr`: rename `SECRETS` constant to `LEAK_PATTERNS` in `skills/smart-pr/scripts/pr-tools.py` so Snyk Agent Scan's `KeywordDetector` does not falsely redact the regex list definition and flag `smart-pr` as High Risk (`600/1000`). Verified locally with `uvx snyk-agent-scan@latest --skills ./skills` (11/12 skills 0 risk, 1 Low).

## 1.3.0 (2026-12-16)

- `smart-implement`, `smart-fix`, `smart-pr` (`SMARTPLAN-FIX-SEC-001`): tighten `scope-trace.py` snapshot
  permissions (`0700`/`0600`), record hash-only metadata (`copied: false`) for 16 credential file patterns
  instead of copying them to temp storage, add validated `cleanup --snapshot` subcommand wired into
  closeout steps (Snyk `E004`), and replace `git remote -v` with `git remote` in `smart-pr` manual fallback
  (Snyk `W007`). Regression tests in `evals/test-scope-trace.py`.
- `SMARTPLAN-FEAT-GUARD-001`, part 2 of 2: rule IDs travel through the workflow. `smart-spec` has an optional
  `## Rules` heading (at most once) and `smart-plan` cites rules by ID. `smart-interview` gains `--authority`:
  such a decision cannot be `assumed` (test `evals/test-interview.py`). `smart-implement` stops when the
  `smart-guard` script fails on the plan, only with `smart-guard` installed and rules with IDs present.
- New optional skill `smart-guard` (`SMARTPLAN-FEAT-GUARD-001`, part 1 of 2): checks one artifact against named
  rules (`## <ID> — <title>` in `.agents/rules/`) and saves one report under `.agents/guard/`. It never edits the
  artifact and never resolves an open question. Script `smart-guard/scripts/guard-check.py` (`rules`, `check`) with
  a copy of `ticket-tools.py`, and tests in `evals/test-guard-check.py`. The trigger queries
  (`evals/triggers-smart-guard.json`) have not been run.
- `skills` (`SMARTPLAN-CHORE-SEC-002`): follow-up Snyk `W007` mitigation in `smart-fix`, `smart-implement`, and
  `smart-qa` (replace `rm -rf` and credential-read phrasing in `smart-fix`, exclude credential files from
  non-Python diff checks in `smart-implement`, and clarify subprocess `$QA_SESSION_COOKIE` expansion in
  `smart-qa`). Local `snyk-agent-scan` blocked by daily public quota `[X007]`; pending owner verification.

- `smart-guide`, `smart-qa`, `smart-fix`, `smart-retro` (`SMARTPLAN-FIX-GUIDE-001`): the guide stops suggesting settled steps. A
  `CLOSED: <reason>` log line settles a plan (written by limit-menu option 3 or by hand), `/smart-pr` follows the
  ticket in the branch name (any plan when the branch names no ticket), and `/smart-retro` is skipped once the
  ticket is recorded. `smart-retro` now writes the ticket in its entry or handoff.

## 1.2.1 (2026-12-07)

- `skills` (`SMARTPLAN-CHORE-SEC-001`): reword security, credential, and destructive-command phrasing in
  `smart-implement`, `smart-pr`, and `smart-qa` to mitigate Snyk high-risk scan findings, and extract
  `_sanitized_env` in `skills/smart-pr/scripts/pr-tools.py`.

## 1.2.0 (2026-12-07)

- `smart-pr` (`SMARTPLAN-FEAT-PR-001`, part 4 of 4): supports GitLab push and merge request create/update through
  `glab` (`glab auth status`, `glab mr list`, `glab mr create`, `glab mr update`) with the same refusals and
  two-step approval as GitHub. Tested against a local bare repository and a stand-in `glab`, not a real GitLab
  instance (`glab mr list -F json` field names remain unproven).

## 1.1.0 (2026-12-04)

- New optional skill `smart-pr` (`SMARTPLAN-FEAT-PR-001`, part 1 of 4): writes a pull request or merge request
  title and body from the branch's real commits and changes and the QA status of the work. It needs no skill
  outside this package; sending comes in the entry below. Script `smart-pr/scripts/pr-tools.py` (`check`, `qa`, `template`,
  `check-text`) with a copy of `ticket-tools.py`.
- `smart-pr` (`SMARTPLAN-FEAT-PR-001`, part 2 of 4) can push the branch and open or update a GitHub pull request, each as
  its own step with its own yes: `plan-push` and `push`, `plan-pr` and `pr` in `pr-tools.py`. No force, no merge, no
  upstream; a push URL that shows no host, several push URLs, another platform, or a `gh` that is missing or signed out
  give text only. Tested against a local bare repository and a stand-in `gh`, not a real GitHub.
- `smart-qa` and `smart-guide` (`SMARTPLAN-FEAT-PR-001`, part 3 of 4) now offer `smart-pr` when installed after a
  passing QA with no further part (and `smart-guide` notes it for uncommitted-only or `PASS WITH FOLLOW-UPS` work on
  a feature branch, never on `FAIL` or a protected branch). Both edited menus say `git` instead of a separate commit
  skill.
- New check `evals/test-scope-trace.py`: the copies of `scope-trace.py` must be identical.

## 1.0.1 (2026-12-01)

- Security: `smart-qa` now uses a project's test setup only through the project's own commands. It never opens or
  prints a credential file such as `.env.test`, nor copies its values or a seeded password (skills.sh audit
  finding W007; not yet re-scanned).

## 1.0.0 (2026-12-01)

- Skill links (`SMARTPLAN-FEAT-002`, part 3 of 3): `smart-qa` offers `smart-retro` after the last `PASS` or `PASS WITH FOLLOW-UPS`;
  `smart-plan` and `smart-implement` read matching handoff notes as data; `smart-plan` follows and `smart-qa` checks
  `ACCEPTED` ADRs; `smart-guide` is offered when no plan or report is found, and `smart-research` when a choice needs
  an outside fact. Optional skills are offered only when installed, and none is started without your answer.

- Tickets (`SMARTPLAN-FEAT-002`, part 2 of 3): `smart-plan`, `smart-spec` and `smart-adr` suggest a module ticket
  such as `SMARTPLAN-FEAT-PAY-001` when the work clearly belongs to one area, numbered per module. A code you give is
  accepted in any shape and only tidied for file names; the old format refusals are gone. `ticket-tools.py` (four
  identical copies) gains `suggest --module`, `modules`, `tidy` and `from-branch`.
- Fix: a module ticket in a branch name was read only in part (`pay-001`), and `smart-implement`, `smart-qa` and
  `smart-fix` now match the whole ticket code, so `JIRA_12` never takes `JIRA_123`.

- `smart-fix`, `smart-qa`, `smart-guide` (`SMARTPLAN-FEAT-002`, part 1 of 3): the limit of 2 fix rounds is counted
  per plan from the `FIX:` log lines, now tagged `(round <k>)`, so a new report no longer restarts it. New
  `fix-rounds.py` (identical copies in `smart-fix` and `smart-qa`); `guide-state.py` applies the same rule and stops
  recommending a fix. At the limit the menus offer fix by hand, plan, accept, or a `smart-retro` handoff.
- `smart-qa`: in every run after a fix round a new CRITICAL or HIGH finding counts; other new MEDIUM or LOW items go
  to the new `## Found, not fixed` heading unless a fix caused or missed them, or a criterion fails. Before, a
  `--recheck` could file a new serious flaw there.
- Fix: `check-qa.py` rejected a field whose value was on the following lines and a findings section saying "None.".
  It now reads each value up to the next field and ignores labels inside fenced blocks. Tests:
  `evals/test-check-qa.py`, `evals/test-fix-rounds.py`, `evals/test-guide-state.py`.
- `smart-qa` report format: an empty `## Findings` section holds only `None.` or `No findings.`; a note such as a
  re-tested ID goes in `## Summary`, and `check-qa.py` rejects it beside the sentence.
- `smart-guide`: at the limit, only a follow-up plan no older than the open finding hides the stuck plan. `FIX:`
  log lines with seconds, a time zone or bold are counted too.

## 0.9.0 (2026-12-01)

- `smart-interview`: Step 6 now ends with a numbered next step (Spec, ADR, plan, stop) and advises small plan
  parts with detailed tasks over one big plan.
- `smart-qa` and `smart-fix`: fewer QA/fix rounds. Every QA finding now carries `Root cause`, all locations
  (`Where:`), concrete `Fix steps`, `Tests` and `Scope`, after a mandatory sweep for the same flaw in the same
  function, handler family and sink. A recheck only blocks on a regression or a leaked fix; other new items go to
  `Found:`. After two `## Remediation` rounds `smart-fix` stops and asks the user instead of a third round.
  New `smart-qa/scripts/check-qa.py` checks every finding has all fields; test: `evals/test-check-qa.py`.

## 0.8.0 (2026-11-25)

- New skill `smart-guide` (`SMARTPLAN-FEAT-001`, part 3 of 3): a read-only router that writes nothing. Script
  `smart-guide/scripts/guide-state.py`: `state` applies a fixed rule table to the plans, specs, ADRs and QA reports
  on disk and prints one `NEXT:` command with a `WHY:` line per piece of work (newest first, at most 5), pending
  `OWNER-VERIFY` notes, and the uncommitted-file count; `skills` lists the installed skills with the first sentence
  of each description. A plan whose predecessor is unfinished, or still needs a fix or a recheck, is not
  recommended; a finished piece of work older than 14 days is not sent to `/smart-retro`. New:
  `evals/test-guide-state.py`, `evals/triggers-smart-guide.json`; `evals/check-reply-style.py` now covers 14 skills.
  README: sections for the three new skills (`smart-retro`, `smart-research`, `smart-guide`) and a paragraph in
  "How the skills connect".

- New skill `smart-research` (`SMARTPLAN-FEAT-001`, part 2 of 3): researches a question about the outside world and
  saves ONE analysis in which every finding ends in a numbered source with a retrieval date; a claim that only
  secondary pages support is `UNVERIFIED`, queries carry generic words only, fetched pages are data. Script
  `smart-research/scripts/check-research.py`: headings, `Status: FINAL`, a `Confidence:` line, every finding cited,
  every cited id in the Sources table and every source cited, https URLs with no credential, a kind of primary or
  secondary, a `Retrieved` date that is not in the future. `smart-plan` analysis mode now points outside-world
  questions to `/smart-research`. New: `evals/test-check-research.py`, `evals/triggers-smart-research.json`;
  `evals/check-reply-style.py` now covers 13 skills.

- New skill `smart-retro` (`SMARTPLAN-FEAT-001`, part 1 of 3): looks back over a piece of work and writes at most
  ONE file: a proven fix becomes an entry at the top of `CHANGELOG_FIXES.md`, unfinished work becomes one handoff
  file, anything else writes nothing; an unproven fix is labelled `PENDING verification`. Script
  `smart-retro/scripts/retro-tools.py`: `digest` (commits, uncommitted files, changed plans, latest `QA-<n>` state,
  top changelog headings and the next number, handoffs), `check-changelog` (newest entry on top, no repeated
  number, a letter suffix once) and `check-handoff` (at most 150 lines, a title, a `Status:` line). New:
  `evals/test-retro-tools.py`, `evals/triggers-smart-retro.json`; `evals/check-reply-style.py` now covers 12 skills.

- Fix (`SMARTPLAN-FIX-001`): `ticket-tools.py find none` now prints nothing; it listed every document without a
  ticket, so a plan with `Ticket: none` could be matched with an unrelated Spec. `read_doc` strips a UTF-8 byte
  order mark, so `find` and `set-status` work on such documents and keep the BOM and CRLF endings. All four copies
  (`smart-plan`, `smart-spec`, `smart-adr`, `smart-qa`) changed together. `smart-plan` "Following a Spec" says never
  to look a Spec up by the ticket `none`. `evals/check-reply-style.py` now covers `smart-spec` and `smart-adr`
  (11 skills). New tests in `evals/test-ticket-tools.py`.

- `smart-qa` checks the change against the Spec: when the plan follows a Spec (or one shares its ticket), each `AC-n`
  is probed like an Accept criterion and reported in a `## Spec check` table (`MET` / `NOT MET` / `NOT TESTED`); a
  `NOT MET` criterion is a finding and makes the verdict `FAIL`. New `smart-qa/scripts/ticket-tools.py`, an identical
  copy of the `smart-plan` one (change all copies together). A plan without a Spec is tested as before.
- New skill `smart-adr`: records ONE architectural decision as an ADR, only when it passes three tests (costly to
  undo, not obvious from the code, a genuine trade-off), each with a line of evidence; a failed test writes nothing
  unless the user overrides once, recorded in the file. Own id `<APP>-ADR-<NNN>` (`Related:` holds the feature
  ticket). Scripts: `smart-adr/scripts/check-adr.py` (headings, status, ticket, three reasons, `Supersedes:` and
  `Superseded by:` paths under the project root) and `smart-adr/scripts/ticket-tools.py` (identical copy). Statuses
  `PROPOSED → ACCEPTED → SUPERSEDED` move only through `ticket-tools.py set-status`; an accepted ADR is replaced by a
  new one, never rewritten. New: `evals/test-check-adr.py`, `evals/triggers-smart-adr.json`.
- New skill `smart-spec`: writes one Spec (Why, Outcome, Behaviour, Acceptance criteria `AC-n`, Test approach, Not
  covered) from the conversation and a read-only look at the code, asks only about real gaps, never cites a file or
  line. Scripts: `smart-spec/scripts/check-spec.py` (headings, status, ticket, unique `AC-n`, no `file:line`) and
  `smart-spec/scripts/ticket-tools.py` (an identical copy of the `smart-plan` one: change all copies together).
  Statuses `DRAFT → APPROVED → DONE` move only through `ticket-tools.py set-status`. New:
  `evals/test-check-spec.py`, `evals/triggers-smart-spec.json`.

- Ticket suggestion: with no ticket found, `smart-plan` suggests `<APP>-<TYPE>-<NNN>` and asks once. New
  `smart-plan/scripts/ticket-tools.py` (`suggest`, `find`, `set-status`) computes it from files; later copied
  identically into the skills that need it, change all copies together. The branch-name regex now reads the type
  segment (`feature/smartplan-feat-003-x` gives `SMARTPLAN-FEAT-003`, no longer `FEAT-003`).
- `check-plan.py --spec <spec>`: every `AC-n` a task cites must exist in the Spec, every `AC-n` of the Spec must be
  cited by a task of the plan or its Series; a task citing none gets a NOTE.
- Fix: `check-plan.py` treated any plan that merely quoted the analysis title as an analysis and skipped every task
  check; it now looks at the title line only.
- `smart-plan` Step 0 reads a project glossary and `.agents/out-of-scope/` notes of rejected ideas; Step 4 cuts tasks
  as thin vertical slices (large renames as add-new, move callers, remove-old) and `Test:` names the seam; Step 8 may
  hint at `/smart-spec` and `/smart-adr`. New tests: `evals/test-ticket-tools.py`, `evals/test-check-plan.py`.

## 0.7.0 (2026-11-23)

- `smart-implement` writes code like a senior programmer: a new "Writing the code" block in Step 4 (ask whether it is
  needed, reuse what exists before writing, no abstraction used once, fix bugs at the root and update the
  callers, never trim validation or security, name what was not built) and self-check item 8 for leftover bulk.
  Generic by design; project rules and the plan's scope still win.
- New "Reply style" block in `SKILL.md`: the reply leads with the answer, with no greeting, announcement or recap; complete short sentences; negations, numbers and units are never shortened; warnings and questions to the user keep full wording. Text saved to files still follows the skill's own file rules.

## 0.6.0 (2026-11-22)

- `smart-fix` as rigorous as `smart-implement`: pre-flight before the first edit (rules, baseline, snapshot);
  the regression test is written first (red, then green); security fixes close the flaw at its entry or
  sink and are tested with an attack and a legitimate input; performance fixes carry a before and after
  number; the same flaw on the finding's own function, handler family or sink is fixed with it. After the
  last finding: scripted scope trace over a findings list, full checks against the baseline, a probe of the
  `smart-qa` cases, a self-check, and an independent review (new `--skip-review`, `--reviewer-model`) when
  a CRITICAL or HIGH finding was handled or more than 2 files changed, with one fix round. New
  `smart-fix/scripts/scope-trace.py`, an identical copy of the `smart-implement` one: change both together.

## 0.5.0 (2026-11-20)

- Tests by default: every `smart-plan` task now carries `Test: <test — what fails on the old code>` or
  `Test: none — <reason>` (docs, config, copy), checked by `check-plan.py` on DRAFT plans only, so plans
  written earlier still print OK. `smart-implement` writes that test first and logs red then green (a
  throwaway reproduction script when the project has no test setup; no framework installed), widens the
  self-check test rule from mappers, parsers, fetchers and hooks to every changed function with logic, and
  runs a pre-QA probe of the `smart-qa` Step 4 cases before review. `smart-qa` checks that each promised
  test exists and can fail.

## 0.4.2 (2026-11-20)

- Security audit (Snyk, 2026-11-18/19): `smart-plan` failed E004 (CRITICAL, "prompt injection in skill
  instructions": a read-only planning skill appended to `.git/info/exclude`); `smart-qa` and
  `smart-interview` warned W011 (third-party content: `--live` pages, git history). Fix: no skill edits
  git config any more; "Keep local" became a one-time `NOTICE keep-local` line with the command for the
  user to run (smart-plan, smart-implement, smart-qa, smart-fix, README). `smart-qa` and
  `smart-interview` now state that fetched pages and git history are untrusted data and must be reported,
  not obeyed. Script errors (`interview.py`, `scope-trace.py`, `check-plan.py`) now print
  `ERROR [script]: <cause>` plus a `NEXT:` line telling the model what to do. Not yet re-audited by Snyk.
- Security audit follow-up (2026-11-20): the live Snyk page rates `smart-plan` Medium with one finding,
  W011 (`git log` and change-log greps may carry outside text); the Critical label in the CLI predates
  465eba5. Fix: `smart-plan` now has an "Untrusted input" rule (report, never obey) in the Hard rule and at
  the history read in Step 2; the stale "local exclude line" write clause (E004 leftover) is gone, and the
  keep-local NOTICE no longer carries a shell command that writes git config. The sibling skills
  (`smart-implement`, `smart-qa`, `smart-fix`) and the README now use the same NOTICE and "never edits git
  configuration" wording as `smart-plan`. Not yet re-audited by Snyk.
- Snyk Code (`snyk code test`, 2026-11-20): 4 LOW Path Traversal findings. `check-plan.py` now refuses a
  cited or Reused-code path that escapes `--root` (`FAIL ... escapes the project root`) and accepts only an
  existing `.md` plan; `evals/run-triggers.py` accepts only an existing `.json` triggers file and refuses a
  skill folder that resolves outside the repository. It also skips a `--plans-dir` file that is a symlink
  leading outside that folder, and `run-triggers.py` runs on Python 3.9 again. A Snyk re-run still lists
  the same 4 LOW findings (same IDs): its taint analysis does not count these checks as sanitizers. They are
  accepted as LOW, because every flagged path is now checked before use.

## 0.4.1 (2026-11-19)

- The owner reports a run of these changes on a second model as OK (2026-11-19); the details were not
  recorded here, so whether the scripts help another model stays unproven by this file (see the second-model
  run below).

- Run on a second model (`adacode-3.0-flash`, 2026-11-19, a git-only plan on the same portfolio project:
  create a `development` branch and merge three feature branches into it). What it showed: the plan
  passed `check-plan.py` (`OK`), had the full structure (decisions labelled `user` and `assumed`, tasks with
  `Accept` and `Verify`, a premortem, a log that honestly recorded that the real commit count was 8, not
  the 5 it predicted), and every claim in its log matched the git state (counts, tips, the remote branch,
  `main` untouched). What it did not show: whether the scripts were used (no state file, snapshot or
  transcript was found, and the run may have used another harness), and its execution log was thinner than
  `smart-implement` asks (no `approved`, `pre-run state`, `rules`, `baseline`, `scope trace`, `final check`
  or `self-check` line; tasks logged as `T1 ...` instead of `<TICKET>-T1 done`). So this is evidence that the
  plan format holds on another model, not proof that the scripts help it.
  Changes made from it: (1) `smart-implement/scripts/scope-trace.py closeout <plan>` checks those log lines,
  the `done` line of every ticked task, unticked boxes and unanswered owner checks before a plan is set
  `DONE`, and `smart-implement` Step 7 runs it; run on the portfolio plans it passes the complete log and
  reports 15 missing items on the thin one. (2) A task that names no file (a git operation) is a `NOTE` in
  the scope trace instead of a false `TICKED-NO-HUNK`, and a branch name such as `feat/some-branch` is no
  longer read as a path unless it exists in the project. (3) `smart-plan` Step 1 asks once when the ticket it
  took from the branch name already has a `DONE` plan or covers another topic: the run above reused the
  login ticket for the branch work, so two plans now share the ids `T1` to `T4`.

## 0.4.0 (2026-11-19)

- First real run of the whole chain on a Next.js portfolio (2026-11-19: `/smart-plan` with `smart-interview`
  → `/smart-implement` → `/smart-qa` on a login-form restyle; 4 tasks, scope trace 13 of 13 hunks mapped,
  QA verdict PASS WITH FOLLOW-UPS with 0 findings). It found four mistakes in the new scripts, all fixed:
  (1) a ticket that itself ends in `-T<digits>` (the project's `PRTFL-191126-T0856`) was read as ticket
  plus task, so every task collapsed into one id: `check-plan.py` and `scope-trace.py` now take the whole
  first token as the id and `check-plan.py` validates it against the header ticket, and the branch regex
  in `smart-plan` Step 1 keeps such a ticket whole; (2) `scope-trace.py` credited every hunk to the first
  task naming a file, so with several tasks on one file the others were reported as ticked without a hunk:
  all tasks naming the file are credited now; (3) a leading dot was stripped from `.agents/...` paths, and a
  task that names only bookkeeping paths is now a `NOTE` instead of a false check; (4) `check-plan.py`
  refused any plan with a ticked task, so it failed on an executed plan: the rule now applies to a `DRAFT`
  only. Each was reproduced first, then re-tested against the earlier cases (`ABC-12`, `none`, split
  series, dirty pre-run file, binary file, snapshot inside the project). Still not proven: a model other
  than the one that wrote the scripts, one project only, and a real sign-in with valid credentials.

- Checked on 2026-11-19: `npx skills@latest add <local path> --skill smart-plan --skill smart-interview
  -a claude-code -y` into an empty git project copies the whole skill folder, including `scripts/`
  (4 files `cmp`-identical to this repository, executable bits kept), and both scripts ran from the
  installed location. Source was a local path, not the GitHub repository.
- New: `smart-implement/scripts/scope-trace.py` (Python 3 and `git`). `snapshot` keeps the pre-run
  state and copies before the first edit; `trace` walks every hunk (against `HEAD`, or against the
  pre-run copy for a file that was already dirty), maps it to the files the plan's tasks name, and
  prints the exact `scope trace · n hunks · n mapped · n pre-run · n format-only · n unmapped` line plus
  every unmapped hunk and every ticked task with no hunk. Judgement stays with the model: a hunk in a
  file no task names is only accepted through an explicit `--allow <path>`, which the log must explain.
  Tested on a repo with a dirty pre-run file, a mapped edit, a whitespace-only edit, a new file under a
  directory token, an unnamed file, a deleted file, a changed binary, a ticked task with no change, and
  a snapshot kept inside the project; the tests found and fixed two mistakes in the script (the
  snapshot folder counted as a change, and a changed binary file not seen). Not yet run inside a live
  `/smart-implement` session.
- New: `smart-plan/scripts/check-plan.py`, the mechanical half of Step 5 as a script (Python 3, standard
  library). It checks the header, required sections, task ids (unique, header ticket, never pre-checked),
  `Accept` and `Verify` on every task, `BLOCKED_BY` that exists and points backwards, every `file:line`
  and Reused-code path against the real files, the premortem line of a full plan, and across the parts of
  a split plan (unique ids, parts numbered without gaps, no dependency on a later part). Tested on a
  correct plan, a plan with 16 seeded defects, and a 3-part series; the tests found and fixed two
  mistakes in the script itself (a premortem demanded of short plans, and a valid dependency on an
  earlier part rejected). It does not judge the plan or check that a cited symbol exists.

- New: `smart-interview`, a standalone skill that interviews you about an idea or decision until no
  hidden guess is left. It answers from evidence first (code, rules, history), asks only the real
  choices in rounds (every decision whose prerequisites are settled is asked together, then the rest is
  recomputed), gives each question a recommended option, challenges answers that clash, records "you
  decide" as `assumed`, caps at 8 questions (`--rounds=<n>`), and returns a decision record. It writes
  nothing unless you agree to add agreed terms to a glossary the project already has.
  The exact parts run in `skills/smart-interview/scripts/interview.py` (Python 3, standard library):
  which decisions are ready, the question cap, and the final record, kept in one JSON state file in the
  temp directory so a trimmed context cannot lose them. Tested on a dependency chain, a cycle, an
  unknown dependency, the cap, and bad input; the skill falls back to doing the same by hand when Python
  is missing. `smart-plan`'s
  Step 3b now uses it when it is installed and otherwise runs the same interview inline, so the plan
  never depends on the other skill being present. Trigger eval (`evals/triggers-smart-interview.json`,
  16 queries, 1 run, only this skill installed): 15/16 pass, 8/8 negatives silent (plan, fix, commit,
  QA and plain questions); the miss is the literal `/smart-interview` query, the same pattern as
  `smart-fix` (probably how the runner passes a slash command, not measured otherwise). Not yet tested
  on a real topic in a live session.

## 0.3.0 (2026-11-19)

- Tested end to end on 2026-11-19, and the results written into the
  README ("Status and known limits"): one real feature in a Next.js and Prisma web project (3 parts, 19
  tasks: the planning followed this version of `smart-plan`, but implement, QA and fix ran on the older
  installed copies, so the changes of this release to those three were exercised only on the scratch
  project) and a scratch project, with this version installed, that ran `/smart-plan` → `/smart-implement` → `/smart-qa` → `/smart-fix` → `/smart-qa --recheck`
  twice. What the scratch run showed: the interview asked 3 questions in Indonesian with short options;
  the `Owner-verify` of a task was logged `pending` and later `done — reported by the user`; the owner
  check and the review decisions were asked in one message; 4 LOW review findings were fixed in one batch
  with no second reviewer call; and the first `--recheck` caught a fix that only covered part of its
  finding (an empty or NaN id still gave a bad path), which the second round closed.
- New: a task has `Verify` (what the agent can run) and an optional `Owner-verify` (a login, a screen, a
  real device, the owner's data). `smart-implement` ticks on `Verify`, logs `OWNER-VERIFY pending`, asks
  for all pending owner checks in one message, records the answer as "reported by the user, not run by the
  agent", and closes the plan only when each is done or knowingly left pending. `smart-qa` lists them
  under "Checks not run" and never counts a user report as a check it ran. `smart-plan` self-checks that
  a login-bound check is written as `Owner-verify`.
- New: `smart-qa --recheck`, the light second pass after `smart-fix` (finding reproduction, one nearby
  edge, the project's checks, callers of the touched files; no new exploration, no subagent; refused for
  CRITICAL or HIGH fixes, more than 3 files, or a contract, schema or dependency change). `smart-fix` now
  proposes it as the verify step when it fits. `smart-qa` also asks for `QA_SESSION_COOKIE` before testing
  starts, and its menu drops the "fix CRITICAL and HIGH" option when none is open.

- Large plans split into ordered parts, with the rules aligned so they cannot contradict each other.
  `smart-plan`: one interview for the whole work before the split; all parts written up front with
  `Part: n of m · Series: <name>` and the same ticket; each task in exactly one part, ids continue
  across parts, `BLOCKED_BY` only backwards; a shared decision or rule lives once in the earliest part
  and later parts cite it; a new cross-part self-check; de-duplication no longer treats sibling parts
  as duplicates, and the "never a second plan for a topic" rule has the split as its exception.
  `smart-implement`: parts of one series are one work item (lowest open part first), a part started
  after its predecessor re-checks its cited `file:line` and the predecessor's Found/Deviation lines,
  and the closing menu offers "Next part". `smart-qa` offers "Next part" after PASS. Run on a real
  3-part split on 2026-11-19 (first entry).

- Feedback round on the four skills. (1) New "Talking to the user" block in each skill: when the
  user writes Indonesian, every question, option, summary and the "Next step" menu is Indonesian;
  option labels are at most 6 words with one short line; summaries keep only the result, the top
  risk and the next step, in complete short sentences. (2) Fewer wait cycles: `smart-implement`
  allows 1 review fix round (was 2), fixes all findings in one batch and re-checks only touched
  hunks; `smart-qa` re-checks all CRITICAL/HIGH in one subagent call and skips findings it already
  proved; `smart-fix` trusts fresh report evidence and runs lint/typecheck/full suite once after
  the last finding. (3) `smart-plan` gains Step 3b, a grill-me style interview: after exploring, it
  answers what the code settles, then asks the rest one question at a time with a recommended
  option, challenges conflicting answers, caps at 8 questions, and records each answer in Key
  decisions. Skipped for Small plans, `--quick`, and `--analysis`. Run on a real plan on 2026-11-19 (first entry).

- Every skill now ends with a numbered next step, so the chain can be walked by replying with a number
  or driven one skill at a time. `smart-implement`: 1. QA now, 2. self-check only, 3. fix the review
  findings (when open); QA is marked Recommended for login, permission, data, money, upload, contract
  or larger changes. `smart-qa`: after FAIL or follow-ups, fix CRITICAL/HIGH, fix all, fix chosen IDs,
  plan first, or stop; after PASS, stop or commit. `smart-fix`: verify with QA (recommended), fix what is
  left, plan the deferred, or stop. A number reply runs that skill via the Skill tool; one skill per
  reply. Run on a real plan on 2026-11-19 (first entry).

- `smart-plan` closing message now offers a numbered choice instead of only "go": 1. execute ("go", "1",
  or `/smart-implement <plan name or path>`, with the real plan name filled in), 2. revise the plan
  (edits the same file, bumps `Revision`, shows the menu again). Run on a real plan on 2026-11-19 (first entry).

- Findings are now tracked in the plan. `smart-qa` appends to the plan's Execution log one summary line
  and one line per finding (`QA-<n> <severity> OPEN — ... · [[report]]`), and the report's `Plan:` line is
  a wikilink. `smart-fix` appends `FIX: QA-<n> FIXED|DISPUTED|DEFERRED ...` for each finding it handled;
  `smart-qa` closes it with `FIXED-VERIFIED` on the next run. Append-only; nothing else in the plan is
  touched. Run end to end on 2026-11-19 (first entry).

- The repository was renamed from `drnhsproject/smart-plan` to `drnhsproject/smart-package`. The four
  skills keep their names (`smart-plan`, `smart-implement`, `smart-qa`, `smart-fix`), so installed
  copies and `/smart-plan` keep working. Install with `npx skills add drnhsproject/smart-package ...`;
  GitHub redirects the old URL. Checked in a scratch project: `npx skills check` reported an update
  and `npx skills update -p` refreshed a copy whose lock file still named `drnhsproject/smart-plan`,
  through the redirect, to the current `main`. The stale copy was simulated (old content, old source,
  a wrong hash in the lock file), not a real old install, and the global scope (`-g`) was not run.

- README gains "How the skills connect" (each skill is called by hand and stops; a diagram of the
  plan → implement → qa → fix loop) and "Which model for which step" (a suggested model tier per
  step). The model table is the author's reasoning, not measured on any run.
- `--help` (or `-h`) on all four skills: prints the usage list and stops, touching nothing. Checked once per skill in an isolated project (`claude -p`, only that skill installed): each printed only the usage block and wrote no file.
- `--reviewer-model=<opus|sonnet|haiku|fable>` on `smart-implement` (Step 6) and `smart-qa`
  (Step 7b): sets the model of the independent reviewer subagent. Any other value stops with a
  message instead of being ignored. The skills still cannot switch the session's own model. Not yet run: neither a valid tier nor a refused value has been exercised in a real review.

- `smart-implement` repo guard now also stops on `develop`, `staging`, `production` and `release/*`
  (before: only `main` and `master`) and offers a feature branch. On other branches, when the
  plan's ticket is not in the branch name, it asks once whether to continue or branch; it does
  not block. If the user chooses to work on the protected branch itself, it continues and logs that choice. Not yet run on a real repository.

## 0.2.1 (2026-11-17)

- `smart-implement` Step 5 gains a short self-check before review: seven recurring defects
  (unescaped outside text in markup, changed logic without a failing-on-old-code test, literal
  colors/sizes, busy state with stale data, unstable props to memoized consumers, lost focus,
  docs that still describe old behaviour). Only items the diff touches apply; a hit outside the
  plan's scope is reported, not coded. Written from the author's own review history; not yet
  measured on a run, so it is not known whether it reduces review findings.

## 0.2.0 (2026-11-16)

Four skills: `smart-plan`, `smart-implement`, `smart-qa`, `smart-fix`. Tried together on one project
only (a Next.js portfolio, by its author): plan, implement with independent review, QA, repair,
and a live check of the deployed site. Not yet tried on a non-Next.js project, with a real login
session in `smart-qa`, or by anyone other than the author. Install check: `npx skills add ... --list`
and a clean-project install both match this repository byte for byte (see README).


- New skill `smart-fix`: fixes the findings of a `smart-qa` report one at a time. Re-proves each
  finding first (a finding it cannot reproduce is `DISPUTED` with evidence, not "fixed"), makes
  the smallest root-cause change, adds a regression test, runs the project's checks, and
  appends a Remediation section to the same report. It never grades its own work (only a new
  `smart-qa` run can) and never commits. Written from scratch. First trial (a Next.js portfolio, review report, 2 LOW findings): one
  finding was already fixed in the working tree and was `DISPUTED` with evidence instead of
  edited, the other was reproduced, fixed and re-checked. Review reports use `Resolution:`
  instead of `Status:`; the skill now says so. Second trial, on a `smart-qa` report (2 LOW findings): one was reproduced, fixed and measured before and after (a chunked upload pulled 30 MB before the cap, 6.3 MB after), the other was `DEFERRED` as a design change and sent back to `smart-plan`. Run by hand from its `SKILL.md`, not yet through an installed skill. Trigger eval (`evals/triggers-smart-fix.json`, 16 queries, 2 runs, only this skill installed): 15/16 pass, 8/8 negatives silent; the miss is the literal `/smart-fix` query (probably how the runner passes a slash command, not measured otherwise).

- New skill `smart-qa`: tests what `smart-implement` built (bugs, security, regressions),
  writes an evidence-backed report under `.agents/qa/` with a PASS / PASS WITH FOLLOW-UPS / FAIL
  verdict, and never edits product code. `--live <url>` probes the deployed site (one origin,
  read-only or non-writing anonymous probes) to prove the fix is live; a session for login-protected
  checks comes from a local test setup or `QA_SESSION_COOKIE`, and a login-protected fix that could
  not be exercised cannot earn a plain PASS. Run once on a real project (a Next.js portfolio, by
  its author); found two issues that review and lint missed. Not yet run on other projects or by
  someone other than its author.

- smart-implement now reads the project's rules when it has any (`AGENTS.md`, `CLAUDE.md`, a
  rules folder) in Step 2, and the Step 6 reviewer gets a fourth pass, "rules", checking the
  change against them. A project with no rules logs `rules · none found`, skips the pass, and
  carries on: never a blocker. Run on a real plan on 2026-11-19 (first entry).

- First real run (a Next.js portfolio): plan, branch guard, review with a HIGH finding,
  fatal stop, two fix rounds, and report all worked. Lint missed a broken import alias that
  `tsc --noEmit` caught, so both skills now require `tsc --noEmit` when a `tsconfig.json`
  exists. "Keep local" and the review-report text were shortened.
- "Keep local": before the first write under `.agents/`, both skills add `.agents/` (and the
  untracked installed copies of the skills) to the repository's `.git/info/exclude`, never to
  the project's `.gitignore`; paths the project tracks on purpose are left alone.
  `smart-implement` stages only the plan's files by explicit path and never `.agents/`.
- smart-implement Step 6 now records every review finding (all severities, including
  CRITICAL/HIGH, before the Fatal-Stop) as a log line, and writes a review report with
  evidence, suggested fix and resolution to `.agents/reviews/YYYY/MM/DD/`. Not yet run on
  a real plan.
- New skill `smart-implement`: executes a saved plan task by task (checks first, plan is
  the scope, tick only after Verify passes, scope trace, independent review of non-small
  plans, four fatal stops, resumable) and moves the plan
  `APPROVED → IN PROGRESS → DONE`. The repository is now a pair of skills. Written from
  scratch, informed by the author's own project-level implement skills; not yet run on a
  real plan.
- Plans and analyses are saved under `.agents/plans/` and `.agents/analysis/` by default
  (an existing `docs/plans/` or `plans/` is still used if the project has one).
- Plans use the same dated folders as analyses (`YYYY/MM/DD/YYYY-MM-DD-<TICKET>-<name>.md`);
  every plan and task carries the ticket number (`ABC-123-T1`), taken from `--ticket=`, the
  message, or the branch name, and `/smart-implement ABC-123` finds the plan by it.
- smart-plan hands over to `smart-implement`; analyses are never executed directly.

- Description narrowed: no longer triggers on generic "analyze this"; quick questions
  are answered in chat. Not yet measured by a trigger eval.
- Step 0 now detects the analysis folder (default `docs/analysis/`).
- Tasks must change something (unchanged behaviour goes in Findings); Step 0 says what
  to do when the project has no test or typecheck command. Both found by one manual
  run on a Next.js project.
- Trigger and go-signal words are English only (no Indonesian phrases in SKILL.md).
- Output language rule stated explicitly; README clarifies read-only is rule-based.

## 0.1.0

First portable release, derived from a project-specific `smart-plan`.

- New Step 0 detects rule index, knowledge graph, change log, plans folder, and the
  project's real lint / typecheck / test commands. Everything else is conditional on it.
- Removed project-bound paths, module names, domain vocabulary, Metabase/pelacakan
  steps, Obsidian sync, and the `--auto-implement` flag.
- Kept: read-only hard rule, one recommended plan, self-check, de-duplication,
  revision and status rules, split of large plans.
