//! A project's page (v0.5.49): header, Tasks and Stats tabs.

use domain::{Event, Project, Task, DONE, DROPPED};

use crate::home::{attention_at, attention_card, kpi, kpi_more, live_status, origin_badge, queue_row, recent_card};
use crate::views::{activity_panel, ledger_cell, model_table, open_deliverables, prio_pill, token_charts};
use crate::*;

/// Which task filter a status belongs to: `queue` (ready, proposed), `closed` (done, merged, dropped), else `open`.
fn group(status: &str) -> &'static str {
    if status == "ready" || status == "proposed" {
        "queue"
    } else if DONE.contains(&status) || DROPPED.contains(&status) {
        "closed"
    } else {
        "open"
    }
}

fn tasks_section(p: &Project) -> String {
    let count = |g: &str| p.tasks.iter().filter(|t| group(&t.status) == g).count();
    let mut out = format!("<section class=\"tasks\"><div class=\"tasks-head\"><h2>{}</h2><div class=\"chips\" role=\"group\" aria-label=\"Filter tasks\">",
                          t("All tasks", "งานทั้งหมด"));
    for (f, en, th, n) in [("all", "All", "ทั้งหมด", p.tasks.len()), ("open", "Not closed", "ยังไม่ปิด", count("open") + count("queue")),
                           ("queue", "In queue", "ในคิว", count("queue")), ("closed", "Closed", "ปิดแล้ว", count("closed"))] {
        out += &format!("<button class=\"tf{}\" data-tf=\"{f}\" aria-pressed=\"{}\">{}</button>", if f == "all" { " on" } else { "" }, f == "all",
                        t(&format!("{en} {n}"), &format!("{th} {n}")));
    }
    out += &format!("</div></div><div class=\"tablebox\"><table><thead><tr><th>{}</th><th>{}</th><th>{}</th><th>{}</th><th>{}</th></tr></thead><tbody>",
                    t("Task ID", "รหัส"), t("Priority", "ความสำคัญ"), t("Status", "สถานะ"), t("Description", "รายละเอียดงาน"), t("Deliverables", "งานย่อย"));
    if p.tasks.is_empty() {
        out += &format!("<tr><td colspan=\"5\" class=\"muted\">{}</td></tr>", t("No tasks yet", "ยังไม่มีงาน"));
    }
    for task in &p.tasks {
        let (en, th) = status_names(&task.status);
        out += &format!("<tr data-g=\"{}\"><td>{}</td><td>{}</td><td><span class=\"pill s-{}\">{}</span></td><td>{}{}</td><td>{}</td></tr>",
                        group(&task.status), esc(&task.id), prio_pill(&task.priority), esc(&task.status), t(&en, &th),
                        esc(&short(&task.title, 160)), origin_badge(&task.origin), ledger_cell(&p.deliverables_of(&task.id)));
    }
    out + "</tbody></table></div></section>"
}

pub(crate) fn stats(p: &Project) -> String {
    let tasks: Vec<&Task> = p.tasks.iter().collect();
    let status = status_slices(&tasks);
    let bl: Vec<Bar> = sorted(p.blocked.clone()).into_iter()
        .map(|(k, v)| { let (en, th) = rule_names(&k); Bar { en, th, value: v } }).collect();
    let ag: Vec<Bar> = sorted(p.agents.clone()).into_iter().map(|(k, v)| Bar { en: k.clone(), th: k, value: v }).collect();
    let mut out = String::from("<section class=\"charts\">");
    out += &donut("pie", ("Task status", "สถานะของงาน"), &status);
    out += &hbars("ban", ("Blocked actions by rule", "การดำเนินการที่ถูกระงับ แยกตามกฎ"), &bl, "var(--c3)");
    out += &hbars("users", ("AI team usage", "การเรียกใช้ทีม AI"), &ag, "var(--c2)");
    out += &approvals_line(&[p]);
    out += &daily_by_project(&[p]);
    out += &token_charts(&[p]);
    out += "</section>";
    out + &model_table(&[p])
}

/// The page of project `i`: header, then the Tasks tab (shown) and the Stats tab.
pub(crate) fn project_page(p: &Project, i: usize, sessions_known: bool) -> String {
    let (done, total) = (p.count_status(DONE), p.tasks.len());
    let live_total = total - p.count_status(DROPPED);
    let pct = (done * 100).checked_div(live_total).unwrap_or(0);
    let mut out = format!(
        "<div class=\"phead\"><button class=\"back\" data-p=\"all\">{}{}</button><div class=\"ph-main\"><div class=\"ph-title\"><h1>{}</h1>{}</div>\
         <p class=\"muted\">{}</p></div><div class=\"ph-prog\"><small>{}</small><span class=\"prog\"><span class=\"progfill\" style=\"width:{pct}%\"></span></span></div></div>",
        icon("back"), t("All projects", "ทุกโครงการ"), esc(&p.name), live_status(p, sessions_known), period(p),
        t(&format!("Done {done} of {total}"), &format!("เสร็จ {done} จาก {total}")));
    out += &activity_panel(&[p], sessions_known);
    out += &format!("<div class=\"ptabs\" role=\"tablist\"><button class=\"ptab on\" role=\"tab\" data-t=\"work\" aria-selected=\"true\">{}</button>\
                     <button class=\"ptab\" role=\"tab\" data-t=\"tests\" aria-selected=\"false\" tabindex=\"-1\">{}</button>\
                     <button class=\"ptab\" role=\"tab\" data-t=\"stats\" aria-selected=\"false\" tabindex=\"-1\">{}</button></div>", t("Tasks", "งาน"), t("Tests", "ผลเทส"), t("Stats", "สถิติ"));

    out += "<div class=\"tp on\" role=\"tabpanel\" data-tp=\"work\"><div class=\"hcols\"><div class=\"hmain\">";
    let mine = attention_at(i, p);
    out += &attention_card(&mine.iter().collect::<Vec<_>>(), false, &format!("p{i}"));
    out += &format!("<section class=\"card\"><h2>{}</h2>", t("Up next", "คิวงาน"));
    if p.queue.is_empty() {
        out += &format!("<p class=\"muted\">{}</p>", t("No ready or proposed tasks.", "ไม่มีงานที่พร้อมเริ่มหรือรออนุมัติ"));
    }
    out += &p.queue.iter().enumerate().map(|(n, q)| queue_row(n + 1, q, None)).collect::<String>();
    out += "</section></div><aside class=\"hside\">";
    out += &format!("<section class=\"card kpis\">{}{}{}{}{}</section>",
                    kpi(&p.open().to_string(), "In progress", "กำลังทำ"), kpi(&p.approvals.to_string(), "Approved plans", "แผนอนุมัติ"),
                    kpi(&p.blocked_total().to_string(), "Blocked", "ถูกระงับ"), kpi(&p.reviews().to_string(), "Security reviews", "ตรวจความปลอดภัย"), kpi_more(&[p]));
    let events: Vec<(&str, &Event)> = p.recent.iter().take(25).map(|e| (p.name.as_str(), e)).collect();
    out += &recent_card(&events, false, &format!("p{i}"));
    out += "</aside></div>";
    out += &tasks_section(p);
    out += &open_deliverables(p);
    out += "</div>";
    out += &format!("<div class=\"tp\" role=\"tabpanel\" data-tp=\"tests\">{}</div>", crate::tests_tab::tests_tab(p, i));
    // The charts live once, in the Stats view's block for this project; the page copies them in when shown.
    out + &format!("<div class=\"tp\" role=\"tabpanel\" data-tp=\"stats\">{}<div class=\"stats-src\" data-src=\"p{i}\"></div></div>", crate::trouble::trouble_card(p))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::home::tests::{sample, task};
    use domain::Project;

    #[test]
    fn header_numbers_and_tabs() {
        let ps = sample();
        let h = project_page(&ps[0], 0, true);
        assert!(h.contains("class=\"back\" data-p=\"all\"") && h.contains("All projects"));
        assert!(h.contains("Done 0 of 4") && h.contains("เสร็จ 0 จาก 4"), "progress");
        for want in ["In progress", "Approved plans", "Blocked", "Security reviews"] {
            assert!(h.contains(want), "missing {want}");
        }
        assert!(h.contains("data-t=\"work\"") && h.contains("data-t=\"stats\"") && h.contains("data-tp=\"work\"") && h.contains("data-tp=\"stats\""));
    }

    #[test]
    fn status_chart_has_one_slice_per_label_and_names_open() {
        let mut p = Project { name: "x".into(), tasks: vec![task("T1", "done", ""), task("T2", "merged", ""), task("T3", "open", "")], ..Default::default() };
        p.finish();
        let s = stats(&p);
        assert_eq!(s.matches("Completed · 2").count(), 1, "done and merged are one slice");
        assert!(!s.contains("Completed · 1"), "no second Completed slice");
        assert!(s.contains("Open · 1") && s.contains("เปิดอยู่ · 1"), "open has a name in both languages");
    }

    #[test]
    fn every_task_row_has_its_filter_group() {
        let mut p = Project { name: "x".into(), tasks: vec![task("T1", "in-progress", ""), task("T2", "ready", "P1"), task("T3", "proposed", ""),
                                                               task("T4", "done", ""), task("T5", "merged", ""), task("T6", "dropped", "")],
                              ..Default::default() };
        p.finish();
        let h = project_page(&p, 0, true);
        for (id, g) in [("T1", "open"), ("T2", "queue"), ("T3", "queue"), ("T4", "closed"), ("T5", "closed"), ("T6", "closed")] {
            assert!(h.contains(&format!("<tr data-g=\"{g}\"><td>{id}</td>")), "{id} → {g}");
        }
        for f in ["all", "open", "queue", "closed"] {
            assert!(h.contains(&format!("data-tf=\"{f}\"")), "filter {f}");
        }
    }

    #[test]
    fn stats_tab_holds_the_project_charts_and_attention_is_this_projects_only() {
        let ps = sample();
        let h = project_page(&ps[1], 1, true);
        let stats = crate::stats::stats_view(&ps);
        let stats = stats.split("data-proj=\"p1\"").nth(1).unwrap();
        for want in ["Task status", "Blocked actions by rule", "AI team usage"] {
            assert!(stats.contains(want), "stats missing {want}");
        }
        assert!(h.contains("T8 waits for your approval") && !h.contains("T1 is escalated"), "only b's items");
    }

    #[test]
    fn attention_rows_here_are_not_links_back_to_this_page() {
        let h = project_page(&sample()[0], 0, true);
        assert!(h.contains("class=\"att\"") && !h.contains("data-go="), "rows are plain text on the project page");
    }

    #[test]
    fn tabs_and_filters_carry_aria_state() {
        let h = project_page(&sample()[0], 0, true);
        assert!(h.contains("data-t=\"work\" aria-selected=\"true\"") && h.contains("data-t=\"stats\" aria-selected=\"false\""));
        assert!(h.contains("role=\"tabpanel\" data-tp=\"work\"") && h.contains("role=\"tabpanel\" data-tp=\"stats\""));
        assert!(h.contains("data-tf=\"all\" aria-pressed=\"true\"") && h.contains("data-tf=\"open\" aria-pressed=\"false\""));
    }

    #[test]
    fn stats_tab_borrows_the_charts_from_the_stats_view_instead_of_a_copy() {
        let h = project_page(&sample()[0], 0, true);
        let stats = h.split("data-tp=\"stats\"").nth(1).unwrap();
        assert!(stats.contains("data-src=\"p0\"") && !stats.contains("<figure"), "filled by the page from #stats, not rendered twice");
    }
}
