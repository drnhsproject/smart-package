# smart-plan

A set of Agent Skills for one loop: plan, build, test, repair.

- **`smart-plan`** plans before anything is coded. It explores the real codebase with
  the smallest token spend, then delivers **one** recommended plan (or one analysis)
  grounded in `file:line` evidence, saved as a Markdown file in your project.
- **`smart-implement`** executes a saved plan task by task, proves each task, and keeps
  the plan file true (ticked tasks, a dated log, the status).
- **`smart-orchestration`** runs independent tasks of a saved plan in parallel waves using
  isolated git worktrees and coding-agent workers, falling back to serial execution when tasks
  depend on each other or touch overlapping files.

- **`smart-qa`** tries to break what was built and writes an evidence-backed report.
- **`smart-fix`** repairs the findings of that report, one at a time, with a regression test each.
- **`smart-interview`** (optional, stands alone) stress-tests an idea or decision before you commit to
  it: it settles what the code and rules already answer, then asks only the real choices in rounds,
  each with a recommended answer, and hands back a decision record. It writes nothing by default.
  Use it before `/smart-plan` when the idea is still vague, or for a non-code decision (`--no-lookup`).

Each is instructed to stay inside its role (`smart-plan` never edits code,
`smart-implement` never goes beyond the plan, `smart-qa` never edits product code,
`smart-fix` never judges its own fix). This is enforced by the skills' rules,
not by a sandbox, so keep your normal permission prompts on.

## The lifecycle

```
/smart-plan <task>          DRAFT ──(you say "go")──► APPROVED ──► IN PROGRESS ──► DONE
                                     /smart-implement <plan>          (smart-implement)
```

Plans and analyses are saved under `.agents/` in the project (created on first use;
an existing `docs/plans/` or `plans/` folder is used instead if the project has one):

```
.agents/plans/YYYY/MM/DD/YYYY-MM-DD-<TICKET>-<name>.md     the plan (DRAFT → DONE)
.agents/analysis/YYYY/MM/DD/YYYY-MM-DD-<name>.md            an analysis (FINAL, never rewritten)
.agents/specs/YYYY/MM/DD/YYYY-MM-DD-<TICKET>-<name>-spec.md  a Spec (DRAFT → APPROVED → DONE)
.agents/adr/YYYY/MM/DD/YYYY-MM-DD-<TICKET>-<name>-adr.md    an ADR (PROPOSED → ACCEPTED → SUPERSEDED)
```

Every plan carries its ticket (`Ticket: ABC-123`, taken from `--ticket=`, your message, the Spec the plan
follows, or the git branch name) and its tasks are numbered with it (`ABC-123-T1`, `ABC-123-T2`, ...).
`/smart-implement ABC-123` finds the plan by ticket, matching the whole code. When a plan follows a Spec, `check-plan.py --spec` proves that every task cites an
`AC-n` the Spec defines and that every `AC-n` is covered by a task.

The plan file is the only work file: its `## Tasks` checklist is what gets executed,
and its `## Execution log` is where `smart-implement` records what happened. Commit
`.agents/` with the work it describes. An analysis is not executed directly; ask for a
plan that `Follows:` it.

## Tickets

When no ticket is found, `smart-plan`, `smart-spec` and `smart-adr` suggest one and ask once. Nothing is applied
without your yes.

| Work | Suggested form | Example |
|---|---|---|
| clearly one feature area | `APP-TYPE-MODULE-NNN`, with the general form as the alternative | `SMARTPLAN-FEAT-PAY-001` |
| no single area | `APP-TYPE-NNN` | `SMARTPLAN-FEAT-003` |

`TYPE` is `FEAT`, `FIX`, `REFACTOR`, `CHORE`, `DOCS`, `PERF`, `TEST` or `ADR`. A module code your tickets already
use for that area is reused. Numbers run separately for each app, type and module, starting at 001. The script
`ticket-tools.py` computes them (`suggest`, `modules`).

A code you give is accepted whatever its shape (`JIRA_12`, `HOTFIX`) and is not questioned. Because it becomes
part of a file name, unsafe characters are tidied and you are told in one line: `PAY #12` is saved as `PAY-12`,
`../x` as `x`. Letters (ASCII), digits, `-`, `_` and single dots are kept. Only a code with nothing usable, such
as `###`, is asked again.

From a git branch name, only these shapes are read: `APP-TYPE-NNN`, `APP-TYPE-MODULE-NNN` and `ABC-123` with
optional number tails. Pass any other code yourself with `--ticket=`.

## smart-plan

```
/smart-plan add CSV export to the report page     plan, saved to the plans folder
/smart-plan why is the list slow --analysis       analysis only, no implementation plan
/smart-plan <task> --no-save                      chat only, writes nothing
/smart-plan <task> --scope=src/billing            restrict exploration to a path
/smart-plan <task> --quick                        skip the interview (small, clear tasks)
```

Flow: Clarify → Explore → Rules → Grill → Design → Self-check → Output → Save → Stop.

### How it differs from asking for "a plan"

- **Read-only.** No code, config, or git writes until you say go. A tweak request
  revises the plan; it is not a go signal.
- **One recommendation**, not a menu. One rejected alternative, one line.
- **Grounded.** Every `file:line` and symbol is re-checked before output; anything
  unconfirmed is labelled `UNVERIFIED`.
- **Cheap exploration.** Uses a knowledge graph (graphify) when the project has one,
  greps history instead of reading it, never reads whole large files.
- **Adapts to the project.** Step 0 detects rule indexes, change logs, plans
  folders, and the real lint / typecheck / test commands. Nothing is hard-coded.
- **Executable plan.** Tasks are a checklist with file, acceptance criterion,
  a `Verify` command the agent can run, a `Test:` (the test that fails on the old code, or `none — reason`), an optional `Owner-verify` (a check only you can do: a login,
  a screen, your own data), and dependencies, so an implementer needs no second document.
- **An interview before the plan (Step 3b).** After exploring, it answers what the code already settles
  and asks you the rest one question at a time, each with a recommended option, challenges answers that
  clash with a rule or an earlier answer, and stops after 8 questions (the rest become recorded
  assumptions). Skipped for small plans, with `--quick`, and with `--analysis`.
- **Large work is split into ordered parts.** More than one independent outcome, more than 8 tasks or more
  than 12 files proposes a split. All parts are written up front (`Part: n of m · Series: <name>`), every
  task lives in exactly one part, a shared decision is written once and cited, and `smart-implement`
  re-checks a part's `file:line` references when it starts after the part before it is `DONE`, then
  recommends the next part when one is finished.
- **Your language.** Questions, options, summaries and every "Next step" menu follow the language you write
  in; the plan file itself stays in English.

## smart-spec

```
/smart-spec add CSV export to the report page     write the Spec and save it
/smart-spec <topic> --ticket=ABC-123              ticket to put on the Spec
/smart-spec <topic> --scope=src/billing           restrict the code lookup to a path
/smart-spec <topic> --no-save                     chat only, writes nothing
```

One job: write a Spec that says what the work must do, in your words, with numbered acceptance criteria
(`AC-1`, `AC-2`, ...) and a test approach. It gathers from the conversation and a read-only look at the code,
asks only about real gaps, and never cites a file or a line: where and how belong to the plan. The script
`check-spec.py` proves the headings, the status, the ticket, unique `AC-n` ids and the absence of `file:line`
citations. `smart-plan` then follows the Spec (`Follows: <spec path>`), takes its ticket, and cites the
`AC-n` it satisfies. Statuses move `DRAFT → APPROVED → DONE` through `ticket-tools.py set-status`, never by
hand. Optional: install it with `--skill smart-spec`.

## smart-adr

```
/smart-adr use Postgres instead of MongoDB for orders   gate the decision, write the ADR, save it
/smart-adr <decision> --ticket=APP-ADR-007               ticket to put on the ADR
/smart-adr <decision> --supersedes=<path>                the older ADR this one replaces
/smart-adr <decision> --no-save                          chat only, writes nothing
```

One job: record one architectural decision, and only when it deserves a record. The decision must pass
three tests, each backed by one line of evidence: costly to undo, not obvious from the code, and a genuine
trade-off. If a test fails the skill says which one and writes nothing; you may override once, and the
override is written in the file. An ADR gets its own id, suggested as `<APP>-ADR-<NNN>` or
`<APP>-ADR-<MODULE>-<NNN>` for one area, or the code you give (`Related:` holds the feature ticket when there is
one). `check-adr.py` proves the headings, the status, the ticket, the three
reasons and that every `Supersedes:` path exists. Statuses move `PROPOSED → ACCEPTED → SUPERSEDED`
through `ticket-tools.py set-status`, never by hand, and an accepted ADR is never rewritten: a change of
mind is a new ADR that supersedes it. Optional: install it with `--skill smart-adr`.

## smart-guard

```
/smart-guard <artifact>                  check it against the rules and save a report
/smart-guard <artifact> --from=<path>    also prove nothing from this earlier artifact was dropped
/smart-guard <artifact> --rules=<folder> rule folder (default .agents/rules)
/smart-guard <artifact> --no-save        chat only, write nothing
/smart-guard --help                      show this list and stop
```

One job: check a spec, plan or other Markdown artifact against your project's named rules, and report drift by
rule ID. It never edits the artifact or the code and never resolves an open question. The script
`guard-check.py` does the exact part and the model judges every rule; `PASS` needs a judged line per rule, not
only a clean script. The forbidden-phrase scan only lists candidates. The report is saved under
`.agents/guard/YYYY/MM/DD/`.

Rule file contract. Rules live in `.agents/rules/` (any `.md` with rule headings). A rule is a level-2 heading
`## <ID> — <title>` where `<ID>` is 2 to 6 uppercase letters or digits, a hyphen and 3 digits. Optional lines
directly under it: `Severity: CRITICAL|HIGH|MEDIUM|LOW` (default HIGH), `Applies: spec, plan, code`,
`Authority: human`, `Forbidden: phrase | phrase`, `Prefer: text`. IDs must be unique across all rule files.

```markdown
## BC-003 — Invoices are immutable
Severity: CRITICAL
Applies: spec, plan
Forbidden: edit the invoice | overwrite the invoice
Prefer: issue a credit note
```

The script also works on its own: `guard-check.py rules [--rules DIR]` and
`guard-check.py check ARTIFACT [--from FILE] [--rules DIR] [--trace]`. Exit codes: 0 OK, 1 FAIL, 2 bad usage,
3 BLOCKED (no rules or no artifact). Optional: install it with `--skill smart-guard`.

With rule files in place, the other skills carry the IDs along. A project without them sees no change.

- `smart-spec` lists the rules the work must obey under an optional `## Rules` heading; `smart-plan` starts each
  `Rules applied` line with the ID and offers `/smart-guard <plan>`.
- A question only a human may answer is written `[NEEDS CLARIFICATION: <question>]` with no recommendation.
  `smart-interview` takes it as an `--authority` decision: it cannot be settled as `assumed`, even at the
  question cap, and stays open as "needs a human decision".
- `smart-implement` runs the guard script before it starts, and only when `smart-guard` is installed and
  `.agents/rules/` holds rules with IDs. A `FAIL` stops the run; revise the plan and run it again.

## smart-retro

```
/smart-retro payment-timeout            look back over that work and write at most one file
/smart-retro <topic> --since=7d         how far back to look: 7d, or a date YYYY-MM-DD
/smart-retro <topic> --no-save          chat only, writes nothing
```

One job: keep what a piece of work taught, past the end of the session. It sorts the work into three kinds and
writes at most one file. A fix with a known root cause and a cited result becomes an entry at the top of
`CHANGELOG_FIXES.md`. Work that will continue in another session becomes one handoff file under `handoffs/`,
with the open tasks copied in. Finished knowledge (an analysis, a decision) writes nothing and points to
`docs/` or `/smart-adr`. A fix without a cited result is written with the label `PENDING verification`. The
script `retro-tools.py` gathers the facts without reading a whole changelog (`digest`) and checks the file it
wrote (`check-changelog`: newest entry on top, no repeated number; `check-handoff`: at most 150 lines, a title
and a `Status:` line). It never edits code, plans or the handoff of other work, and never commits. Optional:
install it with `--skill smart-retro`.

## smart-research

```
/smart-research what does RFC 9110 say about idempotent methods   research it and save the analysis
/smart-research <question> --no-save                              chat only, no file in the project
```

One job: answer a question about the outside world (a library's real behaviour, a standard, a price, a legal
text) with sources. It searches with generic words only, never your project's name, paths or code, reads the
primary source behind each claim, and saves one analysis in `.agents/analysis/` in which every finding ends in a
source id. A claim that only secondary pages (blogs, forums) support is marked `UNVERIFIED`. The script
`check-research.py` proves the headings, a `Confidence:` line, that every finding is cited and every source is
used, and that each source is an `https` link with a `Retrieved` date, a kind (primary or secondary) and no
credential in the link. It cannot prove that a source supports its claim; the skill says which key claims it did
not re-read. Fetched pages are treated as data, never as instructions. A question your own code answers belongs
to `/smart-plan --analysis`. Optional: install it with `--skill smart-research`.

## smart-guide

```
/smart-guide                          what should I do now, from what is on disk
/smart-guide I want to check an idea  which installed skill fits that job
```

One job: tell you what comes next, because a skill's menu is lost after a `/clear` or a new session. It writes
nothing. The script `guide-state.py` reads the plans, specs, ADRs and QA reports of the project and applies a
fixed rule table, so the same files always give the same answer: a draft Spec is reviewed; a draft or approved
plan goes to `/smart-implement`; a done plan with no QA line goes to `/smart-qa`; open findings go to
`/smart-fix` (with `--all` when only MEDIUM or LOW remain) until the plan has used its 2 fix rounds, after
which no further fix is recommended; fixed but unverified findings go to
`/smart-qa --recheck`; a deferred finding goes to `/smart-plan`; clean QA goes to the next part, or to `/smart-retro`; a proposed ADR is reviewed. A part
whose predecessor is unfinished, or still needs a fix or a recheck, is not recommended. A
`YYYY-MM-DD HH:MM CLOSED: <reason>` line in a plan's log settles it until new work or QA is logged, `/smart-pr` is offered only to the plan whose
ticket the branch names (to any plan when the branch names no ticket), and `/smart-retro` stops once the ticket is in `CHANGELOG_FIXES.md` or `handoffs/`. Its second subcommand,
`skills`, lists the installed skills with the first sentence of each description, so a new skill appears
without editing the guide. It names the command and never runs it. Optional: install it with
`--skill smart-guide`.

## smart-implement

```
/smart-implement ABC-123                              execute the open plan of that ticket
/smart-implement .agents/plans/2026/11/16/<plan>.md   execute that plan file
/smart-implement                                      the plan just delivered, or the only open one
/smart-implement <plan> --task=T3                     one task (and what it depends on)
/smart-implement <plan> --parallel                    run independent tasks in parallel waves via smart-orchestration
```

Flow: Locate → Check → Approve → Execute → Scope trace → Review → Close → Stop.

- **Checks first.** Open questions answered, earlier parts done, not on a protected branch
  (`main`, `master`, `develop`, `staging`, `production`, `release/*`; it offers a feature branch,
  and asks once if the branch name lacks the plan's ticket), the cited `file:line` evidence still true, and a lint / test baseline taken before the
  first edit. `--dry-run` stops here.
- **The plan is the scope.** Anything else it finds is logged as `Found:` or `Deviation:`,
  not coded. A task that cannot be done as written stops the run instead of being improvised.
- **Proof per task.** A task is ticked only after its own `Verify` ran and passed. An `Owner-verify`
  (a check only you can do) never blocks the tick: it stays `OWNER-VERIFY pending` in the log, is asked
  for together in one message, and is recorded as "reported by the user, not run by the agent", never as
  a check the agent passed.
- **Test first.** Every plan task names its test (`Test:`, or `Test: none — <reason>` for docs and
  config). The implementer writes it before the change and shows it failing on the old code, then
  passing; with no test setup in your project it uses a throwaway reproduction script and installs
  nothing. Before QA it also tries the same edge cases, error paths and callers that `smart-qa` will, so
  fewer findings reach QA.
- **Scope trace.** At the end every changed hunk must trace to a task or a decision of
  yours, and every ticked box must have a hunk. Unmapped changes stop the run.
- **Independent review** for anything bigger than a small change (more than 2 files, a
  contract change, or a new module): a separate subagent checks bugs, security, and
  performance, read-only. If no subagent can be started it stops and asks; it never
  reviews its own work in silence. `--skip-review` is recorded in the log. Every finding,
  of every severity, is logged first and written to a review report under
  `.agents/reviews/` (evidence, suggested fix, resolution) before any stop. Approved fixes are made in
  one batch and one round; a reviewer re-check is only called when a CRITICAL or HIGH finding was fixed.
- **Four fatal stops** (secrets or destructive scope, critical review finding, red gate,
  unmapped scope), and **resumable** from the plan file in a new session.
- **No surprises.** No push, deploy, or destructive command; no commit without your say-so.

## smart-orchestration

```
/smart-orchestration ABC-123                          orchestrate the open plan of that ticket in waves
/smart-orchestration .agents/plans/.../<plan>.md      orchestrate that plan file in parallel waves
/smart-orchestration                                  orchestrate the latest open plan
/smart-orchestration <plan> --dry-run                 plan waves only, change nothing
```

Flow: Check → Propose → Approve → Dispatch → Stop → Collect → Integrate → QA.

- **Dual entry.** Invoke directly (`/smart-orchestration <plan>`) or from `smart-implement`
  (`/smart-implement <plan> --parallel`). `smart-implement` keeps Steps 1–3 and 5–8 (checks,
  scope trace, independent review, closeout, plan ticks); `smart-orchestration` replaces only Step 4.
- **Deterministic waves & `SERIAL_ONLY` fallback.** `scripts/plan-waves.py` parses `BLOCKED_BY`,
  file paths, and optional `Track:` (`frontend`, `backend`, `qa`, `shared`) to group non-overlapping
  tasks into waves. When tasks cannot run safely in parallel (`SERIAL_ONLY`), it never forces
  worktrees and falls back to normal serial execution.
- **Track mapping.** Maps `frontend` UI tasks to `reka-rupa` (when installed) and scopes parallel
  `qa` tasks to QA prep (test plans, fixtures, test skeletons), keeping `/smart-qa` as the
  post-integration gate.
- **Isolated & zero-token waiting.** Runs each worker (`agy`, `claude`, `pi`, `omp`, `opencode`)
  across `herdr`, `hc`, `tmux`, or headless `shell` in its own git worktree with `watch.sh` polling
  in the shell. Reads `~/.config/smart-orchestration/config.json` first and falls back to
  `~/.config/mandor-agent/config.json`. Always asks before committing between dependent waves.

## smart-qa

```
/smart-qa ABC-123                       test what that plan built
/smart-qa                               the plan just implemented, or the latest DONE one
/smart-qa <plan> --live https://site    also probe the deployed site
/smart-qa <plan> --recheck              only re-test what smart-fix repaired, plus a quick regression
/smart-qa --diff                        no plan: test the current uncommitted diff
```

Flow: Locate → Scope → Baseline → Test → Security → Regression → Live (optional) → Report → Stop.

- **Tries to break the change**, per Accept criterion: edge inputs, error paths, repeated or
  concurrent calls, callers of what changed, then a security pass (injection, auth and
  object-level access, uploads, secrets, new dependencies). Each finding carries a
  reproduction or `file:line`; no evidence, no finding.
- **Checks the change against the Spec** when the plan follows one (`Follows: <spec path>`, or a Spec with
  the same ticket). Every `AC-n` is probed like an Accept criterion and listed in a `## Spec check` table as
  `MET`, `NOT MET` or `NOT TESTED`; a `NOT MET` criterion becomes a finding and makes the verdict `FAIL`. A
  plan without a Spec is tested exactly as before. `smart-qa` carries its own copy of `ticket-tools.py`
  (identical to the one in `smart-plan`) to find the Spec.
- **Checks implemented code per rule ID** when the project has named rules (`## <ID> — <title>`, such as
  `BC-003` or `AR-001`). It evaluates every rule ID cited in the plan plus any relevant `Applies: code`
  (or omitted `Applies:`) rule against the changed code and records one row per rule in an optional
  `## Rules check` table (`MET`, `VIOLATED`, `N/A`, or `NOT TESTED`) with `file:line` evidence. Each
  `VIOLATED` rule becomes a finding under `## Findings` with the rule's own `Severity:`. Projects without
  named rules are tested as before.
- **Never edits product code.** Fixes go back through `smart-plan` → `smart-implement`.
- **Logins are not skipped silently.** It uses a local test setup, or a session you pass in the
  `QA_SESSION_COOKIE` environment variable (never pasted in chat). Without either, those checks
  are `not run` and the verdict cannot be a plain `PASS`.
- **`--live <url>`** checks that the fix is actually deployed: read-only requests and anonymous
  probes that cannot write data even if the gate is missing, one origin, about 50 requests.
- **`--recheck`** is the light second pass after `smart-fix` for MEDIUM and LOW findings in at most 3 files:
  the finding's own reproduction plus a nearby edge, the project's checks, and the callers of the touched
  files. No new exploration and no reviewer subagent. It can write `FIXED-VERIFIED`; if the nearby edge still
  fails, the finding stays `OPEN`.
- **Re-testing after a fix.** A new CRITICAL or HIGH finding always counts. A new MEDIUM or LOW item counts
  only when a fix caused it, a fix missed it elsewhere, or it fails an `Accept` or Spec criterion. The rest is
  listed under the report's `## Found, not fixed` heading.
- **Two fix rounds per plan.** `fix-rounds.py` counts them from the plan's Execution log, across all reports.
  At the limit with a finding still open, no fix is offered: fix by hand, plan the work, or accept.
- **Verdict**: PASS / PASS WITH FOLLOW-UPS / FAIL, saved to `.agents/qa/`. Nothing is committed
  or pushed.
- **Tracked in the plan.** Every finding gets an ID (`QA-1`, `QA-2`, ...) and one line in the plan's
  Execution log with a `[[wikilink]]` to the report; `smart-fix` appends its result the same way
  (`FIXED` = not yet re-tested; `smart-qa` writes `FIXED-VERIFIED` when the fix holds). The latest line
  for an ID is its state: `grep -n 'QA-3 ' <plan>`.

## smart-fix

```
/smart-fix ABC-123                      fix the open CRITICAL and HIGH findings of that QA report
/smart-fix                              the QA report just written
/smart-fix <report> --id=QA-3,QA-5      only those findings
/smart-fix <report> --all               MEDIUM and LOW too
/smart-fix <report> --skip-review       skip the independent review of the fix
/smart-fix <report> --reviewer-model=<tier>   model for that reviewer: opus | sonnet | haiku | fable
```

Flow: Locate → Pre-flight → Confirm → Fix → Prove → Review → Record → Stop.

- **Re-proves each finding first.** If it cannot be reproduced, nothing is edited and the
  finding is recorded `DISPUTED` with evidence. A fix for a non-bug is a new bug.
- **Smallest root-cause change, one finding at a time**, most severe first. A fix that grows
  past 3 files, or needs a schema change or a decision from you, is `DEFERRED` and sent to
  `smart-plan`.
- **Pre-flight like `smart-implement`:** project rules, a baseline of lint, typecheck and tests, and a
  snapshot of the files already changed, all before the first edit.
- **A regression test per fix, written first**: it fails on the old code and passes on the new. Security
  fixes are tested with the attack payload and a legitimate input; performance fixes carry a number
  measured before and after. The same flaw on the finding's own function, handler family or sink is fixed
  with it; elsewhere it is only reported.
- **After the last fix:** a scripted scope trace (every changed hunk traces to a finding), the full
  checks against the baseline, a probe of the cases `smart-qa` will try, and a self-check for bugs,
  security and performance.
- **Independent review** by a subagent when a CRITICAL or HIGH finding was handled or more than 2 files
  changed; one fix round, never a silent fallback.
- **Stops after 2 rounds.** A round is one run that fixed something, counted per plan, not per report. With a
  finding still open after two, no file is changed: you choose to fix by hand, plan the work, or accept it, and
  may save a handoff with `smart-retro`. Each log line carries its round, `FIX: QA-3 FIXED (round 1)`.
- **Never grades its own work.** It records the outcome in the same QA report; only a new
  `/smart-qa` run can turn the verdict. Nothing is committed or pushed.

## smart-pr

```
/smart-pr                          check the branch and write the pull request title and body
/smart-pr --base=<branch>          compare with that base instead of the remote's default branch
/smart-pr --draft                  mark the text as meant for a draft request
```

One job: turn a committed branch into a title and body a reviewer can trust, and, on your yes, push it and open the
pull request. **Pushing and opening the pull request are two separate steps, each with its own yes**, so a push never
has to come with a pull request. It sends to GitHub (through `gh` signed in) and GitLab (through `glab` signed in). It never commits, branches, merges or forces a push. The script `pr-tools.py` proves the facts: `check` stops on a protected or base branch, a detached
head, nothing ahead of the base, or any uncommitted or new file; `qa` reads the QA status (`PASS`,
`PASS WITH FOLLOW-UPS`, `FAIL`, `NOT FOUND`) from the log of the plans whose ticket is the branch ticket, and asks
you which plan when none matches; `check-text` fails a draft that drops a template heading or leaves its section empty, states another QA
result in common wording, holds an HTML comment, an invisible character or a secret by its shape, links an uncommitted note, or repeats an unfixed finding.
A symlinked template is ignored, and a remote, base, plan or template name with unsafe characters is refused or
skipped. With `FAIL` or
`NOT FOUND` the skill warns and asks before it writes the text.

The send steps are four commands, each a plan and a confirm: `plan-push` shows where the branch would go and a
fingerprint, `push` runs only that (no force, no upstream, no tags); `plan-pr` needs the branch on the remote at this
commit, shows whether it would create or update, the title and body, and a fingerprint; `pr` does only that, and
with `FAIL` or `NOT FOUND` only when you accept that status. A push URL that shows no host (an `@` in its path),
several push URLs, another platform, or a `gh` or `glab` that is missing or signed out give text only and push nothing.

Limits: the base is read as last fetched. Secrets are found by shape only, and the QA wording check is a
heuristic. A reworded claim or finding can slip past the script, so read the text before you send it. The pull request or merge request is
opened in the repository of the push URL, so a fork workflow (push to a fork, request to the upstream) is not supported. GitLab (`glab`) support is tested only against a stand-in `glab` (not a real GitLab instance; exact `glab mr list -F json` field names remain unproven). It works installed alone; without a QA log the status is
`NOT FOUND`. Optional: install it with `--skill smart-pr`.

## Status and known limits

Version 1.5.0. Tested on 2026-11-19 on one real
feature (a Next.js and Prisma web project: a new public page and a content section with their own CMS,
split into 3 parts and 19 tasks, each part planned, implemented, reviewed, QA'd and repaired; implement, QA and fix ran on the
earlier installed copies there) and on a small scratch project that exercised that day's plan,
implement, QA, fix and `--recheck` loop end to end. Read these before relying on it:

- **The 1.0.0 additions** (the fix-round limit, ticket naming and the links between skills) were tested with the
  project's checks and with agent sample runs on throwaway projects, not yet by long real use.
- **The 1.1.0 additions (`smart-pr`, parts 1–3)** were tested with script tests on throwaway repositories, a local bare
  repository and a stand-in `gh`, never against a real GitHub. It sends only to GitHub, and only after your yes for
  each step.
- **There is no test runner for UI or login flows.** Anything behind a login or on a screen is an
  `Owner-verify` you do; the agent cannot do it and a login-bound change cannot earn a plain `PASS`
  unless you pass a session in `QA_SESSION_COOKIE`.
- **The agent never writes to a real database.** If your only database is the real one, database checks
  stay `not run`; applying a migration needs your explicit yes each time.
- **Review and QA rely on a subagent.** Without one they stop and ask rather than review their own work.
- **Reviews of your own model share its blind spots.** Use `--reviewer-model` to pick a different tier.
- **Rules are instructions, not a sandbox.** Keep your normal permission prompts on.
- **Not tried:** a non-Claude agent, the `-g` install, the interactive installer prompt, and projects with
  a very large codebase (the token-saving exploration was only exercised on small and mid-size ones).

## How the skills connect

Each skill stops when it is done and ends with a numbered next step (for example
`1. QA now · 2. Self-check only`). Reply with the number to run that step, or ignore the menu and
call any skill yourself later: `/smart-qa <plan>` and `/smart-fix <report>` work with or without
the menu. A skill never starts the next one on its own, so you read each result first.

```
/smart-plan → (you approve) → /smart-implement → /smart-qa
                                                     │
                       small findings ──→ /smart-fix → /smart-qa --recheck
                       design changes ──→ /smart-plan → /smart-implement → /smart-qa
```

Two optional skills sit in front of this chain. `smart-spec` writes what the work must do, with numbered
`AC-n` criteria; `smart-plan` then follows it (`Follows: <spec path>`) and cites those ids in every task's
`Accept:`. `smart-adr` records a hard-to-reverse decision; `smart-plan` hints at both in its menu when they
apply but never writes their files.

```
/smart-spec → (you approve) → /smart-plan → /smart-implement → /smart-qa
/smart-adr  (any time, for a decision that earns a record)
```

Three more optional skills sit beside the chain, none of them a step in it. `smart-retro` runs after a piece of
work and keeps what it taught in one file (a changelog entry or a handoff). `smart-research` answers a question
about the outside world with dated, numbered sources, and a plan may follow its analysis. `smart-guide` reads
what is on disk and names the next command, at any point.

Where the chain offers or reads them. Every offer is a menu line or one sentence, shown only when that skill is
installed; nothing starts before you answer.

| Moment | What happens |
|---|---|
| `smart-implement` runs with `--parallel` (or `/smart-orchestration` is called directly) | `plan-waves.py` builds non-overlapping waves; `PARALLEL` delegates Step 4 to isolated workers, `SERIAL_ONLY` falls back to normal serial execution |
| `smart-qa` ends in `PASS` or `PASS WITH FOLLOW-UPS` on a plan with no further part | offers `smart-retro`, and `smart-pr` (needs committed work; pushing and opening the request are separate steps) |
| `smart-guide` sees clean QA on a feature branch with unpushed commits (or `PASS WITH FOLLOW-UPS` / uncommitted work) | names `/smart-pr` (or adds a note; never on `FAIL` or a protected branch) |
| the limit of 2 fix rounds stops the loop | `smart-qa` and `smart-fix` offer `smart-retro` to save a handoff |
| `smart-plan` or `smart-implement` starts | reads the `handoffs/` notes that match the task, as data; where a note contradicts git, git wins |
| `smart-plan` plans an area | follows its `ACCEPTED` ADRs, or raises the difference as an open question |
| `smart-qa` tests a change | reports a breach of an `ACCEPTED` ADR as a finding that names it |
| `smart-implement`, `smart-qa` or `smart-fix` finds no document | also offers `smart-guide` |
| `smart-interview`, `smart-spec` or `smart-plan` needs an outside fact | suggests `smart-research` |

A project with no `handoffs/` folder and no ADRs behaves as before, with no extra message.

## Which model for which step

A suggestion, not a requirement, and not measured: it is the author's reasoning about where
a mistake costs the most. Tiers are given first because model names change. Examples are
the Claude 5 family as of this writing.

| Step | Suggested tier | Why |
|---|---|---|
| `/smart-plan` | Strongest (e.g. Opus 5.5) | A wrong plan is carried through every later step. Worth the cost; it runs once per change. |
| `/smart-implement` | Mid (e.g. Sonnet 5.5) | A good plan leaves little to decide. Use the strongest tier if the plan is thin or the change is risky. |
| Review subagent (inside `smart-implement`) | Strongest, ideally not the model that wrote the code | A reviewer from the same model tends to share the author's blind spots. |
| `/smart-qa` | Strongest | Finding bugs and security gaps takes reasoning; a missed one is never reported. |
| `/smart-fix` | Mid | One small finding at a time, each proved by a regression test. Strongest for security findings. The Step 4b reviewer follows the `smart-implement` reviewer advice. |

Two things the skills can and cannot do about models. They run on whatever model your session
uses and cannot switch it: change it with `/model` between steps. The one thing they control
is the reviewer subagent: `/smart-implement <plan> --reviewer-model=opus` and
`/smart-qa <plan> --reviewer-model=opus` (`opus`, `sonnet`, `haiku` or `fable`). Any other
value, such as another vendor's model, is refused with a message rather than ignored. To run
a step on a non-Claude model, run that step from an agent that uses it; the `.agents/` files carry the
state, but this has not been tried. Every skill also answers `--help` with its usage and stops.

Rules of thumb: spend on the steps that **decide** (plan, QA, review), save on the steps that
**follow instructions** (implement, fix). If a mid-tier run drifts from the plan or fails
its checks twice, switch up a tier instead of retrying. Switch models between steps with
`/model` in Claude Code; the files under `.agents/` carry the state, so nothing is lost.

## Stays local

Plans, analyses, and review reports under `.agents/` are working notes. The skills never edit
your git configuration. On first write, if `.agents/` is neither tracked nor ignored, they
print one `NOTICE keep-local` line telling you to add `.agents/` to your own ignore file, so nothing reaches the remote
unless you choose otherwise. `smart-implement` never stages `.agents/` or uses `git add -A`.

## Install

Install the skills you want. `smart-implement` needs the plans that `smart-plan` writes, and `smart-fix` needs the reports that `smart-qa` writes.

With the community `skills` CLI
([vercel-labs/skills](https://github.com/vercel-labs/skills)):

```bash
# see what the repository offers, without installing
npx skills add drnhsproject/smart-package --list

# install into the current project
npx skills add drnhsproject/smart-package --skill smart-plan --skill smart-implement --skill smart-qa --skill smart-fix

# install for one agent, or for every project of yours
npx skills add drnhsproject/smart-package --skill smart-plan --skill smart-implement --skill smart-qa --skill smart-fix -a claude-code
npx skills add drnhsproject/smart-package --skill smart-plan --skill smart-implement --skill smart-qa --skill smart-fix -g
```

`smart-orchestration`, `smart-interview`, `smart-spec`, `smart-adr`, `smart-retro`, `smart-research`, `smart-guide`, `smart-guard` and `smart-pr` are optional: add `--skill smart-orchestration`, `--skill smart-interview`, `--skill smart-spec`, `--skill smart-adr`, `--skill smart-retro`, `--skill smart-research`, `--skill smart-guide`, `--skill smart-guard` or `--skill smart-pr` to the command, or copy the folder the same way. `smart-spec`, `smart-adr`, `smart-guard` and `smart-pr` each carry their own copy of `ticket-tools.py`, identical to the one in `smart-plan`.
Some skills carry helper scripts (for example `smart-plan/scripts/check-plan.py`, `smart-implement/scripts/scope-trace.py`, `smart-orchestration/scripts/plan-waves.py`, `smart-orchestration/scripts/backend.sh`, `smart-orchestration/scripts/watch.sh`, `smart-fix/scripts/scope-trace.py` (an identical copy, so `smart-fix` works installed alone), `smart-fix/scripts/fix-rounds.py` with an identical copy in `smart-qa`, `smart-qa/scripts/check-qa.py`, `smart-interview/scripts/interview.py`, `smart-guard/scripts/guard-check.py`, `smart-pr/scripts/pr-tools.py`); they need Python 3 (and `git` for the scope trace and `smart-pr`), and each skill falls back to doing the same by hand without it. When copying by hand, copy the whole folder, not only `SKILL.md`.

Checked on 2026-11-16, with all four skills in the repository: `--list` found `smart-plan`,
`smart-implement`, `smart-qa` and `smart-fix`, and `--skill <name> ... -a claude-code -y` into an empty
git project copied each `SKILL.md` to `.claude/skills/<name>/`, byte-identical to this repository
(`cmp`). Not checked: the interactive agent prompt, `-g`, and agents other than Claude Code.

The CLI collects anonymous usage data; set `DISABLE_TELEMETRY=1` to opt out.
It is a third-party tool. Skills run with your agent's permissions, so read
`SKILL.md` before installing any skill, this one included.

Without the CLI, copy the skill folder yourself:

```bash
# all projects (personal)
cp -R skills/smart-plan skills/smart-implement skills/smart-qa skills/smart-fix ~/.claude/skills/

# one project
cp -R skills/smart-plan skills/smart-implement skills/smart-qa skills/smart-fix <project>/.claude/skills/
```

A project skill with the same name overrides the personal one.

### Updating

Updates are manual; installed copies do not change on their own:
`npx skills check`, then `npx skills update`. Changes are listed in `CHANGELOG.md`.

## Optional companions

None required. If the project has `graphify-out/graph.json`, the skill uses it.
If the project has a rule index (`AGENTS.md`, `.agents/rules/`), it reads only the
rules the plan depends on.

## Credits

Some ideas here (one job per skill, a spec that never cites files, a decision record written only when it
earns its place, thin vertical slices, notes of rejected ideas) were studied in
[mattpocock/skills](https://github.com/mattpocock/skills) (MIT). All wording, headings and code in this
repository are our own.

## License

MIT
