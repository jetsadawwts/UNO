//! What UNO's own hooks refused often or crashed on (v0.5.63): items for "Needs attention", and the card
//! with a report to paste into Claude. Rules in `domain::trouble`; commands are never shown.

use domain::{Project, Trouble};

use crate::home::{Attn, AttnKind};
use crate::*;

type NewItem<'a> = dyn Fn(AttnKind, Option<&str>, String, String) -> Attn + 'a;

pub(crate) fn trouble_items(p: &Project, item: &NewItem<'_>) -> Vec<Attn> {
    p.troubles.iter().filter(|x| x.needs_look()).map(|x| {
        let (en, th) = if x.crash && !x.rule.starts_with("guard_") {
            // these hooks only record or remind; nothing went unchecked (v0.5.66)
            (format!("A hook of UNO crashed ({}): a number here may be missing, no guard was affected", x.rule),
             format!("hook {} ของ UNO พัง ตัวเลขบางอย่างอาจขาด แต่ไม่กระทบการตรวจ", x.rule))
        } else if x.crash {
            // starts with "A", so a crash sorts above the refusals
            (format!("A hook of UNO crashed ({}) and let calls through unchecked", x.rule), format!("hook {} ของ UNO พัง จึงปล่อยผ่านโดยไม่ได้ตรวจ", x.rule))
        } else {
            let (en, th) = rule_names(&x.rule);
            (format!("UNO refused {} calls in 7 days: {en}", x.count), format!("UNO บล็อกไป {} ครั้งใน 7 วัน: {th}", x.count))
        };
        item(AttnKind::Trouble, None, en, th)
    }).collect()
}

fn names(x: &Trouble) -> String {
    x.who.iter().cloned().collect::<Vec<_>>().join(", ")
}

/// Plain English text for Claude: what, how often, who, why, and where the full log is.
fn report(p: &Project) -> String {
    let mut out = format!("UNO trouble report\nProject: {} · hooks v{} · last 7 days\n", p.name, p.trouble_version);
    for x in &p.troubles {
        let what = if x.crash { format!("CRASH {}", x.rule) } else { format!("refused by {}", x.rule) };
        out += &format!("- {what}: {}x", x.count);
        for (label, v) in [("who", names(x)), ("last", x.last.clone()), ("reason", x.reason.clone())] {
            if !v.is_empty() {
                out += &format!(" · {label}: {v}");
            }
        }
        out.push('\n');
    }
    out + &format!("Full lines: ~/UNO/data/{}/audit.log\n", p.name)
}

/// Every refusal and crash of the last week; empty when there is none.
pub(crate) fn trouble_card(p: &Project) -> String {
    if p.troubles.is_empty() {
        return String::new();
    }
    let mut out = format!("<details class=\"card trouble\" data-k=\"trouble-{}\" open><summary>{}</summary><p class=\"muted\">{}</p>\
                           <div class=\"tablebox\"><table><thead><tr><th>{}</th><th>{}</th><th>{}</th><th>{}</th></tr></thead><tbody>",
        esc(&p.name), t("What UNO's hooks stopped", "สิ่งที่ hook ของ UNO บล็อก"),
        t(&format!("Hooks v{}, last 7 days. Many refusals by one rule: the rule is wrong, or a member keeps trying.", p.trouble_version),
          &format!("hook v{} ย้อนหลัง 7 วัน ถ้ากฎเดียวบล็อกบ่อย แปลว่ากฎผิด หรือสมาชิกทำซ้ำ", p.trouble_version)),
        t("Rule", "กฎ"), t("Times", "ครั้ง"), t("Who", "ใคร"), t("Latest reason", "เหตุผลล่าสุด"));
    for x in &p.troubles {
        let (en, th) = if x.crash { (format!("Hook crashed: {}", x.rule), format!("hook พัง: {}", x.rule)) } else { rule_names(&x.rule) };
        out += &format!("<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>", t(&en, &th), x.count, esc(&names(x)), esc(&x.reason));
    }
    out + &format!("</tbody></table></div><button class=\"back copyrep\"><span class=\"todo\">{}</span><span class=\"done\">{}</span></button><pre>{}</pre></details>",
                   t("Copy the report for Claude", "คัดลอกรายงานให้ Claude"), t("Copied", "คัดลอกแล้ว"), esc(&report(p)))
}

#[cfg(test)]
mod tests {
    use super::*;
    use domain::AuditRecord;

    fn project(blocks: usize, crash: bool) -> Project {
        let mut p = Project { name: "chat<app>".into(), ..Default::default() };
        let rec = |action: &str, rule: &str| AuditRecord { time: "2026-12-25T00:00:00+00:00".into(), session: "s".into(), action: action.into(), rule: rule.into(),
            version: if action == "blocked" { String::new() } else { "0.5.63".into() }, name: "core:developer".into(),
            command: "grep SECRET-HN".into(), reason: "UNO: 'SECRET-PATH' belongs to <b>".into(), ..Default::default() };
        p.apply(&rec("session-start", ""));
        for _ in 0..blocks { p.apply(&rec("blocked", "linked")); }
        if crash { p.apply(&rec("hook-error", "guard_plan")); }
        p.finish();
        p.judge_troubles(None);
        p
    }

    #[test]
    fn home_shows_frequent_refusals_and_every_crash_and_opens_the_card() {
        let few = project(4, false);
        assert!(!crate::home::home_view(std::slice::from_ref(&few), true).contains("UNO refused"));
        let h = crate::home::home_view(&[project(5, true)], true);
        assert!(h.contains("UNO refused 5 calls in 7 days: Linked project") && h.contains("UNO บล็อกไป 5 ครั้งใน 7 วัน"), "{h}");
        assert!(h.find("crashed (guard_plan)").unwrap() < h.find("UNO refused 5").unwrap() && h.contains("data-tab=\"stats\" data-open=\"trouble-chat&lt;app&gt;\""));
    }

    #[test]
    fn card_lists_all_and_its_report_holds_no_command_and_no_quoted_word() {
        let c = trouble_card(&project(1, true));
        assert!(c.contains("data-k=\"trouble-chat&lt;app&gt;\" open") && c.contains(">Mu<") && c.contains("Copy the report for Claude"));
        assert!(c.contains("- CRASH guard_plan: 1x · who: Mu") && c.contains("- refused by linked: 1x") && c.contains("hooks v0.5.63"), "{c}");
        assert!(!c.contains("SECRET") && !c.contains("<b>"), "{c}");
        assert_eq!(trouble_card(&Project::default()), "");
        let mut p = project(0, true);
        p.troubles[0].rule = "trace_heartbeat".into();
        let h = crate::home::home_view(&[p], true);
        assert!(h.contains("no guard was affected") && !h.contains("unchecked"), "{h}");
        assert!(crate::project_page::project_page(&project(1, false), 0, true).contains("trouble-chat"));
    }
}
