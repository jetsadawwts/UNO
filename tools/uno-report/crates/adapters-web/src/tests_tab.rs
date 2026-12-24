//! The project page's Tests tab (v0.5.60): what was tested in each task, on screen and in code, and what waits for the owner.
use domain::{is_open, Case, Flow, Project, Screen, TestResult, Word};

use crate::home::{Attn, AttnKind};
use crate::*;

/// How many tasks show before the rest fold away.
const SHOWN: usize = 20;

const OK: &str = "r-ok";
const BAD: &str = "r-bad";
const WARN: &str = "r-warn";
const NONE: &str = "r-none";

/// Words and colour class of a screen result.
fn screen_words(r: &TestResult) -> (String, String, &'static str) {
    let (n, all) = (r.flows_passed(), r.flows.len());
    let count = |en: &str, th: &str| if all == 0 { (en.to_string(), th.to_string()) } else { (format!("{en} {n}/{all}"), format!("{th} {n}/{all}")) };
    match &r.screen {
        Screen::Pass => { let (e, t) = count("Pass", "ผ่าน"); (e, t, OK) }
        Screen::Flaky => { let (e, t) = count("Pass, not steady", "ผ่าน ไม่นิ่ง"); (e, t, WARN) }
        Screen::Fail => { let (e, t) = count("Failed · passed", "ตก · ผ่าน"); if all == 0 { ("Failed".into(), "ตก".into(), BAD) } else { (e, t, BAD) } }
        Screen::NotDone(_) => ("Could not test".into(), "เทสไม่ได้".into(), WARN),
        Screen::NotNeeded(_) => ("Not needed".into(), "ไม่ต้องเทส".into(), NONE),
        Screen::NoResult => ("No screen result".into(), "ไม่มีผลหน้าจอ".into(), WARN),
    }
}

/// Why there is no plain result, for the line under the words.
fn screen_note(s: &Screen) -> Option<(String, String)> {
    match s {
        Screen::NotDone(code) => Some(match code.as_str() {
            "by-hand" => ("you test the screens by hand".into(), "หน้าจองานนี้คุณเทสเอง".into()),
            "steps-not-run" => ("the plan's steps were never run".into(), "ยังไม่ได้รันขั้นตอนในแผน".into()),
            "smoke-not-run" => ("the main pages were never checked (smoke)".into(), "ยังไม่ได้เช็กหน้าหลัก (smoke)".into()),
            "two-commits" => ("the steps and the smoke check ran on different commits".into(), "ขั้นตอนกับ smoke รันคนละ commit".into()),
            "not-every-flow" => ("not every flow was run".into(), "ยังรันไม่ครบทุก flow".into()),
            "interact-not-allowed" => ("clicking is not allowed in the profile".into(), "profile ยังไม่เปิดให้คลิก".into()),
            "plan-not-approved" => ("the plan is not approved".into(), "แผนยังไม่อนุมัติ".into()),
            c => reason_names(c),
        }),
        Screen::NotNeeded(why) if !why.is_empty() => Some((why.clone(), why.clone())),
        _ => None,
    }
}

fn word_tag(w: Word) -> String {
    let (en, th, c) = match w {
        Word::Pass => ("Pass", "ผ่าน", OK),
        Word::Fail => ("Failed", "ตก", BAD),
        Word::NotDone => ("Not done", "ยังไม่ได้เทส", WARN),
        Word::NotRun => ("Not run", "ไม่ได้รัน", NONE),
        Word::FlowFailed => ("Screen flow failed", "flow หน้าจอไม่ผ่าน", WARN),
        Word::NoResult => ("No result", "ไม่มีผล", NONE),
    };
    format!("<span class=\"tag {c}\">{}</span>", t(en, th))
}

fn case_row(c: &Case) -> String {
    let tag = if c.by_hand && !matches!(c.result, Word::Pass | Word::Fail) {
        format!("<span class=\"tag {WARN}\">{}</span>", t("Your check", "รอคุณกดเอง"))
    } else {
        word_tag(c.result)
    };
    format!("<li>{tag}<span><b>{}</b> {}</span></li>", esc(&c.id), esc(&short(&c.text, 400)))
}

fn flow_row(f: &Flow) -> String {
    let mut note = String::new();
    if let Some(n) = f.failed_step {
        note = format!("<small>{}: {}</small>", t(&format!("step {n}"), &format!("ขั้น {n}")), esc(&f.why));
    } else if !f.why.is_empty() {
        note = format!("<small>{}</small>", esc(&f.why));
    }
    let ids = if f.scenarios.is_empty() { String::new() } else { format!(" ({})", esc(&f.scenarios.join(", "))) };
    format!("<li>{}<span><code>{}</code>{ids}{note}</span></li>", word_tag(f.result), esc(&f.name))
}

/// Buttons work on the live page only; the saved file says how many pictures there are.
fn shots(p: &Project, r: &TestResult) -> String {
    if r.shots.is_empty() {
        return String::new();
    }
    let n = r.shots.len();
    let noun = if n == 1 { "image" } else { "images" };
    format!("<p class=\"shots\"><button class=\"shot-live\" data-shots=\"{}/{}\" data-names=\"{}\">{}</button><small class=\"shot-file\">{}</small></p>",
            esc(&p.name), esc(&r.task), esc(&r.shots.join(",")), t(&format!("View {n} {noun}"), &format!("ดูภาพ {n} ภาพ")),
            t(&format!("{n} {noun} (open with --serve)"), &format!("{n} ภาพ (เปิดดูได้ตอนรัน --serve)")))
}

/// The saved file leaves this machine: the picture buttons and their names are taken out of it.
pub(crate) fn without_shot_names(mut page: String) -> String {
    const HEAD: &str = "<button class=\"shot-live\"";
    const END: &str = "</button>";
    while let Some(i) = page.find(HEAD) {
        let Some(n) = page[i..].find(END) else { break };
        page.replace_range(i..i + n + END.len(), "");
    }
    page
}

fn task_row(p: &Project, r: &TestResult) -> String {
    let title = p.tasks.iter().find(|x| x.id == r.task).map(|x| short(&x.title, 120)).unwrap_or_default();
    let (en, th, class) = screen_words(r);
    let code = match &r.code {
        Some((w, _)) => word_tag(*w),
        None => word_tag(Word::NoResult),
    };
    let waiting = r.waiting();
    let wait = if waiting.is_empty() { String::new() } else {
        format!("<small class=\"wait\">{}</small>", t(&format!("Your check: {}", waiting.join(", ")), &format!("รอคุณกดเอง: {}", waiting.join(", "))))
    };
    let when = match r.time.get(..16) {
        Some(x) => format!("<span class=\"ago\" data-time=\"{}\" title=\"{} UTC\">{} UTC</span>", esc(&r.time), esc(&x.replace('T', " ")), esc(&x.replace('T', " "))),
        None => String::new(),
    };
    let commit = r.commit.get(..7).map(|c| format!(" · <code>{}</code>", esc(c))).unwrap_or_default();
    let mut out = format!("<details class=\"trow\" data-k=\"t-{}-{}\"><summary><b>{}</b><span class=\"tr-t\">{}<small>{when}{commit}</small>{wait}</span>\
                           <span class=\"tr-r\"><small>{}</small>{code}</span><span class=\"tr-r\"><small>{}</small><span class=\"tag {class}\">{}</span></span></summary><div class=\"tr-b\">",
                          esc(&p.name), esc(&r.task), esc(&r.task), esc(&title), t("Code", "โค้ด"), t("Screen", "หน้าจอ"), t(&en, &th));
    if let Some((en, th)) = screen_note(&r.screen) {
        out += &format!("<p class=\"muted\">{}: {}</p>", t("Screen", "หน้าจอ"), t(&en, &th));
    }
    if !r.code_commit.is_empty() && r.code.is_some() {
        let c = esc(r.code_commit.get(..7).unwrap_or(""));
        out += &format!("<p class=\"muted\">{} <code>{c}</code></p>", t("The code failed on another commit:", "เทสโค้ดตกที่อีก commit:"));
    }
    if let Some((_, detail)) = r.code.as_ref().filter(|(_, d)| !d.is_empty()) {
        out += &format!("<p class=\"muted\">{}: {}</p>", t("Code", "โค้ด"), esc(detail));
    }
    for (en, th, rows) in [("Scenarios", "เคส", r.cases.iter().map(case_row).collect::<String>()), ("Screen flows", "ขั้นตอนบนหน้าจอ", r.flows.iter().map(flow_row).collect())] {
        if !rows.is_empty() {
            out += &format!("<h3>{}</h3><ul class=\"cases\">{rows}</ul>", t(en, th));
        }
    }
    if r.cases.is_empty() && r.flows.is_empty() {
        out += &format!("<p class=\"muted\">{}</p>", t("No case-by-case results (a task from before v0.5.59)", "ไม่มีผลรายเคส (งานก่อน v0.5.59)"));
    }
    out + &shots(p, r) + "</div></details>"
}

/// The three numbers: every task with results counts once, or not at all when its screens need no test. "Passed" needs
/// both the code and the screens; whatever did not fail and is not a full pass is incomplete.
fn counts(rs: &[TestResult]) -> [usize; 4] {
    let mut n = [0; 4];
    for r in rs {
        n[match r.screen {
            _ if r.failed() => 1,
            _ if r.passed() => 0,
            Screen::NotNeeded(_) => 3,
            _ => 2,
        }] += 1;
    }
    n
}

pub(crate) fn tests_tab(p: &Project, i: usize) -> String {
    if p.tests.is_empty() {
        return format!("<section class=\"card\"><h2>{}</h2><p class=\"muted\">{}</p></section>", t("Test results", "ผลเทส"),
                       t("No test results yet. They appear when Delta verifies a task.", "ยังไม่มีผลเทส จะขึ้นเมื่อ Delta ตรวจงาน"));
    }
    let [ok, bad, none, skip] = counts(&p.tests);
    let mut out = String::from("<div class=\"tnums\">");
    for (n, en, th, c) in [(ok, "Passed", "ผ่าน", "n-ok"), (bad, "Failed", "ตก", "n-bad"), (none, "Incomplete", "ผลยังไม่ครบ", "n-warn")] {
        out += &format!("<div class=\"kpi {c}\"><b>{n}</b>{}</div>", t(en, th));
    }
    out += "</div>";
    if skip > 0 {
        out += &format!("<p class=\"muted tskip\">{}</p>", t(&format!("{skip} more need no screen test"), &format!("อีก {skip} งานไม่ต้องเทสหน้าจอ")));
    }
    let rows: Vec<String> = p.tests.iter().map(|r| task_row(p, r)).collect();
    out += &format!("<section class=\"card tlist\"><h2>{}</h2>{}", t("Tasks, newest first", "งาน ใหม่สุดก่อน"), rows[..rows.len().min(SHOWN)].concat());
    if rows.len() > SHOWN {
        let n = rows.len() - SHOWN;
        out += &format!("<details class=\"more\" data-k=\"tests-p{i}\"><summary>{}</summary>{}</details>", t(&format!("and {n} more"), &format!("อีก {n} งาน")), rows[SHOWN..].concat());
    }
    out + "</section>"
}

/// Makes one home item: kind, task, English and Thai text.
type NewItem<'a> = dyn Fn(AttnKind, Option<&str>, String, String) -> Attn + 'a;

/// Failed tests and unanswered hand checks of tasks that are not closed.
pub(crate) fn test_items(p: &Project, item: &NewItem<'_>) -> Vec<Attn> {
    let mut out = Vec::new();
    for r in p.tests.iter().filter(|r| p.tasks.iter().any(|x| x.id == r.task && is_open(x))) {
        let id = Some(r.task.as_str());
        if r.failed() {
            let bad = r.flows.iter().filter(|f| f.result == Word::Fail).count();
            let (en, th) = if bad > 0 {
                (format!("{}: {bad} of {} screen flows failed", r.task, r.flows.len()), format!("{}: เทสหน้าจอตก {bad} จาก {} flow", r.task, r.flows.len()))
            } else if r.code.as_ref().is_some_and(|(w, _)| *w == Word::Fail) {
                (format!("{}: the code tests failed", r.task), format!("{}: เทสโค้ดตก", r.task))
            } else {
                (format!("{}: a test failed", r.task), format!("{}: มีเคสตก", r.task))
            };
            out.push(item(AttnKind::Test, id, en, th));
        }
        let w = r.waiting().join(", ");
        if !w.is_empty() {
            out.push(item(AttnKind::Hand, id, format!("{} waits for your check: {w}", r.task), format!("{} รอคุณกดเอง: {w}", r.task)));
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::home::{attention_at, tests::task};
    use crate::project_page::project_page;

    fn flow(name: &str, result: Word, step: Option<u32>) -> Flow {
        Flow { name: name.into(), scenarios: vec!["U1".into()], result, failed_step: step, why: if step.is_some() { "the text is on the page".into() } else { String::new() } }
    }
    fn res(id: &str, screen: Screen, flows: Vec<Flow>) -> TestResult {
        TestResult { task: id.into(), time: "2026-01-02T03:04:05Z".into(), commit: "0123456789".into(), code: Some((Word::Pass, "9 passed".into())), screen, flows, ..Default::default() }
    }
    fn hand(id: &str) -> Case {
        Case { id: id.into(), text: "staff — prints".into(), by_hand: true, ..Default::default() }
    }
    fn sample() -> Project {
        let mut p = Project { name: "x".into(), tasks: vec![task("T64", "in-review", ""), task("T61", "blocked", ""), task("T63", "done", ""), task("T62", "done", "")], ..Default::default() };
        p.tests = vec![
            TestResult { shots: vec!["a-1280.png".into(), "b-1280.png".into()], ..res("T64", Screen::Fail, vec![flow("a", Word::Pass, None), flow("b", Word::Fail, Some(27)), flow("c", Word::Fail, Some(27))]) },
            TestResult { cases: vec![hand("U6")], ..res("T61", Screen::NotDone("login-needed".into()), vec![]) },
            res("T63", Screen::Pass, vec![flow("a", Word::Pass, None)]),
            TestResult { code: None, ..res("T62", Screen::NoResult, vec![]) },
        ];
        p.finish();
        p
    }

    #[test]
    fn tab_sits_between_tasks_and_stats() {
        let h = project_page(&sample(), 0, true);
        let at = |s: &str| h.find(s).unwrap_or_else(|| panic!("missing {s}"));
        assert!(at("data-t=\"work\"") < at("data-t=\"tests\"") && at("data-t=\"tests\"") < at("data-t=\"stats\""));
        assert!(h.contains("role=\"tab\" data-t=\"tests\" aria-selected=\"false\" tabindex=\"-1\"") && h.contains("role=\"tabpanel\" data-tp=\"tests\""));
    }

    #[test]
    fn three_numbers_count_tasks() {
        let mut p = sample();
        p.tests.push(res("T1", Screen::NotNeeded("API only".into()), vec![]));
        p.tests.push(res("T2", Screen::Flaky, vec![]));
        p.tests.push(TestResult { code: None, ..res("T4", Screen::Pass, vec![]) });
        assert_eq!(counts(&p.tests), [2, 1, 3, 1], "a passed screen without a code result is incomplete");
        let h = tests_tab(&p, 0);
        assert!(h.contains("n-ok\"><b>2</b>") && h.contains("n-bad\"><b>1</b>") && h.contains("n-warn\"><b>3</b>") && h.contains("1 more need no screen test"));
        p.tests = vec![TestResult { code: Some((Word::Fail, String::new())), ..res("T3", Screen::Pass, vec![]) }];
        assert_eq!(counts(&p.tests), [0, 1, 0, 0], "a passed screen does not hide failed code");
    }

    #[test]
    fn each_state_has_its_words() {
        for (s, en, th) in [(Screen::Pass, "Pass 1/1", "ผ่าน 1/1"), (Screen::Flaky, "Pass, not steady 1/1", "ผ่าน ไม่นิ่ง 1/1"), (Screen::NotDone("x".into()), "Could not test", "เทสไม่ได้"),
                            (Screen::NotNeeded("y".into()), "Not needed", "ไม่ต้องเทส"), (Screen::NoResult, "No screen result", "ไม่มีผลหน้าจอ")] {
            let w = screen_words(&res("T1", s, vec![flow("a", Word::Pass, None)]));
            assert_eq!((w.0.as_str(), w.1.as_str()), (en, th));
        }
        let h = tests_tab(&sample(), 0);
        assert!(h.contains("Failed · passed 1/3") && h.contains("ตก · ผ่าน 1/3") && h.contains("ต้องให้เจ้าของล็อกอิน") && h.contains("Your check: U6"));
    }

    #[test]
    fn a_failed_flow_names_its_step_and_reason_with_commit_and_time() {
        let h = tests_tab(&sample(), 3);
        assert!(h.contains("step 27") && h.contains("ขั้น 27") && h.contains("the text is on the page"));
        assert!(h.contains("<code>0123456</code>") && h.contains("data-time=\"2026-01-02T03:04:05Z\"") && h.contains("data-k=\"t-x-T64\""));
        assert!(tests_tab(&Project::default(), 0).contains("No test results yet"));
    }

    #[test]
    fn file_text_is_escaped() {
        let bad = "<img src=x onerror=alert(1)>\"";
        let mut r = res("T1", Screen::NotNeeded(bad.into()), vec![Flow { name: bad.into(), scenarios: vec![bad.into()], result: Word::Fail, failed_step: Some(1), why: bad.into() }]);
        r.cases = vec![Case { id: "U1".into(), text: bad.into(), ..Default::default() }];
        r.code = Some((Word::Pass, bad.into()));
        (r.time, r.commit) = (bad.into(), bad.into());
        let h = tests_tab(&Project { tests: vec![r], ..Default::default() }, 0);
        assert!(!h.contains("<img") && h.contains("&lt;img"));
    }

    #[test]
    fn odd_times_and_commits_do_not_break_the_page() {
        for s in ["", "2026", "กขคงจฉชซฌญฎฏฐฑฒณ", "2026-01-02T03:04ก"] {
            let mut r = res("T1", Screen::Pass, vec![]);
            (r.time, r.commit) = (s.into(), s.into());
            tests_tab(&Project { tests: vec![r], ..Default::default() }, 0);
        }
    }

    #[test]
    fn pictures_are_named_but_not_linked() {
        let h = tests_tab(&sample(), 0);
        assert!(h.contains("data-shots=\"x/T64\" data-names=\"a-1280.png,b-1280.png\"") && h.contains("2 images (open with --serve)"));
        assert!(!h.contains("/shot/") && !h.contains("<img") && !h.contains("href"));
        let file = without_shot_names(h);
        assert!(!file.contains("a-1280") && !file.contains("shot-live") && file.contains("2 images (open with --serve)"), "names stay on this machine");
    }

    #[test]
    fn home_items_for_failed_and_waiting_open_tasks() {
        let mut p = sample();
        let got = |p: &Project| attention_at(0, p).into_iter().filter(|a| matches!(a.kind, AttnKind::Test | AttnKind::Hand)).map(|a| a.en).collect::<Vec<_>>();
        assert_eq!(got(&p), ["T64: 2 of 3 screen flows failed", "T61 waits for your check: U6"]);
        for x in &mut p.tasks { x.status = "done".into(); }
        assert!(got(&p).is_empty(), "a closed task asks for nothing");
        p.tasks.clear();
        assert!(got(&p).is_empty());
    }
}
