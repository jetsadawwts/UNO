//! The manual tab: a side menu ("What do you want to do?" jobs, then all topics) and one panel per item,
//! English and Thai. A manual with no `## ` headings is shown as one page, as before v0.5.56.
use app::ports::ManualText;

use crate::{esc, md_to_html, parse_manual, t, ManualDoc};

/// Which language slot is being rendered: its menu labels and the `data-k` prefix of its details.
#[derive(Clone, Copy)]
enum Lang {
    En,
    Th,
}

impl Lang {
    fn code(self) -> &'static str {
        match self { Lang::En => "en", Lang::Th => "th" }
    }
    fn jobs(self) -> &'static str {
        match self { Lang::En => "What do you want to do?", Lang::Th => "อยากทำอะไร?" }
    }
    fn topics(self) -> &'static str {
        match self { Lang::En => "All topics", Lang::Th => "หัวข้อทั้งหมด" }
    }
    fn search(self) -> &'static str {
        match self { Lang::En => "Search the manual", Lang::Th => "ค้นหาในคู่มือ" }
    }
    fn menu(self) -> &'static str {
        match self { Lang::En => "Manual", Lang::Th => "คู่มือ" }
    }
}

/// A heading's Markdown as inline HTML (`code`, *emphasis*, links); text that is not one plain paragraph is escaped as is.
fn inline(s: &str) -> String {
    let h = md_to_html(s);
    match h.trim_end().strip_prefix("<p>").and_then(|r| r.strip_suffix("</p>")) {
        Some(inner) if !inner.contains("<p>") => inner.to_string(),
        _ => esc(s),
    }
}

/// The same, without tags: for `<option>` text, where HTML is not allowed.
fn plain(s: &str) -> String {
    let mut out = String::new();
    let mut in_tag = false;
    for c in inline(s).chars() {
        match c {
            '<' => in_tag = true,
            '>' if in_tag => in_tag = false,
            _ if !in_tag => out.push(c),
            _ => {}
        }
    }
    out
}

fn render(md: &str, lang: Lang) -> String {
    let d = parse_manual(md);
    if !d.structured {
        return md_to_html(md);
    }
    let mut nav = format!("<input type=\"search\" class=\"man-q\" placeholder=\"{0}\" aria-label=\"{0}\">", esc(lang.search()));
    let mut sel = String::new();
    let mut panels = String::new();
    let items = |name: &str, list: Vec<(&str, &str)>, nav: &mut String, sel: &mut String| {
        if list.is_empty() {
            return;
        }
        nav.push_str(&format!("<div class=\"man-g\">{}</div>", esc(name)));
        sel.push_str(&format!("<optgroup label=\"{}\">", esc(name)));
        for (id, title) in list {
            nav.push_str(&format!("<button type=\"button\" class=\"man-i\" data-target=\"{}\">{}</button>", esc(id), inline(title)));
            sel.push_str(&format!("<option value=\"{}\">{}</option>", esc(id), plain(title)));
        }
        sel.push_str("</optgroup>");
    };
    items(lang.jobs(), d.jobs.iter().map(|j| (j.id.as_str(), j.title.as_str())).collect(), &mut nav, &mut sel);
    items(lang.topics(), d.topics.iter().map(|t| (t.id.as_str(), t.title.as_str())).collect(), &mut nav, &mut sel);
    for j in &d.jobs {
        let link = j.link.as_ref().map(|(id, label)| format!("<a class=\"man-go\" href=\"#{}\">→ {}</a>", esc(id), inline(label))).unwrap_or_default();
        panels.push_str(&format!("<section class=\"man-p\" data-panel=\"{}\"><h2>{}</h2>{}{}</section>", esc(&j.id), inline(&j.title), j.body_html, link));
    }
    for tp in &d.topics {
        let mut details = String::new();
        for (n, (summary, body)) in tp.details.iter().enumerate() {
            details.push_str(&format!(
                "<details data-k=\"m-{}-{}-{}\"><summary>{}</summary><div class=\"man-d\">{}</div></details>",
                lang.code(), esc(&tp.id), n + 1, inline(summary), body
            ));
        }
        panels.push_str(&format!("<section class=\"man-p\" data-panel=\"{}\"><h2>{}</h2>{}{}</section>", esc(&tp.id), inline(&tp.title), tp.short_html, details));
    }
    format!(
        "<div class=\"man\">{4}<div class=\"man-row\"><div class=\"man-nav\" role=\"navigation\" aria-label=\"{0}\">{1}</div><select class=\"man-sel\" aria-label=\"{0}\">{2}</select><div class=\"man-main\">{3}</div></div></div>",
        esc(lang.menu()), nav, sel, panels, header(&d)
    )
}

fn header(d: &ManualDoc) -> String {
    format!("<div class=\"man-h\"><h1>{}</h1>{}</div>", esc(&d.title), d.intro_html)
}

/// Both languages, each shown by CSS for its `data-lang`; a missing one falls back to the other.
pub fn manual_html(m: &ManualText) -> String {
    let (en_md, th_md) = match (m.en.as_deref(), m.th.as_deref()) {
        (Some(e), Some(t)) => (e, t),
        (Some(e), None) => (e, e),
        (None, Some(t)) => (t, t),
        (None, None) => {
            return format!("<p class=\"muted\">{}</p>",
                t(&format!("No manual found at {} — add manual.md there and run again.", m.location),
                  &format!("ไม่พบคู่มือที่ {} — วางไฟล์ manual.md ไว้แล้วรันใหม่", m.location)));
        }
    };
    format!("<div class=\"l-en\">{}</div><div class=\"l-th\">{}</div>", render(en_md, Lang::En), render(th_md, Lang::Th))
}
