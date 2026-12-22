# Model Version on the Dashboard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Show the Claude version each alias last ran on, and flag a member that runs an older version than the others.

**Architecture:** `ModelRow` gains the first and last time it was used. A new pure module in `domain` reads the version from a model name and applies the rule to rows. The Settings and home views only render the result.

**Tech Stack:** Rust, the existing `tools/uno-report` workspace. No new dependency.

**Spec:** `docs/superpowers/specs/2026-12-22-model-version-design.md`

## Global Constraints

- Branch `feat/model-version` from `origin/main`; release number `0.5.58`.
- No version number of a Claude model in non-test code.
- `team-models.json`, `tokens.log`, hooks and the select's `value`s do not change.
- Page text in English and Thai, through `t(en, th)`; an `<option>` holds both languages in one string.
- Every model name written to HTML goes through `esc`.
- Times are compared as strings, as `Project` already does.

## Review Focus

1. A member idle since before the new version came out: no flag (Task 1).
2. The whole team rolled back to the older version: no flag (Task 1).
3. A dated name such as `claude-opus-5-6-20261201`: same version as the undated name (Task 1).
4. Version 5.10 is newer than 5.6: compare numbers, not text (Task 1).
5. A log line with no time: ignored for versions, still counted in tokens (Task 1).

---

### Task 1: Version rules in `domain`

**Files:**
- Create: `tools/uno-report/crates/domain/src/model_version.rs`
- Modify: `tools/uno-report/crates/domain/src/{lib.rs,model_fit.rs,project.rs}`
- Modify: `tools/uno-report/crates/adapters-web/src/views.rs` (`model_rows` only)

**Interfaces — Produces:**
- `ModelRow` gains `pub first: String` and `pub last: String` (`""` = no time known)
- `ModelRow::seen(&mut self, first: &str, last: &str)`: widens the range, ignores `""`
- `#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)] pub struct Version { pub major: u32, pub minor: u32 }`, `Display` = `5.6`
- `pub fn claude_version(model: &str) -> Option<(&str, Version)>`: family and version
- `pub fn last_used(rows: &[ModelRow], family: &str) -> Option<Version>`: latest by time, any member
- `#[derive(Debug, PartialEq)] pub struct Behind { pub family: String, pub used: Version, pub others: Version }`
- `pub fn behind(rows: &[ModelRow], member: &str) -> Option<Behind>`

- [ ] **Step 1: Write the failing tests** in `model_version.rs`. Helper: `row(member, model, first, last) -> ModelRow`; times are `"t01"`, `"t02"`, …

```rust
// claude_version_reads_family_and_numbers
assert_eq!(claude_version("claude-opus-5-6"), Some(("opus", Version { major: 5, minor: 6 })));
assert_eq!(claude_version("claude-opus-5-6-20261201"), claude_version("claude-opus-5-6"));
assert_eq!(claude_version("claude-sonnet-5"), Some(("sonnet", Version { major: 5, minor: 0 })));
assert_eq!(claude_version("claude-sonnet-5-20261201"), claude_version("claude-sonnet-5"));
for bad in ["", "?", "opus", "Elysium", "qwen4:35b-a3b", "claude-3-5-sonnet", "claude-opus-x", "claude-opus-5-6-beta"] {
    assert_eq!(claude_version(bad), None, "{bad}");
}
assert!(Version { major: 5, minor: 10 } > Version { major: 5, minor: 6 });

// last_used_is_latest_by_time_not_highest
let r = [row("Uno", "claude-opus-5-6", "t01", "t05"), row("Mu", "claude-opus-5-5", "t06", "t07")];
assert_eq!(last_used(&r, "opus").unwrap().to_string(), "5.5");
assert_eq!(last_used(&r, "haiku"), None);
assert_eq!(last_used(&[row("Mu", "claude-opus-5-6", "", "")], "opus"), None);

// behind_flags_only_a_member_that_ran_after_others_moved_on
let flagged = [row("Uno", "claude-opus-5-6", "t03", "t04"), row("Mu", "claude-opus-5-5", "t01", "t05")];
let b = behind(&flagged, "Mu").unwrap();
assert_eq!((b.family.as_str(), b.used.to_string(), b.others.to_string()), ("opus", "5.5".into(), "5.6".into()));
let idle = [row("Uno", "claude-opus-5-6", "t03", "t09"), row("Mu", "claude-opus-5-5", "t01", "t02")];
assert_eq!(behind(&idle, "Mu"), None);
let rolled_back = [row("Uno", "claude-opus-5-6", "t01", "t02"), row("Uno", "claude-opus-5-5", "t03", "t04"),
                   row("Mu", "claude-opus-5-5", "t05", "t06")];
assert_eq!(behind(&rolled_back, "Mu"), None);
let moved = [row("Uno", "claude-opus-5-6", "t03", "t04"), row("Mu", "claude-opus-5-5", "t01", "t05"),
             row("Mu", "claude-opus-5-6", "t06", "t07")];
assert_eq!(behind(&moved, "Mu"), None);
let other_family = [row("Uno", "claude-opus-5-6", "t01", "t04"), row("Mu", "claude-sonnet-5-5", "t02", "t05")];
assert_eq!(behind(&other_family, "Mu"), None);
let local = [row("Uno", "claude-opus-5-6", "t01", "t04"), row("Mu", "Elysium", "t02", "t05")];
assert_eq!(behind(&local, "Mu"), None);
```

In `project.rs`, test `models_keep_first_and_last_use`: two `core:developer` stops on one model at `2026-01-02T03:00:00+00:00` and `2026-01-03T03:00:00+00:00`, logged newest first, plus one with an empty time. Assert one row, `stops == 3`, and `first`/`last` equal to those two times.

- [ ] **Step 2: Run** `cd tools/uno-report && cargo test -p domain` — expected: compile error, `claude_version` not found.
- [ ] **Step 3: Implement `claude_version` and `Version`.** The name must be `claude-<letters>-<major>[-<minor>][-<8 digits>]`; `major` and `minor` have 1 or 2 digits; anything else is `None`.
- [ ] **Step 4: Implement `last_used` and `behind`** as in the spec's rule. "First used W" is the smallest `first` over the other members' rows with version W, compared with `<` to the member's `last`. The member's own latest row (any model, by `last`) decides the family; if it is not a Claude name, return `None`. Rows with an empty `last` are skipped.
- [ ] **Step 5: Fill the times.** Add a private `time: String` to `TokenStop`, set where the stop is pushed; `judge_models` calls `row.seen(&s.time, &s.time)`; `views::model_rows` calls `r.seen(&m.first, &m.last)` when it merges projects.
- [ ] **Step 6: Run** `cargo test --workspace` — expected: all pass.
- [ ] **Step 7: Commit** `feat(dashboard): read model versions and tell who runs an older one`

### Task 2: Settings → Team

**Files:** Modify `tools/uno-report/crates/adapters-web/src/settings_view.rs`; test in the same file's `tests` module (create it if absent).

**Interfaces — Consumes:** `domain::{last_used, behind}`, `views::model_rows`.

- [ ] **Step 1: Write the failing tests**, building projects as `model_project` does in `views.rs` (rows need different times).
  - `alias_options_show_the_version_last_used`: Uno last on `claude-opus-5-6` → the table contains `<option value="opus">Opus (ล่าสุดที่ใช้ / last used: 5.6)</option>` and the plain `<option value="haiku">Haiku</option>`; the fallback select shows the Opus version too.
  - `team_table_flags_an_older_version`: Uno on 5.6 first, then Mu pinned `opus` on 5.5 → Mu's row contains `Older version (5.5, others on 5.6)` and `รุ่นเก่า (5.5 คนอื่นใช้ 5.6)`, and not `>Match<`.
  - `mismatch_wins_over_older_version`: same, but Mu is expected on `sonnet` → `Mismatch (1×)` and no `Older version`.
- [ ] **Step 2: Run** `cargo test -p adapters-web` — expected: the three new tests fail.
- [ ] **Step 3: Implement.** `fn alias_label(value: &str, label: &str, rows: &[domain::ModelRow]) -> String` adds the suffix for `opus`, `sonnet`, `haiku` when `last_used` is `Some`. Pass `rows` through `member_options`, `team_select` and `fallback_field`. Pill order: not used, mismatch, older version, unknown, match. The older-version pill uses class ` s-blocked`, the same as a mismatch.
- [ ] **Step 4: Extend the section's help text:** "Older version = others already use a newer version of the same model." / "รุ่นเก่า = คนอื่นใช้โมเดลเดียวกันในรุ่นที่ใหม่กว่าแล้ว"
- [ ] **Step 5: Run** `cargo test --workspace` — expected: all pass.
- [ ] **Step 6: Commit** `feat(settings): show the model version last used and flag an older one`

### Task 3: Home warning, docs and release

**Files:** Modify `adapters-web/src/home.rs`; `tools/uno-report/ARCHITECTURE.md`; new copies of both manuals in `Claude outputs/model-version/` (`manual.md`, `manual.th.md`; start from the owner's live files in `~/UNO/data/`, add two lines to the Dashboard topic); `CHANGELOG.md`; version in `plugins/core/.claude-plugin/plugin.json`, `tools/uno-report/Cargo.toml`, `Cargo.lock`.

- [ ] **Step 1: Write the failing test** `home_warns_about_an_older_version`: a project where Uno moved to `claude-opus-5-6` before Mu ran on `claude-opus-5-5` (expected `opus`) → the home view contains `Mu runs an older Opus (5.5, others on 5.6)` and `Mu ใช้ Opus รุ่นเก่า (5.5 คนอื่นใช้ 5.6)`. A project with everyone on 5.6 contains neither. When Mu also has a mismatch, only the existing mismatch item shows.
- [ ] **Step 2: Run** `cargo test -p adapters-web home_warns` — expected: FAIL.
- [ ] **Step 3: Implement** next to the existing mismatch loop, kind `AttnKind::Model`, over UNO's members except Uno (the `MEMBERS` list `team_table` uses), with `behind(&p.models, name)`.
- [ ] **Step 4: Docs and version 0.5.58.** The CHANGELOG entry's "After updating" says: copy both manuals from `Claude outputs/model-version/` to `~/UNO/data/`, run `cargo install --path ~/UNO/uno/tools/uno-report --force`, restart `uno-report --serve`.
- [ ] **Step 5: Verify:** `cargo test --workspace` and `cargo clippy --workspace -- -D warnings` pass. Then open Settings → Team and check the menu, one row and both languages on screen.
- [ ] **Step 6: Commit** `chore(release): v0.5.58 model versions on the dashboard`, push, open a draft PR. The owner merges.

## Rollback

Revert the PR and reinstall the previous `uno-report`. No saved file changes format.
