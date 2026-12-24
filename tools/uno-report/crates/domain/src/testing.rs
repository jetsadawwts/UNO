//! What was tested in a task and how it went (v0.5.60), from the files UNO writes in `evidence/<task>/` and the
//! task's plan. The screen result comes from `screen.json` only, never from a report. C4 is not judged again here.
use crate::clip;

/// A longer scenario text is cut here.
pub const CASE_TEXT: usize = 160;

#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub enum Word {
    Pass,
    Fail,
    NotDone,
    /// `CODE: NOT RUN`: the plan asked for no code tests.
    NotRun,
    #[default]
    NoResult,
}

#[derive(Clone, Debug, Default, PartialEq)]
pub enum Screen {
    Pass,
    /// Failed, then passed with no change to the code or the steps.
    Flaky,
    Fail,
    /// The scripts could not run or did not finish; the reason code.
    NotDone(String),
    /// The plan says `On screen: none — <reason>`.
    NotNeeded(String),
    #[default]
    NoResult,
}

/// One flow of `## Screen steps`, or the smoke check.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Flow {
    pub name: String,
    pub scenarios: Vec<String>,
    pub result: Word,
    pub failed_step: Option<u32>,
    pub why: String,
}

/// One row of the plan's `## Scenarios`.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Case {
    pub id: String,
    pub text: String,
    pub by_hand: bool,
    pub result: Word,
}

#[derive(Clone, Debug, Default, PartialEq)]
pub struct TestResult {
    pub task: String,
    pub time: String,
    pub commit: String,
    /// `CODE:` of the verify report with what follows the word; None when there is no such line.
    pub code: Option<(Word, String)>,
    pub screen: Screen,
    pub flows: Vec<Flow>,
    pub cases: Vec<Case>,
    /// Picture names in `evidence/<task>/raw/`.
    pub shots: Vec<String>,
}

impl TestResult {
    pub fn failed(&self) -> bool {
        self.screen == Screen::Fail || self.code.as_ref().is_some_and(|(w, _)| *w == Word::Fail) || self.cases.iter().any(|c| c.result == Word::Fail)
    }

    /// Ids of the scenarios only the owner can check and has not answered for this commit.
    pub fn waiting(&self) -> Vec<&str> {
        self.cases.iter().filter(|c| c.by_hand && !matches!(c.result, Word::Pass | Word::Fail)).map(|c| c.id.as_str()).collect()
    }

    pub fn flows_passed(&self) -> usize {
        self.flows.iter().filter(|f| f.result == Word::Pass).count()
    }
}

/// One part of `screen.json` (`steps` or `smoke`), as read.
#[derive(Clone, Debug, Default)]
pub struct Part {
    pub commit: String,
    pub time: String,
    pub result: String,
    pub reason: String,
    pub failed_before: bool,
    pub flows: Vec<Flow>,
}

/// The files of one task, as text. A file that is missing, too large or not text is None.
#[derive(Clone, Debug, Default)]
pub struct Sources {
    pub task: String,
    pub plan: Option<String>,
    pub verify: Option<String>,
    pub hand: Option<String>,
    pub steps: Option<Part>,
    pub smoke: Option<Part>,
    /// When the report was written, for a task without `screen.json`.
    pub written: String,
    pub shots: Vec<String>,
}

/// The value of `<name>: …` lines and `<id>: …` lines in a report; the last one for a name counts.
fn said<'a>(text: &'a str, name: &str) -> Option<&'a str> {
    text.lines().rev().find_map(|l| {
        let l = l.trim_start_matches([' ', '\t', '*', '`', '-']);
        l.strip_prefix(name)?.trim_start_matches(['*', '`']).strip_prefix(':').map(str::trim)
    })
}

/// The one plain word a line starts with, and the rest. `PASS | FAIL` and `PASSED` are no result (same as `route.py`).
fn word(value: &str) -> (Word, String) {
    let v = value.trim_start_matches(['*', '`']);
    for (w, k) in [("PASS", Word::Pass), ("FAIL", Word::Fail), ("NOT DONE", Word::NotDone), ("NOT RUN", Word::NotRun)] {
        if let Some(rest) = v.strip_prefix(w) {
            let rest = rest.trim_start_matches(['*', '`']).trim_start();
            if rest.is_empty() || rest.starts_with(['—', '–', '(', '-']) {
                return (k, clip(rest.trim_start_matches(['—', '–', '-', ' ']), 120));
            }
        }
    }
    (Word::NoResult, String::new())
}

fn commit_of(text: &str) -> &str {
    said(text, "COMMIT").map(|c| c.trim_start_matches(['*', '`'])).map(|c| c.split(|ch: char| !ch.is_ascii_hexdigit()).next().unwrap_or(""))
        .filter(|c| c.len() >= 7).unwrap_or("")
}

/// Two spellings of one commit; an unknown one matches nothing.
fn same_commit(a: &str, b: &str) -> bool {
    !a.is_empty() && !b.is_empty() && (a.starts_with(b) || b.starts_with(a))
}

/// Lines of `## <title>`.
fn section<'a>(plan: &'a str, title: &str) -> Vec<&'a str> {
    let mut inside = false;
    let mut out = Vec::new();
    for l in plan.lines() {
        if let Some(h) = l.strip_prefix("## ") {
            inside = h.trim().to_lowercase().starts_with(title);
        } else if inside {
            out.push(l);
        }
    }
    out
}

/// Cells of a table row; `\|` is a character of the cell.
fn cells(line: &str) -> Vec<String> {
    let line = line.trim().trim_start_matches('|');
    let line = line.strip_suffix('|').filter(|l| !l.ends_with('\\')).unwrap_or(line);
    line.replace("\\|", "\u{0}").split('|').map(|c| c.trim().replace('\u{0}', "|")).collect()
}

fn is_id(s: &str) -> bool {
    s.len() > 1 && s.len() < 5 && s.starts_with(['U', 'S']) && s[1..].bytes().all(|b| b.is_ascii_digit())
}

fn plan_cases(plan: &str) -> Vec<Case> {
    section(plan, "scenarios").into_iter().filter(|l| l.trim_start().starts_with('|')).map(cells)
        .filter(|c| c.len() >= 6 && is_id(&c[0]))
        .map(|c| {
            let text = if c[0].starts_with('U') { format!("{} — {}", c[1], c[2]) } else { c[3].clone() }; // what must hold: "passed" then reads right
            Case { id: c[0].clone(), text: clip(&text, CASE_TEXT), by_hand: c[5].to_lowercase().starts_with("hand"), result: Word::NoResult }
        })
        .collect()
}

/// `- On screen: <level> — <reason>` of the plan.
fn plan_level(plan: &str) -> Option<(String, String)> {
    let v = section(plan, "verification").into_iter().find_map(|l| l.trim_start().strip_prefix("- On screen:"))?;
    let v = v.split("<!--").next().unwrap_or("");
    let (level, reason) = v.split_once('—').unwrap_or((v, ""));
    Some((level.trim().to_lowercase(), clip(reason.trim(), 120)))
}

fn judge(level: Option<&(String, String)>, steps: Option<&Part>, smoke: Option<&Part>, flows: &[Flow]) -> Screen {
    let name = level.map(|(l, _)| l.as_str()).unwrap_or("");
    if name == "none" {
        return Screen::NotNeeded(level.map(|(_, r)| r.clone()).unwrap_or_default());
    }
    let steps = steps.filter(|_| name != "smoke");
    let parts: Vec<&Part> = steps.into_iter().chain(smoke).collect();
    if flows.iter().any(|f| f.result == Word::Fail) || parts.iter().any(|p| p.result == "fail") {
        return Screen::Fail;
    }
    if name == "by-hand" && parts.is_empty() {
        return Screen::NotDone("by-hand".into());
    }
    if parts.is_empty() {
        return Screen::NoResult;
    }
    if name == "steps" && steps.is_none() {
        return Screen::NotDone("steps-not-run".into());
    }
    if let Some(p) = parts.iter().find(|p| p.result != "pass") {
        return Screen::NotDone(if p.reason.is_empty() { "other".into() } else { p.reason.clone() });
    }
    if flows.iter().any(|f| f.result != Word::Pass) {
        return Screen::NotDone("not-every-flow".into());
    }
    if parts.iter().any(|p| p.failed_before) { Screen::Flaky } else { Screen::Pass }
}

/// None when the task has no test files at all.
pub fn test_result(s: Sources) -> Option<TestResult> {
    if s.verify.is_none() && s.hand.is_none() && s.steps.is_none() && s.smoke.is_none() {
        return None;
    }
    let plan = s.plan.unwrap_or_default();
    let level = plan_level(&plan);
    let ran = s.steps.as_ref().or(s.smoke.as_ref());
    let verify = s.verify.unwrap_or_default();
    let report = commit_of(&verify).to_string();
    let commit = ran.map(|p| p.commit.clone()).filter(|c| !c.is_empty()).unwrap_or_else(|| report.clone());
    let time = ran.map(|p| p.time.clone()).filter(|t| !t.is_empty()).unwrap_or(s.written);
    // a report about another commit than the screen run says nothing about this one
    let current = report.is_empty() && ran.is_none() || commit.is_empty() || same_commit(&report, &commit);
    let mut flows: Vec<Flow> = s.steps.as_ref().map(|p| p.flows.clone()).unwrap_or_default();
    if let Some(p) = s.smoke.as_ref().filter(|p| flows.is_empty() || p.result == "fail") {
        let result = match p.result.as_str() { "pass" => Word::Pass, "fail" => Word::Fail, _ => Word::NotDone };
        flows.push(Flow { name: "smoke".into(), result, ..Default::default() });
    }
    let hand = s.hand.unwrap_or_default();
    let answered = same_commit(commit_of(&hand), &commit);
    let mut cases = plan_cases(&plan);
    for c in &mut cases {
        let text = if c.by_hand { answered.then_some(hand.as_str()) } else { current.then_some(verify.as_str()) };
        c.result = text.and_then(|t| said(t, &c.id)).map(|v| word(v).0).unwrap_or_default();
    }
    Some(TestResult {
        screen: judge(level.as_ref(), s.steps.as_ref(), s.smoke.as_ref(), &flows),
        code: if current { said(&verify, "CODE").map(word) } else { None },
        task: s.task, time, commit, flows, cases, shots: s.shots,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    const PLAN: &str = "# Plan T7\n## Scenarios\n### User side\n| # | Who | What | See | Source | Tested by |\n|---|---|---|---|---|---|\n\
        | U1 | staff | opens B at once | only B | assumed | screen |\n| U2 | staff | prints \\| saves | paper | owner | hand — a printer |\n\
        ### System side\n| # | Where | What can go wrong | Must hold | Can cause | Tested by |\n|---|---|---|---|---|---|\n| S1 | a.ts:1 | hn is empty | no call | — | code |\n\
        ## Verification\n- On screen: steps   <!-- one of the four -->\n";

    fn flow(name: &str, result: Word) -> Flow {
        Flow { name: name.into(), scenarios: vec!["U1".into()], result, ..Default::default() }
    }
    fn part(result: &str, flows: Vec<Flow>) -> Option<Part> {
        Some(Part { commit: "0123456789abcdef".into(), time: "2026-01-02T03:04:05Z".into(), result: result.into(), flows, ..Default::default() })
    }
    fn src() -> Sources {
        Sources { task: "T7".into(), plan: Some(PLAN.into()), steps: part("pass", vec![flow("a", Word::Pass)]), smoke: part("pass", vec![]),
                  verify: Some("COMMIT: 0123456\nCODE: PASS — 9 passed\nSCREEN: PASS\n- **U1**: PASS — a\n- `S1`: FAIL (x)\n".into()), ..Default::default() }
    }

    #[test]
    fn a_full_report() {
        let r = test_result(src()).unwrap();
        assert_eq!((r.screen.clone(), r.code.clone(), r.commit.as_str(), r.time.as_str()),
                   (Screen::Pass, Some((Word::Pass, "9 passed".into())), "0123456789abcdef", "2026-01-02T03:04:05Z"));
        assert_eq!(r.cases.iter().map(|c| (c.id.as_str(), c.text.as_str(), c.by_hand, c.result)).collect::<Vec<_>>(),
                   [("U1", "staff — opens B at once", false, Word::Pass), ("U2", "staff — prints | saves", true, Word::NoResult), ("S1", "no call", false, Word::Fail)]);
        assert!(r.failed(), "a failed case fails the task");
        assert_eq!(r.waiting(), ["U2"]);
    }

    #[test]
    fn screen_json_pass_with_a_failed_flow_is_fail() {
        let r = test_result(Sources { steps: part("pass", vec![flow("a", Word::Pass), flow("b", Word::Fail)]), ..src() }).unwrap();
        assert_eq!((r.screen.clone(), r.flows_passed(), r.flows.len()), (Screen::Fail, 1, 2));
        assert_eq!(test_result(Sources { smoke: part("fail", vec![]), ..src() }).unwrap().screen, Screen::Fail);
    }

    #[test]
    fn failed_before_is_flaky() {
        let mut s = src();
        s.steps.as_mut().unwrap().failed_before = true;
        assert_eq!(test_result(s).unwrap().screen, Screen::Flaky);
    }

    #[test]
    fn a_report_saying_screen_pass_without_screen_json_is_no_result() {
        let r = test_result(Sources { steps: None, smoke: None, written: "w".into(), ..src() }).unwrap();
        assert_eq!((r.screen, r.commit.as_str(), r.time.as_str()), (Screen::NoResult, "0123456", "w"));
    }

    #[test]
    fn the_plans_level_decides_what_is_missing() {
        let plan = |l: &str| Some(PLAN.replace("- On screen: steps", &format!("- On screen: {l}")));
        let none = |l: &str| test_result(Sources { plan: plan(l), steps: None, smoke: None, ..src() }).unwrap().screen;
        assert_eq!(none("none — API only"), Screen::NotNeeded("API only".into()));
        assert_eq!(none("by-hand — iOS"), Screen::NotDone("by-hand".into()));
        assert_eq!(test_result(Sources { steps: None, ..src() }).unwrap().screen, Screen::NotDone("steps-not-run".into()));
        let r = test_result(Sources { plan: plan("smoke"), steps: None, ..src() }).unwrap();
        assert_eq!((r.screen, r.flows[0].name.as_str()), (Screen::Pass, "smoke"));
        let mut s = src();
        s.steps = part("not-done", vec![flow("a", Word::NotDone)]);
        s.steps.as_mut().unwrap().reason = "login-needed".into();
        assert_eq!(test_result(s).unwrap().screen, Screen::NotDone("login-needed".into()));
    }

    #[test]
    fn hand_answers_count_for_their_commit_only() {
        let hand = |c: &str| test_result(Sources { hand: Some(format!("COMMIT: {c}\nU2: PASS — owner, 2026-01-02\n")), ..src() }).unwrap();
        assert!(hand("0123456").waiting().is_empty());
        assert_eq!(hand("fffffff").waiting(), ["U2"]);
    }

    #[test]
    fn a_report_about_another_commit_says_nothing() {
        let r = test_result(Sources { verify: Some("COMMIT: fffffff\nCODE: PASS — 9 passed\nU1: PASS\n".into()), ..src() }).unwrap();
        assert_eq!((r.code, r.cases[0].result), (None, Word::NoResult));
    }

    #[test]
    fn only_a_plain_word_counts() {
        for (v, w) in [("PASS | FAIL", Word::NoResult), ("PASSED", Word::NoResult), ("**PASS**", Word::Pass), ("NOT DONE — x", Word::NotDone), ("NOT RUN — no code", Word::NotRun), ("", Word::NoResult)] {
            assert_eq!(word(v).0, w, "{v}");
        }
    }

    #[test]
    fn old_reports_and_empty_tasks() {
        let r = test_result(Sources { task: "T1".into(), verify: Some("VERIFY: PASS — 14/14\n".into()), written: "w".into(), ..Default::default() }).unwrap();
        assert_eq!((r.code.clone(), r.screen.clone(), r.failed(), r.waiting().len()), (None, Screen::NoResult, false, 0));
        assert!(test_result(Sources { task: "T1".into(), plan: Some(PLAN.into()), ..Default::default() }).is_none());
    }
}
