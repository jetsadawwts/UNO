//! The overview page (v0.5.49): what needs the owner first, the queue across projects, four numbers,
//! recent activity and one card per project.

use domain::{Project, QueueItem};
use domain::{Event, Group, Why, DONE, DROPPED};

use crate::views::{compact, ev_t, prio_pill};
use crate::*;

/// How many "needs attention" rows show before the rest fold away.
const ATTN_SHOWN: usize = 8;

fn kind_tag(k: AttnKind) -> String {
    let (en, th, class) = match k {
        AttnKind::Escalated => ("Escalated", "ตัดสินใจ", "k-esc"),
        AttnKind::Trouble => ("UNO", "UNO", "k-esc"),
        AttnKind::Test => ("Tests", "ผลเทส", "k-esc"),
        AttnKind::Hand => ("Your check", "กดเอง", "k-sub"),
        AttnKind::Hooks => ("Hooks", "hook", "k-esc"),
        AttnKind::Model => ("Model", "โมเดล", "k-model"),
        AttnKind::Deliverables => ("Subtasks", "งานย่อย", "k-sub"),
        AttnKind::Approval => ("Approval", "อนุมัติ", "k-ok"),
    };
    format!("<span class=\"tag {class}\">{}</span>", t(en, th))
}

/// The badge of a task proposed from another project (`from his-api T5`).
pub(crate) fn origin_badge(origin: &Option<(String, String)>) -> String {
    match origin {
        Some((p, id)) => format!("<span class=\"tag k-from\">{}</span>", t(&format!("from {p} {id}"), &format!("จาก {p} {id}"))),
        None => String::new(),
    }
}

/// A row; on the overview it opens the project's page, on the project page it is plain text.
fn att_row(a: &Attn, link: bool) -> String {
    let inner = format!("{}<span class=\"att-t\">{}{}</span><span class=\"att-p\">{}</span>", kind_tag(a.kind), t(&a.en, &a.th), origin_badge(&a.origin), esc(&a.project));
    if link && !a.pid.is_empty() {
        // a test item opens the project's Tests tab at its task
        let tab = match (a.kind, &a.task) {
            (AttnKind::Test | AttnKind::Hand, Some(task)) => format!(" data-tab=\"tests\" data-open=\"t-{}-{}\"", esc(&a.project), esc(task)),
            (AttnKind::Trouble, _) => format!(" data-tab=\"stats\" data-open=\"trouble-{}\"", esc(&a.project)),
            _ => String::new(),
        };
        format!("<a class=\"att\" href=\"#\" data-go=\"{}\"{tab}>{inner}</a>", esc(&a.pid))
    } else {
        format!("<div class=\"att\">{inner}</div>")
    }
}

/// The "Needs attention" card: the first eight rows, the rest folded.
/// `key` makes its `<details>` key unique on the page (live updates reopen by key).
pub(crate) fn attention_card(items: &[&Attn], link: bool, key: &str) -> String {
    let mut out = format!("<section class=\"card\"><h2>{}</h2>", t("Needs attention", "ต้องจัดการ"));
    if items.is_empty() {
        out += &format!("<p class=\"muted\">{}</p>", t("Nothing needs you right now.", "ตอนนี้ไม่มีเรื่องต้องจัดการ"));
    }
    for a in items.iter().take(ATTN_SHOWN) {
        out += &att_row(a, link);
    }
    if items.len() > ATTN_SHOWN {
        let n = items.len() - ATTN_SHOWN;
        out += &format!("<details class=\"more\" data-k=\"att-{}\"><summary>{}</summary>{}</details>", esc(key),
                        t(&format!("and {n} more"), &format!("อีก {n} รายการ")),
                        items[ATTN_SHOWN..].iter().map(|a| att_row(a, link)).collect::<String>());
    }
    out + "</section>"
}

/// One numbered queue row; `project` is shown when the list mixes projects.
pub(crate) fn queue_row(n: usize, q: &QueueItem, project: Option<&str>) -> String {
    let own = q.own.map(|o| format!("P{o}")).unwrap_or_default();
    let (gen, gth) = match q.group {
        Group::Ready => ("Ready", "พร้อมเริ่ม"),
        Group::Proposed => ("Needs approval", "รออนุมัติ"),
        Group::Waiting => ("Blocked", "ติดรอ"),
    };
    let mut en: Vec<String> = project.map(|p| vec![p.to_string()]).unwrap_or_default();
    let mut th = en.clone();
    if let Some(by) = &q.raised_by {
        en.push(format!("raised for {by} (P{})", q.effective));
        th.push(format!("ยกขึ้นเพราะ {by} รออยู่ (P{})", q.effective));
    }
    for (id, why) in &q.waits {
        let (we, wt) = match why {
            Why::Open => ("", ""),
            Why::Dropped => (" (dropped)", " (ยกเลิกแล้ว)"),
            Why::Missing => (" (not found)", " (ไม่พบงานนี้)"),
            Why::Cycle => (" (waits on each other)", " (รอกันเป็นวง)"),
        };
        // `<project> T<n>`: a task in another project; its name already says so
        let verb = if id.contains(' ') { "waits for" } else { "waiting for" };
        en.push(format!("{verb} {id}{we}"));
        th.push(format!("รอ {id}{wt}"));
    }
    format!("<div class=\"qrow\"><span class=\"qn\">{n}.</span>{}<span class=\"qt\"><b>{}</b> {}{}<small>{}</small></span><span class=\"qs\">{}</span></div>",
            prio_pill(&own), esc(&q.id), esc(&short(&q.title, 120)), origin_badge(&q.origin), t(&en.join(" · "), &th.join(" · ")), t(gen, gth))
}

pub(crate) fn kpi(n: &str, en: &str, th: &str) -> String {
    format!("<div class=\"kpi\"><b>{}</b>{}</div>", esc(n), t(en, th))
}

/// The numbers the old tiles showed besides the big four: approvals with a local model, owner
/// confirmations, file edits (and how many in the review zone).
pub(crate) fn kpi_more(ps: &[&Project]) -> String {
    let sum = |f: &dyn Fn(&Project) -> usize| ps.iter().map(|p| f(p)).sum::<usize>();
    let (local, asked, review) = (sum(&|p| p.approvals_local), sum(&|p| p.asked_owner), sum(&|p| p.edits_review));
    let edits = sum(&|p| p.edits_normal) + review;
    format!("<p class=\"kpi-more\">{}</p>",
            t(&format!("Approved plans: {local} with a local model · {asked} owner confirmations · {edits} file edits ({review} in the review zone)"),
              &format!("แผนที่อนุมัติด้วยโมเดลภายใน {local} · ขอยืนยันจากคุณ {asked} ครั้ง · แก้ไฟล์ {edits} ครั้ง (เขตต้องรีวิว {review})")))
}

fn kpis(ps: &[&Project]) -> String {
    let sum = |f: &dyn Fn(&Project) -> usize| ps.iter().map(|p| f(p)).sum::<usize>();
    let (tasks, done, dropped) = (sum(&|p| p.tasks.len()), sum(&|p| p.count_status(DONE)), sum(&|p| p.count_status(DROPPED)));
    let mut tok = domain::TokenUse::default();
    for p in ps { tok.merge(&p.tokens); }
    let tokens = if tok.is_empty() { "—".to_string() } else { compact(tok.fresh()) };
    let cache = if tok.is_empty() { (String::new(), String::new()) }
                else { (format!(" · cache {}%", tok.cache_share()), format!(" · แคช {}%", tok.cache_share())) };
    let k = |n: String, en: &str, th: &str| format!("<div class=\"kpi\"><b>{}</b>{}</div>", esc(&n), t(en, th));
    format!("<section class=\"card kpis\">{}{}{}{}{}</section>",
            k(format!("{done} / {tasks}"), "Done", "งานเสร็จ"), k((tasks - done - dropped).to_string(), "In progress", "กำลังทำ"),
            k(sum(&|p| p.approvals).to_string(), "Approved plans", "แผนอนุมัติ"), k(tokens, &format!("Tokens{}", cache.0), &format!("โทเคน{}", cache.1)), kpi_more(ps))
}

/// Recent activity: five rows, and up to 25 behind "See all".
pub(crate) fn recent_card(events: &[(&str, &Event)], show_project: bool, key: &str) -> String {
    let row = |(p, e): &(&str, &Event)| format!("<li><span>{}</span><small>{}<span class=\"ago\" data-time=\"{}\"></span></small></li>",
        ev_t(e), if show_project { format!("{} · ", esc(p)) } else { String::new() }, esc(&e.time));
    let mut out = format!("<section class=\"card\"><h2>{}</h2><ul class=\"recent\">", t("Recent", "ล่าสุด"));
    if events.is_empty() {
        out += &format!("<li class=\"muted\">{}</li>", t("No activity yet", "ยังไม่มีกิจกรรม"));
    }
    out += &events.iter().take(5).map(row).collect::<String>();
    out += "</ul>";
    if events.len() > 5 {
        out += &format!("<details class=\"more\" data-k=\"recent-{}\"><summary>{}</summary><ul class=\"recent\">{}</ul></details>",
                        esc(key), t("See all", "ดูทั้งหมด"), events.iter().skip(5).take(20).map(row).collect::<String>());
    }
    out + "</section>"
}

/// The live status line the page ages itself (same data and classes as the team activity cards).
pub(crate) fn live_status(p: &Project, sessions_known: bool) -> String {
    let at = p.activity().map(|e| e.time.as_str()).unwrap_or("");
    let sess = if sessions_known { p.sessions.to_string() } else { "?".into() };
    format!("<span class=\"lstat\" data-last=\"{}\" data-sessions=\"{sess}\"><span class=\"st st-working\">{}</span><span class=\"st st-open\">{}</span><span class=\"st st-idle\">{}</span><small class=\"sess\">{}</small></span>",
            esc(at), t("Working", "กำลังทำงาน"), t("Session open, idle", "เปิด session อยู่ ว่าง"), t("Not running", "ไม่ได้ทำงาน"),
            t(&format!("{sess} open session(s)"), &format!("เปิดอยู่ {sess} session")))
}

fn project_card(i: usize, p: &Project, sessions_known: bool) -> String {
    let (done, dropped, total) = (p.count_status(DONE), p.count_status(DROPPED), p.tasks.len());
    let pct = if total > dropped { done * 100 / (total - dropped) } else { 0 };
    let last = p.activity().map(ev_t).unwrap_or_else(|| t("No activity yet", "ยังไม่มีกิจกรรม"));
    let links = if p.linked.is_empty() { String::new() } else {
        let names = p.linked.iter().map(|n| esc(n)).collect::<Vec<_>>().join(", ");
        format!("<span class=\"pc-links\">{}</span>", t(&format!("Works with {names}"), &format!("ทำงานร่วมกับ {names}")))
    };
    format!("<a class=\"pcard\" href=\"#\" data-go=\"p{i}\"><span class=\"pc-top\"><b>{}</b>{}</span>{links}\
             <span class=\"prog\"><span class=\"progfill\" style=\"width:{pct}%\"></span></span><small>{}</small><span class=\"pc-last\">{}</span>{}</a>",
            esc(&p.name), live_status(p, sessions_known),
            t(&format!("Done {done} of {total} · in progress {} · Blocked {} · Security reviews {}", p.open(), p.blocked_total(), p.reviews()),
              &format!("เสร็จ {done} จาก {total} · กำลังทำ {} · ถูกระงับ {} · ตรวจความปลอดภัย {}", p.open(), p.blocked_total(), p.reviews())),
            last, p.live.iter().map(crate::views::live_line).collect::<String>())
}

fn headline(n: usize, ready: usize, open_sessions: Option<(usize, usize)>) -> String {
    let (en, th) = match n {
        0 => ("Nothing needs you".to_string(), "ไม่มีเรื่องต้องจัดการ".to_string()),
        1 => ("1 thing needs you today".to_string(), "วันนี้มี 1 เรื่องต้องจัดการ".to_string()),
        n => (format!("{n} things need you today"), format!("วันนี้มี {n} เรื่องต้องจัดการ")),
    };
    let (mut sen, mut sth) = (format!("{ready} ready to start"), format!("พร้อมเริ่ม {ready} งาน"));
    if let Some((open, all)) = open_sessions.filter(|(_, all)| *all > 1) {
        sen += &format!(" · a session is open in {open} of {all} projects");
        sth += &format!(" · เปิด session อยู่ {open} จาก {all} โครงการ");
    }
    format!("<div class=\"hhead\"><h1>{}</h1><p class=\"muted\">{}</p></div>", t(&en, &th), t(&sen, &sth))
}

/// One filter's whole overview: `key` is `*` (all projects) or a project's name.
fn block(key: &str, projects: &[Project], picked: &[usize], attn: &[Attn], sessions_known: bool) -> String {
    let ps: Vec<&Project> = picked.iter().map(|&i| &projects[i]).collect();
    let mine: Vec<&Attn> = attn.iter().filter(|a| key == "*" || a.pid == key).collect();
    let ready = ps.iter().map(|p| p.queue.iter().filter(|q| q.group == Group::Ready).count()).sum();
    let sess = sessions_known.then(|| (ps.iter().filter(|p| p.sessions > 0).count(), ps.len()));
    let mut out = format!("<div class=\"fblock\" data-proj=\"{}\">{}<div class=\"hcols\"><div class=\"hmain\">",
                          esc(key), headline(mine.len(), ready, sess));
    out += &attention_card(&mine, true, key);
    let queue: Vec<(usize, &QueueItem)> = global_queue(projects).into_iter().filter(|(i, _)| picked.contains(i)).collect();
    out += &format!("<section class=\"card\"><h2>{} <small class=\"muted\">{}</small></h2>",
                    t("Up next", "คิวงาน"), t("by priority and what waits on what", "เรียงจากความสำคัญและงานที่รอ"));
    if queue.is_empty() {
        out += &format!("<p class=\"muted\">{}</p>", t("No ready or proposed tasks.", "ไม่มีงานที่พร้อมเริ่มหรือรออนุมัติ"));
    }
    for (n, (i, q)) in queue.iter().enumerate() {
        out += &queue_row(n + 1, q, (ps.len() > 1).then(|| projects[*i].name.as_str()));
    }
    out += "</section></div><aside class=\"hside\">";
    out += &kpis(&ps);
    let mut events: Vec<(&str, &Event)> = ps.iter().flat_map(|p| p.recent.iter().map(move |e| (p.name.as_str(), e))).collect();
    events.sort_by(|a, b| b.1.time.cmp(&a.1.time));
    events.truncate(25);
    out += &recent_card(&events, ps.len() > 1, key);
    out += &format!("</aside></div><h2>{}</h2><div class=\"pcards\">", t("Projects", "โครงการ"));
    out += &picked.iter().map(|&i| project_card(i, &projects[i], sessions_known)).collect::<String>();
    out + "</div></div>"
}

/// The project filter chips; the overview and the Stats tab share the choice.
pub(crate) fn chips(projects: &[Project]) -> String {
    let mut out = format!("<div class=\"chips\" role=\"group\" aria-label=\"Project / โครงการ\"><button class=\"chip on\" data-f=\"*\" aria-pressed=\"true\">{}</button>",
                          t("All projects", "ทุกโครงการ"));
    for (i, p) in projects.iter().enumerate() {
        out += &format!("<button class=\"chip\" data-f=\"p{i}\" aria-pressed=\"false\">{}</button>", esc(&p.name));
    }
    out + "</div>"
}

/// The overview: filter chips, then one block per filter (`*` and each project); the page shows one.
#[cfg(test)]
pub(crate) fn home_view(projects: &[Project], sessions_known: bool) -> String {
    home_view_with(projects, sessions_known, false)
}

/// `home_view`, plus the owner's own item when `team-models.json` cannot be read.
pub(crate) fn home_view_with(projects: &[Project], sessions_known: bool, team_error: bool) -> String {
    if projects.is_empty() {
        return format!("<div class=\"fblock\" data-proj=\"*\">{}<p class=\"muted\">{}</p></div>",
                       headline(0, 0, None), t("No projects yet. Onboard one with /core:onboard.", "ยังไม่มีโครงการ เริ่มด้วย /core:onboard"));
    }
    let mut attn = attention(projects);
    if team_error {
        attn.push(team_error_item());
        sort_attention(&mut attn);
    }
    let mut out = chips(projects);
    out += &block("*", projects, &(0..projects.len()).collect::<Vec<_>>(), &attn, sessions_known);
    for i in 0..projects.len() {
        out += &block(&format!("p{i}"), projects, &[i], &attn, sessions_known);
    }
    out
}

/// What the owner should act on, most urgent kind first (v0.5.49).
#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub(crate) enum AttnKind {
    Escalated,
    /// A hook of UNO crashed, or one rule refused often (v0.5.63).
    Trouble,
    /// A test of an open task failed (v0.5.60).
    Test,
    /// A live session reports hooks from another plugin version than this dashboard's.
    Hooks,
    Model,
    Deliverables,
    /// A scenario only the owner can check (v0.5.60).
    Hand,
    Approval,
}

#[derive(Clone, Debug)]
pub(crate) struct Attn {
    pub kind: AttnKind,
    pub project: String,
    /// The project page's id, `p{index}`.
    pub pid: String,
    pub task: Option<String>,
    pub en: String,
    pub th: String,
    /// Set on approval rows of tasks proposed from another project.
    pub origin: Option<(String, String)>,
}

fn task_num(id: &str) -> u64 {
    id.get(1..).and_then(|n| n.parse().ok()).unwrap_or(u64::MAX)
}

/// Everything that needs the owner, from data the dashboard already has: escalated tasks, members
/// on the wrong model, open tasks with unfinished subtasks, and proposed tasks waiting for approval.
pub(crate) fn attention(projects: &[Project]) -> Vec<Attn> {
    let mut out: Vec<Attn> = projects.iter().enumerate().flat_map(|(i, p)| attention_at(i, p)).collect();
    sort_attention(&mut out);
    out
}

/// The one item that belongs to no project: shown on the all-projects overview only, not a link.
fn team_error_item() -> Attn {
    Attn { kind: AttnKind::Model, project: "UNO".into(), pid: String::new(), task: None,
           en: "team-models.json cannot be read, so everyone uses auto. Fix or delete ~/UNO/data/team-models.json by hand.".into(),
           th: "team-models.json อ่านไม่ได้ ทุกคนใช้แบบอัตโนมัติ — แก้หรือลบไฟล์เองที่ ~/UNO/data/team-models.json".into(), origin: None }
}

fn sort_attention(out: &mut [Attn]) {
    out.sort_by(|a, b| (a.kind, &a.project, a.task.as_deref().map(task_num), &a.en)
        .cmp(&(b.kind, &b.project, b.task.as_deref().map(task_num), &b.en)));
}

/// One project's items; `i` is its index, for the `p{i}` page id.
pub(crate) fn attention_at(i: usize, p: &Project) -> Vec<Attn> {
    let mut out = Vec::new();
    {
        let item = |kind, task: Option<&str>, en: String, th: String| Attn {
            kind, project: p.name.clone(), pid: format!("p{i}"), task: task.map(str::to_string), en, th, origin: None };
        for t in p.tasks.iter().filter(|t| t.status == "escalated") {
            out.push(item(AttnKind::Escalated, Some(&t.id), format!("{} is escalated: {}", t.id, t.title),
                          format!("{} ต้องให้คุณตัดสินใจ: {}", t.id, t.title)));
        }
        out.extend(crate::trouble::trouble_items(p, &item));
        out.extend(crate::tests_tab::test_items(p, &item));
        let mut versions: Vec<&str> = p.live.iter().map(|l| l.version.as_str())
            .filter(|v| !v.is_empty() && *v != crate::views::VERSION).collect();
        versions.sort();
        versions.dedup();
        for v in versions {
            let now = crate::views::VERSION;
            out.push(item(AttnKind::Hooks, None,
                          format!("{}: a session runs hooks v{v}, the dashboard is v{now}. Restart that session.", p.name),
                          format!("{}: session ใช้ hook v{v} แต่ dashboard เป็น v{now} ให้เปิด session ใหม่", p.name)));
        }
        for m in p.models.iter().filter(|m| !m.lead && m.mismatches > 0) {
            out.push(item(AttnKind::Model, None, format!("{} used another model ({})", m.member, m.model),
                          format!("{} ใช้โมเดลไม่ตรง ({})", m.member, m.model)));
        }
        // UNO's members except Uno.
        for (name, ..) in crate::office::MEMBERS.iter().skip(1).chain(&crate::office::GO_ROLES) {
            if let Some(b) = domain::behind(&p.models, name) {
                let family = b.family[..1].to_uppercase() + &b.family[1..];
                out.push(item(AttnKind::Model, None, format!("{name} runs an older {family} ({}, others on {})", b.used, b.others),
                              format!("{name} ใช้ {family} รุ่นเก่า ({} คนอื่นใช้ {})", b.used, b.others)));
            }
        }
        let mut open_subtasks: Vec<(&str, usize)> = Vec::new();
        for d in p.open_task_deliverables().into_iter().filter(|d| d.is_open()) {
            match open_subtasks.iter_mut().find(|(t, _)| *t == d.task) {
                Some(x) => x.1 += 1,
                None => open_subtasks.push((d.task.as_str(), 1)),
            }
        }
        for (t, n) in open_subtasks {
            let noun = if n == 1 { "subtask" } else { "subtasks" };
            out.push(item(AttnKind::Deliverables, Some(t), format!("{t}: {n} {noun} not done"),
                          format!("{t}: งานย่อย {n} รายการยังไม่เสร็จ")));
        }
        for t in p.tasks.iter().filter(|t| t.status == "proposed") {
            let mut a = item(AttnKind::Approval, Some(&t.id), format!("{} waits for your approval: {}", t.id, t.title),
                             format!("{} รออนุมัติ: {}", t.id, t.title));
            a.origin = t.origin.clone();
            out.push(a);
        }
    }
    sort_attention(&mut out);
    out
}

/// Every project's queue as one: group, effective priority, own priority, project name, task number.
pub(crate) fn global_queue(projects: &[Project]) -> Vec<(usize, &QueueItem)> {
    let mut all: Vec<(usize, &QueueItem)> = projects.iter().enumerate().flat_map(|(i, p)| p.queue.iter().map(move |q| (i, q))).collect();
    all.sort_by(|(a, x), (b, y)| (x.group, x.effective, x.own.unwrap_or(2), &projects[*a].name, task_num(&x.id), &x.id)
        .cmp(&(y.group, y.effective, y.own.unwrap_or(2), &projects[*b].name, task_num(&y.id), &y.id)));
    all
}

#[cfg(test)]
pub(crate) mod tests {
    use super::*;
    use domain::{AuditRecord, Deliverable, Project, Task};

    pub(crate) fn task(id: &str, status: &str, prio: &str) -> Task {
        Task { id: id.into(), title: format!("task {id}"), status: status.into(), priority: prio.into(), ..Default::default() }
    }

    pub(crate) fn sample() -> Vec<Project> {
        let mut a = Project { name: "a".into(), tasks: vec![task("T1", "escalated", ""), task("T2", "in-progress", ""), task("T3", "proposed", "P2"),
                                                               task("T4", "ready", "P2")], ..Default::default() };
        a.deliverables = ["open", "incomplete", "done"].iter().map(|s| Deliverable { task: "T2".into(), id: "L1".into(),
            rule: "mu-code".into(), status: s.to_string(), reason: String::new() }).collect();
        let tk = |n: &str, m: &str| AuditRecord { action: "tokens".into(), time: "2026-01-02T03:04:05+00:00".into(), session: "s1".into(),
                                                  name: n.into(), model: m.into(), tokens: [1, 0, 0, 0], ..Default::default() };
        a.apply(&tk("core:doc-writer", "other"));
        a.apply(&tk("uno", "claude-opus-5-5"));
        a.finish();
        let mut b = Project { name: "b".into(), tasks: vec![task("T9", "ready", "P1"), task("T8", "proposed", "")], ..Default::default() };
        b.finish();
        vec![a, b]
    }

    #[test]
    fn nothing_open_means_no_attention() {
        let mut p = Project { name: "q".into(), tasks: vec![task("T1", "done", "")], ..Default::default() };
        p.finish();
        assert!(attention(&[p]).is_empty());
    }

    #[test]
    fn attention_kinds_come_in_order_with_their_project() {
        let at = attention(&sample());
        let kinds: Vec<(AttnKind, &str, &str)> = at.iter().map(|a| (a.kind, a.project.as_str(), a.pid.as_str())).collect();
        assert_eq!(kinds, vec![(AttnKind::Escalated, "a", "p0"), (AttnKind::Model, "a", "p0"), (AttnKind::Deliverables, "a", "p0"),
                               (AttnKind::Approval, "a", "p0"), (AttnKind::Approval, "b", "p1")]);
        let del = at.iter().find(|a| a.kind == AttnKind::Deliverables).unwrap();
        assert!(del.en.contains("2 subtasks not done") && del.th.contains("งานย่อย 2 รายการยังไม่เสร็จ"), "{} / {}", del.en, del.th);
        assert_eq!(del.task.as_deref(), Some("T2"));
        assert!(!at.iter().any(|a| a.en.contains("Uno")), "the lead row is never a mismatch");
    }

    #[test]
    fn global_queue_ranks_across_projects() {
        let ps = sample();
        let q: Vec<(usize, &str)> = global_queue(&ps).into_iter().map(|(i, it)| (i, it.id.as_str())).collect();
        assert_eq!(q, vec![(1, "T9"), (0, "T4"), (0, "T3"), (1, "T8")], "ready before proposed; P1 before P2; then project name");
    }

    #[test]
    fn headline_counts_attention_and_says_when_nothing_is_left() {
        let h = home_view(&sample(), true);
        assert!(h.contains("5 things need you today") && h.contains("วันนี้มี 5 เรื่องต้องจัดการ"), "all projects");
        assert!(h.contains("1 thing needs you today"), "project b alone has one");
        let mut quiet = Project { name: "q".into(), tasks: vec![task("T1", "done", "")], ..Default::default() };
        quiet.finish();
        let h = home_view(&[quiet], true);
        assert!(h.contains("Nothing needs you") && h.contains("ไม่มีเรื่องต้องจัดการ"));
    }

    #[test]
    fn no_projects_shows_an_empty_state() {
        let h = home_view(&[], true);
        assert!(h.contains("No projects yet") && h.contains("ยังไม่มีโครงการ"));
        assert!(!h.contains("class=\"pcard\""));
    }

    #[test]
    fn long_attention_lists_fold_after_eight() {
        let tasks: Vec<Task> = (1..=12).map(|n| task(&format!("T{n}"), "proposed", "")).collect();
        let mut p = Project { name: "big".into(), tasks, ..Default::default() };
        p.finish();
        let h = home_view(&[p], true);
        let block = h.split("data-proj=\"*\"").nth(1).unwrap();
        let shown = block.split("<details").next().unwrap();
        assert_eq!(shown.matches("class=\"att\"").count(), 8, "{shown}");
        assert!(block.contains("and 4 more") && block.contains("อีก 4 รายการ"));
    }

    #[test]
    fn four_numbers_feed_and_project_cards() {
        let mut ps = sample();
        ps[0].name = "a \"b\" <c>".into();
        ps[0].recent = (1..=7).map(|n| domain::Event { time: format!("2026-01-0{n}T00:00:00+00:00"),
                                                         kind: domain::EventKind::PlanApproved { task: format!("T{n}") } }).collect();
        let h = home_view(&ps, true);
        for want in ["Done", "งานเสร็จ", "0 / 6", "In progress", "Approved plans", "Tokens", "Recent", "See all", "ดูทั้งหมด"] {
            assert!(h.contains(want), "missing {want}");
        }
        assert!(h.contains("class=\"pcard\"") && h.contains("data-go=\"p0\"") && h.contains("data-go=\"p1\""));
        assert!(h.contains("a &quot;b&quot; &lt;c&gt;") && !h.contains("<c>"), "names are escaped");
        assert!(h.contains("class=\"progfill\""), "progress bar");
        assert!(h.contains("Blocked") && h.contains("Security reviews"), "moved into the cards");
        assert!(h.contains("data-f=\"*\"") && h.contains("data-f=\"p1\""), "filter chips, keyed by project index");
        assert!(!h.contains("Project summary") && !h.contains("Charts — all projects"));
    }

    #[test]
    fn local_approvals_owner_confirmations_and_edits_stay_visible() {
        let mut ps = sample();
        ps[0].approvals_local = 2;
        ps[0].asked_owner = 3;
        ps[0].edits_normal = 4;
        ps[0].edits_review = 1;
        let h = home_view(&ps, true);
        assert!(h.contains("2 with a local model") && h.contains("ด้วยโมเดลภายใน 2"), "overview");
        assert!(h.contains("3 owner confirmations") && h.contains("ขอยืนยันจากคุณ 3 ครั้ง"));
        assert!(h.contains("5 file edits (1 in the review zone)") && h.contains("แก้ไฟล์ 5 ครั้ง (เขตต้องรีวิว 1)"));
        let pp = crate::project_page::project_page(&ps[0], 0, true);
        assert!(pp.contains("2 with a local model") && pp.contains("3 owner confirmations") && pp.contains("5 file edits"), "project page");
    }

    #[test]
    fn blocks_are_keyed_by_index_so_odd_names_never_collide() {
        let mut ps = sample();
        ps[0].name = "*".into();
        ps[1].name = "*".into();
        let h = home_view(&ps, true);
        assert_eq!(h.matches("data-proj=\"*\"").count(), 1, "only the all-projects block uses *");
        assert!(h.contains("data-proj=\"p0\"") && h.contains("data-proj=\"p1\""));
        let p1 = h.split("data-proj=\"p1\"").nth(1).unwrap();
        assert!(p1.contains("T8 waits for your approval") && !p1.contains("T1 is escalated"), "p1's block holds only p1's items");
    }

    #[test]
    fn every_details_has_a_unique_key() {
        let tasks: Vec<Task> = (1..=12).map(|n| task(&format!("T{n}"), "proposed", "")).collect();
        let mut big = Project { name: "big".into(), tasks, ..Default::default() };
        big.recent = (1..=7).map(|n| domain::Event { time: format!("2026-01-0{n}T00:00:00+00:00"),
                                                       kind: domain::EventKind::PlanApproved { task: format!("T{n}") } }).collect();
        big.finish();
        let h = home_view(&[big], true);
        let keys: Vec<&str> = h.split("<details").skip(1).map(|s| s.split("data-k=\"").nth(1).unwrap_or("").split('"').next().unwrap()).collect();
        assert!(keys.len() >= 4 && keys.iter().all(|k| !k.is_empty()), "{keys:?}");
        let mut u = keys.clone();
        u.sort();
        u.dedup();
        assert_eq!(u.len(), keys.len(), "{keys:?}");
    }

    #[test]
    fn chips_say_which_is_pressed_and_are_labelled_in_both_languages() {
        let h = home_view(&sample(), true);
        assert!(h.contains("data-f=\"*\" aria-pressed=\"true\"") && h.contains("data-f=\"p0\" aria-pressed=\"false\""));
        assert!(h.contains("aria-label=\"Project / โครงการ\""));
    }

    #[test]
    fn one_project_block_does_not_say_one_of_one() {
        let h = home_view(&sample(), true);
        let p1 = h.split("data-proj=\"p1\"").nth(1).unwrap();
        assert!(!p1.contains("of 1 projects") && !p1.contains("จาก 1 โครงการ"), "{p1}");
        assert!(h.contains("of 2 projects"), "the all-projects block keeps it");
    }

    #[test]
    fn stale_hooks_need_attention_and_cards_show_live_lines() {
        let mut ps = sample();
        ps[1].live = vec![domain::Live { session: "s".into(), time: "2026-01-02T03:10:00+00:00".into(), since: "2026-01-02T03:09:00+00:00".into(),
                                         state: "running".into(), who: "Uno".into(), tool: "Bash".into(), task: "T9".into(), version: "0.0.1".into() }];
        let at = attention(&ps);
        let hk = at.iter().find(|a| a.kind == AttnKind::Hooks).expect("a hooks item");
        assert!(hk.en.contains("hooks v0.0.1") && hk.th.contains("hook v0.0.1"), "{} / {}", hk.en, hk.th);
        assert_eq!(hk.pid, "p1");
        let h = home_view(&ps, true);
        let card = h.split("class=\"pcard\" href=\"#\" data-go=\"p1\"").nth(1).unwrap().split("</a>").next().unwrap();
        assert!(card.contains("class=\"lc-line\"") && card.contains("T9 · Uno"), "{card}");
    }

    #[test]
    fn home_warns_about_an_older_version() {
        let run = |mu_model: &str, mu_expected: &str| {
            let mut p = Project { name: "a".into(), ..Default::default() };
            for (day, name, model, expected) in [(1, "uno", "claude-opus-5-6", ""), (2, "core:developer", mu_model, mu_expected)] {
                p.apply(&AuditRecord { action: "tokens".into(), time: format!("2026-01-{day:02}T03:00:00+00:00"), session: "s1".into(), name: name.into(),
                                       model: model.into(), expected: expected.into(), tokens: [1, 0, 0, 0], ..Default::default() });
            }
            p.finish();
            attention(&[p]).into_iter().filter(|a| a.kind == AttnKind::Model).map(|a| (a.en, a.th)).collect::<Vec<_>>()
        };
        assert_eq!(run("claude-opus-5-5", "opus"), vec![("Mu runs an older Opus (5.5, others on 5.6)".to_string(), "Mu ใช้ Opus รุ่นเก่า (5.5 คนอื่นใช้ 5.6)".to_string())]);
        assert!(run("claude-opus-5-6", "opus").is_empty(), "everyone on the same version");
        let both = run("claude-opus-5-5", "sonnet");
        assert!(both.len() == 1 && both[0].0.contains("used another model"), "a mismatch already says it: {both:?}");
    }
}
