//! Dashboard sections and the whole page.
use std::collections::BTreeMap;

use domain::{ledger_counts, Deliverable, Event, EventKind, Live, Project, Task, TokenUse};

use crate::*;

/// English and Thai text for an activity-feed entry.
pub(crate) fn event_text(k: &EventKind) -> (String, String) {
    match k {
        EventKind::PlanApproved { task } => (format!("Plan {task} approved"), format!("อนุมัติแผน {task}")),
        EventKind::Smoke => ("Smoke test".into(), "ทดสอบระบบ (smoke test)".into()),
        EventKind::Blocked { who, rule } => {
            let (en, th) = rule_names(rule);
            if who.is_empty() { (format!("Blocked: {en}"), format!("ระงับ: {th}")) }
            else { (format!("{who}: blocked: {en}"), format!("{who}: ระงับ: {th}")) }
        }
        EventKind::AskedOwner { command } => (format!("Asked the owner: {command}"), format!("ขอการยืนยัน: {command}")),
        EventKind::Edited { who, file } if who.is_empty() => (format!("Edited {file}"), format!("แก้ไขไฟล์ {file}")),
        EventKind::Edited { who, file } => (format!("{who}: edited {file}"), format!("{who}: แก้ไขไฟล์ {file}")),
        EventKind::Agent { who, description } => (format!("{who}: {description}"), format!("{who}: {description}")),
        EventKind::Skill { name } => (format!("Skill {name}"), format!("เรียกใช้ skill {name}")),
        EventKind::Tool { who, tool } => (format!("{who}: used {tool}"), format!("{who}: ใช้ {tool}")),
    }
}

pub(crate) fn ev_t(e: &Event) -> String {
    let (en, th) = event_text(&e.kind);
    t(&en, &th)
}


// ---------------------------------------------------------------- sections

/// `5/7 done · 1 no preview to check · 1 dropped`; empty for a task without a ledger (v0.5.39).
pub(crate) fn ledger_cell(items: &[&Deliverable]) -> String {
    if items.is_empty() {
        return String::new();
    }
    let (done, total, rest) = ledger_counts(items);
    let mut en = format!("{done}/{total} done");
    let mut th = format!("เสร็จ {done}/{total}");
    for (key, n) in rest {
        let (ren, rth) = match key.as_str() {
            "dropped" | "open" | "in-progress" | "conditionally-complete" | "incomplete" => {
                let (a, b, _) = deliverable_status(&key);
                (a.to_lowercase(), b)
            }
            other => reason_names(other),
        };
        en += &format!(" · {ren}: {n}");
        th += &format!(" · {rth} {n}");
    }
    t(&en, &th)
}

/// P1–P3 as a pill; anything else as a dash (v0.5.48).
pub(crate) fn prio_pill(p: &str) -> String {
    match p {
        "P1" => "<span class=\"pill s-blocked\">P1</span>".into(),
        "P2" => "<span class=\"pill s-ready\">P2</span>".into(),
        "P3" => "<span class=\"pill\">P3</span>".into(),
        _ => "<span class=\"muted\">—</span>".into(),
    }
}

/// Items not done or dropped in open tasks: what the owner should look at (v0.5.39).
pub(crate) fn open_deliverables(p: &Project) -> String {
    let items: Vec<&Deliverable> = p.open_task_deliverables().into_iter().filter(|d| d.is_open()).collect();
    if items.is_empty() {
        return String::new();
    }
    let mut out = format!("<h2>{}{}</h2><div class=\"tablebox\"><table><thead><tr><th>{}</th><th>{}</th><th>{}</th><th>{}</th><th>{}</th></tr></thead><tbody>",
                          icon("list"), t("Open deliverables", "งานย่อยที่ยังไม่เสร็จ"),
                          t("Task ID", "รหัส"), t("Member", "สมาชิก"), t("Rule", "กฎ"), t("Status", "สถานะ"), t("Reason", "เหตุผล"));
    for d in items {
        let (en, th, class) = deliverable_status(&d.status);
        let (ren, rth) = reason_names(&d.reason);
        out += &format!("<tr><td>{}</td><td>{}</td><td>{}</td><td><span class=\"pill s-{class}\">{}</span></td><td>{}</td></tr>",
                        esc(&d.task), esc(&d.member()), esc(&d.rule), t(&en, &th), t(&ren, &rth));
    }
    out + "</tbody></table></div>"
}

/// `1234567` → `1.2M`, `45300` → `45K`: short enough for a tile.
pub(crate) fn compact(n: u64) -> String {
    match n {
        0..=999 => n.to_string(),
        1_000..=9_999 => format!("{:.1}K", n as f64 / 1e3),
        10_000..=999_999 => format!("{}K", n / 1_000),
        1_000_000..=9_999_999 => format!("{:.1}M", n as f64 / 1e6),
        10_000_000..=999_999_999 => format!("{}M", n / 1_000_000),
        _ => format!("{:.1}B", n as f64 / 1e9),
    }
}

/// Two charts when `tokens.log` has data: tokens per member and per day (in thousands).
pub(crate) fn token_charts(projects: &[&Project]) -> String {
    if tokens_of(projects).is_empty() { return String::new(); }
    let mut by_member: BTreeMap<String, u64> = BTreeMap::new();
    let mut by_day: BTreeMap<String, u64> = BTreeMap::new();
    for p in projects {
        for (k, v) in &p.tokens_by_member { *by_member.entry(k.clone()).or_default() += v.fresh(); }
        for (k, v) in &p.tokens_by_day { *by_day.entry(k.clone()).or_default() += v.fresh(); }
    }
    let k = |n: u64| (n / 1000) as usize;
    let mut m: Vec<(String, u64)> = by_member.into_iter().collect();
    m.sort_by_key(|x| std::cmp::Reverse(x.1));
    let members: Vec<Bar> = m.into_iter().map(|(n, v)| Bar { en: n.clone(), th: n, value: k(v) }).collect();
    // Newest 14 days, oldest first.
    let mut d: Vec<(String, u64)> = by_day.into_iter().rev().take(14).collect();
    d.reverse();
    let days: Vec<Bar> = d.into_iter().map(|(n, v)| Bar { en: n.clone(), th: n, value: k(v) }).collect();
    let mut by_model: BTreeMap<String, u64> = BTreeMap::new();
    for r in model_rows(projects) { *by_model.entry(if r.model.is_empty() { "?".into() } else { r.model }).or_default() += r.tokens.fresh(); }
    let mut bm: Vec<(String, u64)> = by_model.into_iter().collect();
    bm.sort_by_key(|x| std::cmp::Reverse(x.1));
    let models: Vec<Bar> = bm.into_iter().map(|(n, v)| Bar { en: n.clone(), th: n, value: k(v) }).collect();
    hbars("users", ("Tokens by member (thousands)", "โทเคนแยกตามสมาชิก (พัน)"), &members, "var(--c2)")
        + &hbars("bars", ("Tokens by day (thousands)", "โทเคนแยกตามวัน (พัน)"), &days, "var(--c1)")
        + &hbars("gear", ("Tokens by model (thousands)", "โทเคนแยกตามโมเดล (พัน)"), &models, "var(--c4)")
}

/// Member × model rows of all `projects`, merged, largest first (v0.5.47).
pub(crate) fn model_rows(projects: &[&Project]) -> Vec<domain::ModelRow> {
    let mut rows: BTreeMap<(String, String), domain::ModelRow> = BTreeMap::new();
    for p in projects {
        for m in &p.models {
            let r = rows.entry((m.member.clone(), m.model.clone()))
                .or_insert_with(|| domain::ModelRow { member: m.member.clone(), model: m.model.clone(), ..Default::default() });
            r.tokens.add([m.tokens.input, m.tokens.output, m.tokens.cache_read, m.tokens.cache_write]);
            r.stops += m.stops;
            r.seen(m.first, m.last);
            r.mismatches += m.mismatches;
            r.mismatched = r.mismatched.max(m.mismatched);
            r.unknown += m.unknown;
            r.lead |= m.lead;
        }
    }
    let mut v: Vec<domain::ModelRow> = rows.into_values().collect();
    v.sort_by_key(|r| std::cmp::Reverse(r.tokens.fresh()));
    v
}

/// "Models by member": which model each member used, its tokens, and whether it fit (v0.5.47).
pub(crate) fn model_table(projects: &[&Project]) -> String {
    let rows = model_rows(projects);
    if rows.is_empty() {
        return String::new();
    }
    let mut out = format!("<h2>{}{}</h2><div class=\"tablebox\"><table><thead><tr><th>{}</th><th>{}</th><th>{}</th><th>{}</th></tr></thead><tbody>",
                          icon("gear"), t("Models by member", "โมเดลแยกตามสมาชิก"),
                          t("Member", "สมาชิก"), t("Model", "โมเดล"), t("Tokens (thousands)", "โทเคน (พัน)"), t("Status", "สถานะ"));
    for r in rows {
        let (en, th, class) = if r.lead {
            ("Sets the session", "ตั้งค่าของ session", "deferred")
        } else if r.mismatches > 0 {
            ("Mismatch", "ไม่ตรง", "blocked")
        } else if r.unknown == r.stops {
            ("Unknown", "ไม่ทราบ", "proposed")
        } else {
            ("Match", "ตรง", "done")
        };
        let model = if r.model.is_empty() { "?".to_string() } else { r.model.clone() };
        out += &format!("<tr><td>{}</td><td>{}</td><td>{}</td><td><span class=\"pill s-{class}\">{}</span></td></tr>",
                        esc(&r.member), esc(&model), r.tokens.fresh() / 1000, t(en, th));
    }
    out + "</tbody></table></div>"
}

/// One line per session: `T38 · Uno: running Bash · 20 s`. The page hides lines that went quiet.
pub(crate) fn live_line(l: &Live) -> String {
    let (en, th) = state_text(l);
    let prefix = if l.task.is_empty() { l.who.clone() } else { format!("{} · {}", l.task, l.who) };
    format!("<div class=\"lc-line\" data-time=\"{}\">{} · <span class=\"since\" data-since=\"{}\"></span>{}</div>",
            esc(&l.time), t(&format!("{prefix}: {en}"), &format!("{prefix}: {th}")), esc(&l.since), hook_version(&l.version))
}

/// This binary's version; released with the same number as the plugin.
pub(crate) const VERSION: &str = env!("CARGO_PKG_VERSION");

/// The plugin version a session's hook reported, flagged when it is not this dashboard's.
fn hook_version(v: &str) -> String {
    if v.is_empty() {
        return String::new();
    }
    let text = format!("hook v{}", esc(v));
    if v == VERSION {
        format!("<span class=\"hv\"> · {text}</span>")
    } else {
        format!("<span class=\"hv diff\"> · {text} · {}</span>", t("differs from dashboard", "ไม่ตรงกับ dashboard"))
    }
}

/// All token counts of the given projects added together.
fn tokens_of(projects: &[&Project]) -> TokenUse {
    let mut all = TokenUse::default();
    for p in projects { all.merge(&p.tokens); }
    all
}

/// Live team status. The page decides Working / Idle / Offline from `data-last`, `data-sessions`
/// and the "active window" setting, so the status ages correctly between regenerations.
pub(crate) fn activity_panel(projects: &[&Project], sessions_known: bool) -> String {
    let mut out = format!(
        "<h2>{}{} <span class=\"muted hint\">{}</span></h2><div class=\"live\">",
        icon("live"), t("Team activity", "สถานะการทำงานของทีม"),
        t("From UNO's hooks: what each Claude session reported last, and audit.log events",
          "จาก hook ของ UNO: สถานะล่าสุดที่แต่ละ session ส่งมา และเหตุการณ์ใน audit.log"));
    for p in projects {
        let last = p.activity();
        let at = last.map(|e| e.time.as_str()).unwrap_or("");
        let sess = if sessions_known { p.sessions.to_string() } else { "?".into() };
        out += &format!(
            "<div class=\"livecard\" data-last=\"{}\" data-sessions=\"{sess}\"><div class=\"lc-top\"><span class=\"dot\"></span><b>{}</b>\
             <span class=\"st st-working\">{}</span><span class=\"st st-open\">{}</span><span class=\"st st-idle\">{}</span></div>\
             {}<div class=\"lc-last\">{}</div><div class=\"lc-meta\"><span class=\"ago\" data-time=\"{}\"></span> · {}</div></div>",
            esc(at), esc(&p.name),
            t("Working", "กำลังทำงาน"), t("Session open, idle", "เปิด session อยู่ ยังไม่มีกิจกรรม"), t("Not running", "ไม่ได้ทำงาน"),
            p.live.iter().map(live_line).collect::<String>(),
            last.map(ev_t).unwrap_or_else(|| t("No activity yet", "ยังไม่มีกิจกรรม")),
            esc(at),
            t(&format!("{sess} open session(s)"), &format!("เปิดอยู่ {sess} session")));
    }
    out + "</div>"
}

/// The overview page (v0.5.49): see `home.rs`.
pub(crate) fn overview(projects: &[Project], sessions_known: bool, team_error: bool) -> String {
    crate::home::home_view_with(projects, sessions_known, team_error)
}

/// Every chart and the models table across `projects` (the Stats tab since v0.5.49).
pub(crate) fn overview_charts(projects: &[Project]) -> String {
    let all: Vec<&Project> = projects.iter().collect();
    let tasks: Vec<&Task> = projects.iter().flat_map(|p| p.tasks.iter()).collect();
    let status = status_slices(&tasks);
    let mut agents: BTreeMap<String, usize> = BTreeMap::new();
    for p in projects {
        for (k, v) in &p.agents { *agents.entry(k.clone()).or_default() += v; }
    }
    let ag: Vec<Bar> = sorted(agents).into_iter().map(|(k, v)| Bar { en: k.clone(), th: k, value: v }).collect();
    let mut out = String::from("<section class=\"charts\">");
    out += &donut("pie", ("Task status", "สถานะของงาน"), &status);
    out += &stacked_projects(&all);
    out += &daily_by_project(&all);
    out += &approvals_line(&all);
    out += &hbars("users", ("AI team usage", "การเรียกใช้ทีม AI"), &ag, "var(--c2)");
    out += &heatmap(&all);
    out += &token_charts(&all);
    out += "</section>";
    out + &model_table(&all)
}

/// A project's page (v0.5.49): see `project_page.rs`. `i` is its index in the dashboard.
pub(crate) fn project_view(p: &Project, i: usize, sessions_known: bool) -> String {
    crate::project_page::project_page(p, i, sessions_known)
}

/// `<option>`s of the project picker. `<option>` cannot hold markup, so options carry both
/// texts and the script picks one.
pub(crate) fn psel_options(projects: &[Project]) -> String {
    let mut o = String::from("<option value=\"all\" data-en=\"All projects (overview)\" data-th=\"ภาพรวมทุกโครงการ\">All projects (overview)</option>");
    for (i, p) in projects.iter().enumerate() {
        let open = p.open();
        let (en, th) = (format!("{} · {open} in progress", p.name), format!("{} · ระหว่างดำเนินการ {open} งาน", p.name));
        o += &format!("<option value=\"p{i}\" data-en=\"{}\" data-th=\"{}\">{}</option>", esc(&en), esc(&th), esc(&en));
    }
    o
}

pub(crate) fn dashboard(projects: &[Project], sessions_known: bool, team_error: bool) -> String {
    // `#psel` holds the project page on show; Office and live updates read it (hidden since v0.5.49).
    let mut out = format!("<select id=\"psel\" hidden aria-label=\"Select a project\">{}</select>", psel_options(projects));
    out += &format!("<div class=\"pview on\" id=\"all\">{}</div>", overview(projects, sessions_known, team_error));
    for (i, p) in projects.iter().enumerate() {
        out += &format!("<div class=\"pview\" id=\"p{i}\">{}</div>", project_view(p, i, sessions_known));
    }
    out
}

/// The header's one-line note: when, how many projects, where from.
pub(crate) fn meta_html(d: &app::Dashboard, data_label: &str, watch: Option<u64>) -> String {
    let (n, stamp) = (d.projects.len(), &d.generated_at);
    t(&format!("Generated {stamp} · {n} projects · Source {}{}", data_label,
               watch.map(|m| format!(" · regenerated every {m} min")).unwrap_or_default()),
      &format!("จัดทำเมื่อ {stamp} · {n} โครงการ · แหล่งข้อมูล {}{}", data_label,
               watch.map(|m| format!(" · สร้างใหม่ทุก {m} นาที")).unwrap_or_default()))
}


/// How the page will be delivered: a file (optionally regenerated every N minutes) or the live server.
pub enum PageMode {
    File { watch: Option<u64> },
    Live,
}

/// The whole page: header, dashboard, office, manual and settings. `token` (live mode only) goes
/// into `<meta name="uno-token">`, the page's proof for POST requests.
pub fn render_page(d: &app::Dashboard, m: &app::ports::ManualText, data_label: &str, mode: &PageMode, token: Option<&str>, settings: Option<&domain::Snapshot>) -> String {
    let watch = match mode { PageMode::File { watch } => *watch, PageMode::Live => None };
    let header = format!(
        "<header><h1>{}UNO <span class=\"ver\">dashboard v{VERSION}</span></h1><nav><button class=\"on\" data-v=\"dash\">{}{}</button><button data-v=\"stats\">{}{}</button><button data-v=\"office\">{}{}</button><button data-v=\"manual\">{}{}</button><button data-v=\"settings\">{}{}</button></nav>\
         <div class=\"hright\"><span id=\"liveflag\" class=\"pill-btn\" hidden title=\"uno-report --serve\"><i class=\"ld\"></i><span class=\"l-on\">{}</span><span class=\"l-off\">{}</span></span><span id=\"reloadflag\" class=\"pill-btn\" hidden>{}{}</span>\
         <div id=\"lang\" role=\"group\" aria-label=\"Language\"><button data-l=\"en\">EN</button><button data-l=\"th\">TH</button></div>\
         <button id=\"theme\" title=\"Theme\"><span class=\"m-auto\">{}{}</span><span class=\"m-light\">{}{}</span><span class=\"m-dark\">{}{}</span></button>\
         </div>\
         <div class=\"meta\" style=\"flex-basis:100%\">{}</div></header>",
        logo(26), icon("grid"), t("Dashboard", "แดชบอร์ด"), icon("bars"), t("Stats", "สถิติ"), icon("office"), t("Office", "ออฟฟิศ"), icon("book"), t("Manual", "คู่มือการใช้งาน"), icon("gear"), t("Settings", "ตั้งค่า"),
        t("Live", "สด"), t("Disconnected", "ขาดการเชื่อมต่อ"),
        icon("refresh"), "<span class=\"l-en\">Reload every <b class=\"n\"></b> min</span><span class=\"l-th\">โหลดใหม่ทุก <b class=\"n\"></b> นาที</span>",
        icon("auto"), t("Auto (by time)", "อัตโนมัติ (ตามเวลา)"), icon("sun"), t("Light", "โหมดสว่าง"), icon("moon"), t("Dark", "โหมดมืด"),
        meta_html(d, data_label, watch));
    let page = format!(
        "<!DOCTYPE html><html lang=\"en\" data-lang=\"en\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">\
         <title>UNO — Dashboard and Manual</title><script>{}{HEAD_JS}</script><style>{CSS}</style>{}{}</head><body>{header}\
         <main><div id=\"dash\" class=\"view on\">{}</div><div id=\"stats\" class=\"view\">{}</div><div id=\"office\" class=\"view\">{}</div><div id=\"manual\" class=\"view\">{}</div><div id=\"settings\" class=\"view\">{}</div></main><script>{JS}{SETTINGS_JS}{MANUAL_JS}</script>{}</body></html>",
        if matches!(mode, PageMode::Live) { "window.UNO_LIVE=true;" } else { "" },
        office_style(),
        match (mode, token) {
            (PageMode::Live, Some(t)) => format!("<meta name=\"uno-token\" content=\"{}\">", t.replace(|c: char| !c.is_ascii_alphanumeric(), "")),
            _ => String::new(),
        },
        dashboard(&d.projects, d.sessions_known, settings.is_some_and(|s| s.team_error)), crate::stats::stats_view(&d.projects), office_page(&d.projects.iter().collect::<Vec<_>>()), manual_html(m), crate::settings_view::settings_view_with_team(settings, mode, token, &d.projects),
        if matches!(mode, PageMode::Live) { format!("<script>{LIVE_JS}</script>") } else { String::new() });
    if matches!(mode, PageMode::Live) { page } else { crate::tests_tab::without_shot_names(page) }
}


#[cfg(test)]
mod ledger_tests {
    use super::*;

    fn d(task: &str, rule: &str, status: &str, reason: &str) -> Deliverable {
        Deliverable { task: task.into(), id: "L1".into(), rule: rule.into(), status: status.into(), reason: reason.into() }
    }

    #[test]
    fn rule_names_cover_the_redesign_rules() {
        for code in ["lead-one-command", "lead-read-only", "member-scope", "preview-shell", "browser-host", "danger"] {
            let (en, th) = rule_names(code);
            assert_ne!(en, code, "{code} has no English name");
            assert_ne!(th, code, "{code} has no Thai name");
        }
    }

    #[test]
    fn ledger_cell_counts_and_translates() {
        let items = [d("T1", "mu-code", "done", ""), d("T1", "gamma-ui", "conditionally-complete", "no-preview"),
                     d("T1", "lambda-adr", "dropped", "out-of-scope")];
        let refs: Vec<&Deliverable> = items.iter().collect();
        let cell = ledger_cell(&refs);
        assert!(cell.contains("1/3 done · no preview to check: 1 · dropped: 1"), "{cell}");
        assert!(cell.contains("เสร็จ 1/3 · ไม่มี preview ให้ตรวจ 1 · ตัดออก 1"), "{cell}");
        assert_eq!(ledger_cell(&[]), "", "no ledger, empty cell");
    }

    #[test]
    fn open_deliverables_lists_only_open_items_of_open_tasks() {
        let p = Project {
            tasks: vec![Task { id: "T1".into(), title: "a".into(), status: "in-review".into(), ..Default::default() },
                        Task { id: "T2".into(), title: "b".into(), status: "done".into(), ..Default::default() }],
            deliverables: vec![d("T1", "gamma-ui", "conditionally-complete", "no-preview"), d("T1", "mu-code", "done", ""),
                               d("T2", "theta-docs", "incomplete", "login-needed")],
            ..Default::default()
        };
        let html = open_deliverables(&p);
        assert!(html.contains(">Gamma<") && html.contains("no preview to check") && html.contains("s-blocked"), "{html}");
        assert!(!html.contains("mu-code") && !html.contains("theta-docs"), "done items and done tasks stay out");
        assert_eq!(open_deliverables(&Project::default()), "", "no ledger, no section");
        // since v0.5.49 the open subtasks are a "Needs attention" row on the overview
        let home = crate::home::home_view(std::slice::from_ref(&p), true);
        assert!(home.contains("T1: 1 subtask not done"), "{home}");
        let none = crate::home::home_view(&[Project { name: "e".into(), ..Default::default() }], true);
        assert!(!none.contains("subtask not done") && !none.contains("subtasks not done"), "no row without ledgers");
    }

    #[test]
    fn token_tile_and_charts_appear_only_with_data() {
        use domain::AuditRecord;
        assert_eq!(compact(999), "999");
        assert_eq!(compact(12_345), "12K");
        assert_eq!(compact(1_234_567), "1.2M");
        let kpi = |p: &Project| crate::home::home_view(std::slice::from_ref(p), true);
        assert!(kpi(&Project::default()).contains("<b>—</b>"), "no tokens yet");
        assert_eq!(token_charts(&[&Project::default()]), "");
        let mut p = Project::default();
        p.apply(&AuditRecord { action: "tokens".into(), time: "2026-01-02T03:04:05+00:00".into(), name: "uno".into(), tokens: [1000, 2000, 7000, 0], ..Default::default() });
        p.finish();
        let k = kpi(&p);
        assert!(k.contains("<b>3.0K</b>") && k.contains("cache 87%"), "{k}");
        let ch = token_charts(&[&p]);
        assert!(ch.contains("Tokens by member") && ch.contains("Tokens by day") && ch.contains("2026-01-02"), "{ch}");
    }

    fn model_project(name: &str, member_model: &str) -> Project {
        use domain::AuditRecord;
        let mut p = Project { name: name.into(), ..Default::default() };
        let tk = |n: &str, m: &str| AuditRecord { action: "tokens".into(), time: "2026-01-02T03:04:05+00:00".into(), session: "s1".into(),
                                                  name: n.into(), model: m.into(), tokens: [3000, 0, 0, 0], ..Default::default() };
        p.apply(&tk("core:developer", member_model));
        p.apply(&tk("uno", "claude-opus-5-5"));
        p.finish();
        p
    }

    #[test]
    fn model_table_tile_and_chart_show_mismatches_only_with_data() {
        assert_eq!(model_table(&[&Project::default()]), "");
        let ok = model_project("a", "claude-opus-5-5");
        assert!(!crate::home::home_view(std::slice::from_ref(&ok), true).contains("used another model"), "nothing when every model fits");
        let bad = model_project("b", "qwen3.8:27b");
        assert!(crate::home::home_view(std::slice::from_ref(&bad), true).contains("Mu used another model (qwen3.8:27b)"));
        let tb = model_table(&[&bad]);
        assert!(tb.contains("qwen3.8:27b") && tb.contains("Mismatch") && tb.contains("ไม่ตรง") && tb.contains(">Mu<"), "{tb}");
        assert!(tb.contains("Sets the session"), "Uno's row is not judged: {tb}");
        assert!(token_charts(&[&bad]).contains("Tokens by model"));
        let both = model_table(&[&bad, &model_project("c", "qwen3.8:27b")]);
        assert_eq!(both.matches(">qwen3.8:27b<").count(), 1, "same member and model across projects is one row: {both}");
        assert!(both.contains(">6<"), "tokens add up (thousands): {both}");
    }

    fn queue_project() -> Project {
        let row = |id: &str, prio: &str, deps: &[&str], status: &str| Task {
            id: id.into(), title: format!("task {id}"), status: status.into(), priority: prio.into(),
            depends_on: deps.iter().map(|d| d.to_string()).collect(), ..Default::default() };
        let mut p = Project { name: "q".into(), tasks: vec![row("T4", "P3", &[], "ready"), row("T9", "P1", &["T5"], "ready"),
                                                            row("T5", "", &["T4"], "proposed"), row("T6", "P2", &[], "ready")],
                              ..Default::default() };
        p.finish();
        p
    }

    #[test]
    fn queue_section_numbers_groups_and_explains() {
        let p = queue_project();
        let q = crate::project_page::project_page(&p, 0, true);
        assert!(q.contains("Up next") && q.contains("คิวงาน"), "{q}");
        let (t4, t6) = (q.find(">T4<").unwrap(), q.find(">T6<").unwrap());
        assert!(t4 < t6, "T4 is raised to P1 so it comes before T6 (P2): {q}");
        assert!(q.contains(">1.<") && q.contains("raised for T9") && q.contains("ยกขึ้นเพราะ T9 รออยู่"), "{q}");
        assert!(q.contains("waiting for T5") && q.contains("รอ T5"), "{q}");
        assert!(q.contains("Priority") && q.contains("ความสำคัญ") && q.contains(">P3<") && q.contains(">—<"), "{q}");
        assert!(crate::home::home_view(std::slice::from_ref(&p), true).contains("2 ready to start"));
        assert!(crate::home::home_view(&[Project { name: "e".into(), ..Default::default() }], true).contains("0 ready to start"));
    }
}
