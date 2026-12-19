//! The manual's Markdown, split into jobs ("What do you want to do?") and topics.
use std::collections::HashSet;

use pulldown_cmark::{html, Options, Parser};

/// One manual, in one language.
pub struct ManualDoc {
    pub title: String,
    /// Text before the first `## ` (or the whole page when `structured` is false), as HTML.
    pub intro_html: String,
    pub jobs: Vec<Job>,
    pub topics: Vec<Topic>,
    /// False when the text has no `## ` heading: show it as one page, as before v0.5.56.
    pub structured: bool,
}

/// A `###` under the jobs section: steps, an optional note, and a link to its full topic.
pub struct Job {
    pub id: String,
    pub title: String,
    pub body_html: String,
    /// (target id, label) from a last line `→ [label](#id)`, kept only when the id exists.
    pub link: Option<(String, String)>,
}

/// A `##` section: the short part, then each `###` as (summary, body HTML).
pub struct Topic {
    pub id: String,
    pub title: String,
    pub short_html: String,
    pub details: Vec<(String, String)>,
}

const JOBS_TH: &str = "อยากทำอะไร?";
const JOBS_EN: &str = "What do you want to do?";

/// Markdown → HTML (tables, task lists, strikethrough); blockquotes get `warn` (text starts with ⚠) or `note`.
pub fn md_to_html(md: &str) -> String {
    let mut opts = Options::empty();
    opts.insert(Options::ENABLE_TABLES);
    opts.insert(Options::ENABLE_TASKLISTS);
    opts.insert(Options::ENABLE_STRIKETHROUGH);
    let mut s = String::new();
    html::push_html(&mut s, Parser::new_ext(md, opts));
    s.replace("<blockquote>\n<p>⚠", "<blockquote class=\"warn\">\n<p>⚠")
        .replace("<blockquote>", "<blockquote class=\"note\">")
}

/// A heading's text and its `{#id}` when the id is valid (`[a-z0-9-]+`); an invalid one stays in the text.
fn split_id(text: &str) -> (String, Option<String>) {
    let t = text.trim();
    if let Some(open) = t.rfind(" {#") {
        if t.ends_with('}') {
            let id = &t[open + 3..t.len() - 1];
            if !id.is_empty() && id.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'-') {
                return (t[..open].trim_end().to_string(), Some(id.to_string()));
            }
        }
    }
    (t.to_string(), None)
}

fn is_fence(line: &str) -> bool {
    let s = line.trim_start();
    s.starts_with("```") || s.starts_with("~~~")
}

/// Splits `lines` at headings that start with `marker` (e.g. "## "), ignoring lines inside code fences.
/// Returns the lines before the first heading and each (heading text, body lines).
fn split_at<'a>(lines: &[&'a str], marker: &str) -> (Vec<&'a str>, Vec<(String, Vec<&'a str>)>) {
    let mut head = Vec::new();
    let mut parts: Vec<(String, Vec<&'a str>)> = Vec::new();
    let mut fence = false;
    for &l in lines {
        if is_fence(l) {
            fence = !fence;
        } else if !fence && l.starts_with(marker) {
            parts.push((l[marker.len()..].to_string(), Vec::new()));
            continue;
        }
        match parts.last_mut() {
            Some((_, body)) => body.push(l),
            None => head.push(l),
        }
    }
    (head, parts)
}

/// `→ [label](#id)` → (id, label).
fn job_link(line: &str) -> Option<(String, String)> {
    let rest = line.trim().strip_prefix("→ [")?;
    let (label, tail) = rest.split_once("](#")?;
    let id = tail.strip_suffix(')')?;
    Some((id.to_string(), label.to_string()))
}

/// The heading's own id when it is free, else `<prefix>-<n>` with the first `n` (from `pos`) that no
/// heading uses or claims (`reserved` holds every valid `{#id}` in the file).
fn take_id(want: Option<String>, prefix: &str, pos: usize, used: &mut HashSet<String>, reserved: &HashSet<String>) -> String {
    let id = match want {
        Some(id) if !used.contains(&id) => id,
        _ => (pos..).map(|n| format!("{prefix}-{n}")).find(|c| !used.contains(c) && !reserved.contains(c)).unwrap_or_default(),
    };
    used.insert(id.clone());
    id
}

pub fn parse_manual(md: &str) -> ManualDoc {
    let lines: Vec<&str> = md.lines().collect();
    let (head, sections) = split_at(&lines, "## ");
    let (pre, title_part) = split_at(&head, "# ");
    let title = title_part.first().map(|(t, _)| t.trim().to_string()).unwrap_or_default();
    if sections.is_empty() {
        return ManualDoc { title, intro_html: md_to_html(md), jobs: vec![], topics: vec![], structured: false };
    }
    let mut intro: Vec<&str> = pre;
    if let Some((_, body)) = title_part.first() {
        intro.extend(body.iter().copied());
    }
    let mut reserved = HashSet::new();
    for (heading, body) in &sections {
        reserved.extend(split_id(heading).1);
        for (h, _) in split_at(body, "### ").1 {
            reserved.extend(split_id(&h).1);
        }
    }
    let mut used = HashSet::new();
    let mut jobs = Vec::new();
    let mut topics = Vec::new();
    for (heading, body) in &sections {
        let (name, id) = split_id(heading);
        let (short, subs) = split_at(body, "### ");
        if id.is_none() && (name == JOBS_TH || name == JOBS_EN) {
            intro.extend(short.iter().copied());
            for (h, b) in subs {
                let (jt, jid) = split_id(&h);
                let id = take_id(jid, "job", jobs.len() + 1, &mut used, &reserved);
                let mut b = b;
                while b.last().is_some_and(|l| l.trim().is_empty()) {
                    b.pop();
                }
                let link = b.last().and_then(|l| job_link(l));
                if link.is_some() {
                    b.pop();
                }
                jobs.push(Job { id, title: jt, body_html: md_to_html(&b.join("\n")), link });
            }
            continue;
        }
        let id = take_id(id, "topic", topics.len() + 1, &mut used, &reserved);
        let details = subs.into_iter().map(|(h, b)| (h.trim().to_string(), md_to_html(&b.join("\n")))).collect();
        topics.push(Topic { id, title: name, short_html: md_to_html(&short.join("\n")), details });
    }
    for j in &mut jobs {
        if j.link.as_ref().is_some_and(|(id, _)| !used.contains(id)) {
            j.link = None;
        }
    }
    ManualDoc { title, intro_html: md_to_html(&intro.join("\n")), jobs, topics, structured: true }
}

#[cfg(test)]
mod tests {
    use super::*;

    const SAMPLE: &str = "# T\n\nintro line\n\n## อยากทำอะไร?\n\n### ทำ task {#job-work}\n\n1. one\n2. two\n\n> ⚠ x\n\n→ [Local AI](#local-ai)\n\n## Local AI {#local-ai}\n\nshort line\n\n### A\n\naaa\n\n### B\n\nbbb\n";

    #[test]
    fn splits_jobs_and_topics() {
        let d = parse_manual(SAMPLE);
        assert!(d.structured);
        assert_eq!(d.title, "T");
        assert!(d.intro_html.contains("intro line"));
        assert_eq!(d.jobs.len(), 1);
        let j = &d.jobs[0];
        assert_eq!(j.id, "job-work");
        assert_eq!(j.title, "ทำ task");
        assert_eq!(j.link, Some(("local-ai".to_string(), "Local AI".to_string())));
        assert!(j.body_html.contains("<ol>"));
        assert!(j.body_html.contains("class=\"warn\""));
        assert!(!j.body_html.contains('→'));
        assert_eq!(d.topics.len(), 1);
        let t = &d.topics[0];
        assert_eq!(t.id, "local-ai");
        assert_eq!(t.title, "Local AI");
        assert!(t.short_html.contains("short line"));
        assert_eq!(t.details.len(), 2);
        assert_eq!(t.details[0].0, "A");
        assert!(t.details[1].1.contains("bbb"));
    }

    #[test]
    fn english_jobs_heading() {
        let d = parse_manual("# T\n\n## What do you want to do?\n\n### Go {#job-go}\n\n1. x\n\n## Topic {#topic}\n\ny\n");
        assert_eq!(d.jobs.len(), 1);
        assert_eq!(d.topics.len(), 1);
        assert_eq!(d.topics[0].id, "topic");
    }

    #[test]
    fn fence_heading_is_not_a_heading() {
        let d = parse_manual("# T\n\n## Up {#up}\n\n### Steps\n\n```bash\n# Ctrl+C\n## x\n```\n");
        assert_eq!(d.topics.len(), 1);
        assert_eq!(d.topics[0].details.len(), 1);
        assert!(d.topics[0].details[0].1.contains("# Ctrl+C"));
        assert!(d.topics[0].details[0].1.contains("## x"));
    }

    #[test]
    fn bad_ids_fall_back() {
        let d = parse_manual("# T\n\n## What do you want to do?\n\n### J\n\n1. x\n\n→ [Nowhere](#nowhere)\n\n## A {#dup}\n\na\n\n## B {#dup}\n\nb\n\n## C {#Bad_Id}\n\nc\n");
        assert_eq!(d.jobs[0].id, "job-1");
        assert_eq!(d.jobs[0].link, None);
        let ids: Vec<&str> = d.topics.iter().map(|t| t.id.as_str()).collect();
        assert_eq!(ids, ["dup", "topic-2", "topic-3"]);
        assert_eq!(d.topics[2].title, "C {#Bad_Id}");
    }

    #[test]
    fn no_level2_is_unstructured() {
        let d = parse_manual("# T\n\ntext\n");
        assert!(!d.structured);
        assert!(d.intro_html.contains("text"));
    }

    #[test]
    fn note_class() {
        assert!(md_to_html("> plain\n").contains("<blockquote class=\"note\">"));
        assert!(md_to_html("> ⚠ careful\n").contains("<blockquote class=\"warn\">"));
    }
    #[test]
    fn fallback_id_skips_explicit_ids() {
        let d = parse_manual("# T\n\n## A\n\na\n\n## B {#topic-1}\n\nb\n");
        let ids: Vec<&str> = d.topics.iter().map(|t| t.id.as_str()).collect();
        assert_eq!(ids, ["topic-2", "topic-1"]);
    }

    #[test]
    fn jobs_intro_is_kept() {
        let d = parse_manual("# T\n\nhello\n\n## What do you want to do?\n\nPick one.\n\n### J {#job-j}\n\n1. x\n\n## A {#a}\n\na\n");
        assert!(d.intro_html.contains("hello"));
        assert!(d.intro_html.contains("Pick one."));
    }

    #[test]
    fn no_jobs_section_gives_topics_only() {
        let d = parse_manual("# T\n\n## A {#a}\n\na\n");
        assert!(d.jobs.is_empty());
        assert_eq!(d.topics.len(), 1);
    }
}
