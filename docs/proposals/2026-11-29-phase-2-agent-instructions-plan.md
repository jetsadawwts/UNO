# Phase 2 plan: agent instructions (Responsibility, HANDOFF, DELIVERABLES)

**Status:** plan for the Human Owner (JWT). Draft 1, 2026-11-29. Nothing has been implemented.
**Parent:** `docs/proposals/2026-11-29-agent-operational-flow.md` revision 6 (approved 2026-11-29, phase by phase). Phase 1 is done as v0.5.26 (`route.py`, `ledger.py`, the registry).
**Gate:** no file in `plugins/` or `tests/` changes until the owner approves this plan.

---

## 1. Goal and acceptance check

Every member's instructions say the same things in the same place. Every member returns two new blocks that `route.py c3` and `ledger.py` can read:

- **Responsibility:** what the member owns, notices, may do, must deliver, keeps as evidence, reports, and when it stops.
- **HANDOFF:** work another member should do.
- **DELIVERABLES:** the status of the member's own deliverables.

Theta gets the documentation lifecycle and the storage rules from proposal §E. Gamma gets the screenshot rules.

**Done when:**

- A new instruction test, `tests/test_agents.py`, passes:
  - All 12 agents have the same Responsibility headings.
  - Every return block has HANDOFF and DELIVERABLES.
  - The example lines in each agent parse with `route.py`'s HANDOFF parser and use only the ledger's statuses and reason codes.
  - Every agent's `tools:` line is unchanged, so this phase grants nothing new.
- The test suites from v0.5.26 still pass.
- The data check passes.
- The owner has read the agent diffs.

## 2. Scope

**In scope**

| # | File | Change |
|---|---|---|
| 1 | all 12 `plugins/core/agents/*.md` | new `## Responsibility` section; HANDOFF + DELIVERABLES in every return block (both modes for Gamma, Delta, Lambda) |
| 2 | `doc-writer.md` (Theta) | documentation lifecycle (E steps 1–8 that work without a browser); HTML for user-facing docs; where docs and evidence live (E.0) |
| 3 | `ui-designer.md` (Gamma) | screenshot rules: fake-data preview only, naming, where files go, no login, no real data |
| 4 | `skills/onboard/templates/project-profile.md` | `- User docs: <folder>` under `## Preview` |
| 5 | `skills/onboard/SKILL.md` | one line: fill `User docs` (the project's existing folder, else `docs/user-guide/`) |
| 6 | `tests/test_agents.py` (new) + `scripts/smoke_test.sh` | the instruction test |
| 7 | CHANGELOG, README, version **0.5.27** | short entry |

**Out of scope**

| Item | Phase |
|---|---|
| Uno reading HANDOFF/DELIVERABLES, calling `route.py`, passing ledger ids in briefs (`subagent-brief.md`, `work/SKILL.md`) | 3 |
| Moving work off Uno (Mu commits/pushes/opens the draft PR; Delta verifies; Zeta writes PR text; Alpha updates `tasks.md`) | 3 |
| Any `tools:` change, browser access, Playwright, `doc_capture.py`, `doc_check.py`, hook rules | 4 |

## 3. Decisions for the owner

**D1. Ownership moves wait for phase 3.** The proposal's matrix (§C) already gives Mu the branch, commits and the draft PR, and gives Delta verification. If the agents said so now while `/core:work` still has Uno commit, members and Uno would both think they own those steps. So phase 2 writes each Responsibility section with **today's** ownership. Phase 3 switches the agents and the skills in one change. *Recommended.*

**D2. Theta's HTML policy starts now, but screenshots and the validator come in phase 4.** From phase 2:

- Theta classifies each doc: user-facing docs get HTML from Markdown, developer docs stay Markdown.
- Theta writes user docs to the profile's `User docs` folder.
- Theta checks its HTML by hand against a short checklist: one `h1`, `alt` on every image, relative links only, no absolute local paths, CSS inline.

Theta cannot capture screens before phase 4, so a user doc that needs screenshots is reported as `conditionally-complete — no-browser`. It is never reported as `done`. *Recommended.* The alternative is to postpone all of Theta's changes to phase 4.

**D3. Evidence folder.** In onboarded projects `.uno/` is a link to `~/UNO/data/<project>/`. So `.uno/evidence/<T#>/` and `~/UNO/data/<project>/evidence/<T#>/` are the same folder, outside the company repo. Members name evidence relative to it, as `ledger.py` requires.

**D4. DELIVERABLES ids.** Until phase 3 passes ledger ids in briefs, a member writes `-` as the id. The parser accepts `L<n>` or `-`.

## 4. The common blocks

### 4.1 Responsibility section

The same seven headings in every agent. The content comes from proposal §C, adjusted for D1.

```
## Responsibility
- Owns: …
- Notices when called: …
- Does without asking: …
- Must deliver: …
- Evidence kept: …
- Reports to Uno: …
- Stops and asks: …
```

Draft content for each member, with today's ownership:

| Member | Owns | Stops and asks |
|---|---|---|
| Alpha | request → spec + proposed tasks | never approves; `ready` is the owner's |
| Beta | code facts (file:line) | read-only, never stops to ask; reports gaps |
| Gamma | the look of screens | real data on screen; login; a non-UI change |
| Delta | tests; per-step review of Mu's code | weakening a test; production code needed; a login screen |
| Epsilon | the security verdict | never edits; a BLOCK goes to the owner |
| Zeta | the release package | never tags, merges or deploys |
| Eta | the incident record | never touches servers |
| Theta | the documentation lifecycle | a code change is needed; real data; production screens |
| Iota | infrastructure and pipelines | anything that is not local |
| Kappa | the data layer | any database that is not local or test |
| Lambda | ADRs; the final branch review | never decides; the owner approves ADRs |
| Mu | the application code of one step | anything outside the step; the default branch; merge (no commit until phase 3) |

### 4.2 Return blocks

Appended to every existing return block. Nothing is removed.

```
HANDOFF
- <member> — <what> — <evidence: file:line or name> — in-plan: yes/no
  (or "none")
DELIVERABLES
- <L# or -> — done | conditionally-complete | incomplete — <evidence name> — <reason code if not done>
```

**Rules written into every agent:**

- **HANDOFF:** name the member by name (Theta), or by rule id when the member has two rules (`lambda-adr`, `lambda-review`). Write `in-plan: yes` only if the plan lists that member's work. Do not do another member's work yourself.
- **Reason codes:** only `no-preview`, `no-browser`, `login-needed`, `owner-skipped`, `blocked-by-zone`, `out-of-scope`, `other`.
- **No sensitive content:** no prompts, real data, secrets or command output in either block.

## 5. Theta (`doc-writer.md`) additions

These follow proposal §E steps 1–8. Steps 4 and 6 are reduced to what works without a browser (D2).

1. **Find stale docs.** List docs that the diff makes stale: commands, flags, screens, settings. Docs outside the plan go to HANDOFF as `in-plan: no`. Theta does not fix them.
2. **Classify by reader.** User-facing docs get HTML, with Markdown as the source. Developer or internal docs are Markdown only. The plan may override.
3. **Where files go:**
   - User docs go to the profile's `- User docs:` folder. If there is no such line, use the project's existing docs folder, else `docs/user-guide/`.
   - Images go to `<User docs>/assets/<doc>/`.
   - Evidence goes to `.uno/evidence/<T#>/`.
   - Nothing else changes in Theta's edit rules: Theta writes docs files only and never touches the rest of `.uno/`.
4. **HTML rules:**
   - Self-contained, with CSS inline and only relative links and assets.
   - Viewport meta tag, one `h1`, headings in order, `alt` on every image.
   - No absolute local paths.
5. **Screenshots:** none before phase 4. A user doc that needs screenshots is `conditionally-complete — no-browser`.
6. **Statuses:**
   - `done`: written and checked, with every required image present.
   - `conditionally-complete`: the text is checked but images are missing, with a reason.
   - `incomplete`: sources could not be confirmed.
7. **Sensitive tier:** images only from a fake-data preview. Otherwise the doc is text only and `conditionally-complete — no-preview`.

## 6. Gamma (`ui-designer.md`) additions

Gamma's capture **ability** does not change in this phase (that is phase 4). These rules apply to whatever capture Gamma already does:

- **Where it captures:** only from the fake-data preview (profile `Data: fake`) and the allowed hosts.
- **Login:** stop and return `incomplete — login-needed`. Never type a password.
- **File names:** `<screen>-before|after-<viewport>.png`.
- **Where files go:** to `.uno/evidence/<T#>/`, never into the repo. The one exception is images a user doc uses, which Theta places.
- **Hand-off to Theta:** if the UI's text or flow changed, write `HANDOFF Theta`.

## 7. Instruction test (`tests/test_agents.py`)

The test uses the plain-Python runner style of the other UNO tests.

| Case | Checks |
|---|---|
| sections | every agent has `## Responsibility` with the 7 headings, in order, each non-empty |
| returns | every return block (each mode) contains `HANDOFF` and `DELIVERABLES` |
| examples parse | every HANDOFF example line matches `route.py`'s HANDOFF parser; every DELIVERABLES example uses a ledger status and, when not done, a ledger reason code |
| names | members named in HANDOFF examples exist in `team.md`; nobody hands off to Uno |
| tools frozen | each agent's `tools:` line equals the v0.5.26 value, so no new entitlement slips into phase 2 |
| Theta | mentions `User docs`, `.uno/evidence/`, `conditionally-complete`, `no-browser`; no instruction to install anything |
| Gamma | mentions `Data: fake`, `login-needed`, `.uno/evidence/` |
| template | `project-profile.md` has `- User docs:` under `## Preview` |

## 8. Steps

Changes stay uncommitted until you commit them.

1. `tests/test_agents.py`, written first so that it fails on today's agents.
2. Responsibility + return blocks for the 9 simpler agents: Alpha, Beta, Epsilon, Zeta, Eta, Iota, Kappa, Lambda, Mu.
3. Delta, Gamma (with the screenshot rules) and Theta (with the lifecycle).
4. Template + onboard line, smoke line, CHANGELOG/README, version 0.5.27. Full run of every suite and the data check.

I'll show you the diff of each agent after steps 2 and 3, before moving on.

## 9. Verification

- `python3 tests/test_agents.py`: all pass. It fails on v0.5.26 before step 2.
- `test_route.py` 33/33, `test_hooks.py` 219/219, `test_hooks_json.py` 25/25, `test_data_check.py` 8/8.
- The data check finds nothing in the changed files.
- `git diff` touches no hook, no `work/SKILL.md` and no `tools:` line.

## 10. Rollback

Revert the agent files, the template and the onboard line. Nothing reads the new blocks until phase 3.

## 11. Risks

| Risk | Handling |
|---|---|
| Longer agent prompts cost tokens on every call | About 12–18 lines per agent; Theta about 30. The test does not police length, but the diff review does. |
| Members write HANDOFF lines that Uno ignores until phase 3 | Accepted. Uno still reads the whole reply, as today. |
| Members do another member's work instead of handing it off | An explicit rule in every agent; Delta and Lambda reviews catch it. |
| Theta marks user docs `conditionally-complete` until phase 4 | Intended and honest (D2). |

## 12. What the owner approves

1. D1: today's ownership in phase 2; the moves happen in phase 3.
2. D2: Theta's HTML policy now, screenshots and the validator in phase 4.
3. D3 and D4: the evidence folder, and `-` as the id until phase 3.
4. The Responsibility table in §4.1, with any edits.
5. This plan as a whole (steps, test, version 0.5.27).
