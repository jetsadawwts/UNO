//! A task's deliverables, from the ledger UNO keeps per task (`tasks/<task>/ledger.json`,
//! written by the plugin's `ledger.py` since v0.5.26). Only id, rule, status and reason are kept.

/// One ledger item.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Deliverable {
    /// Task id the ledger belongs to, e.g. `T7`.
    pub task: String,
    /// Ledger item id, e.g. `L3`.
    pub id: String,
    /// Responsibility rule, e.g. `gamma-ui`.
    pub rule: String,
    /// `open`, `in-progress`, `done`, `conditionally-complete`, `incomplete` or `dropped`.
    pub status: String,
    /// Reason code for a status other than done (`no-preview`, `owner-skipped` …), else empty.
    pub reason: String,
}

impl Deliverable {
    /// Team member from the rule id: `gamma-ui` → `Gamma`, `lambda-adr` → `Lambda`.
    pub fn member(&self) -> String {
        let first = self.rule.split('-').next().unwrap_or("");
        let mut c = first.chars();
        match c.next() {
            Some(h) => h.to_uppercase().collect::<String>() + c.as_str(),
            None => String::new(),
        }
    }

    /// Finished in part or not at all, with a reason: the owner should look at it.
    pub fn needs_attention(&self) -> bool {
        matches!(self.status.as_str(), "conditionally-complete" | "incomplete")
    }

    /// Neither done nor dropped.
    pub fn is_open(&self) -> bool {
        !matches!(self.status.as_str(), "done" | "dropped")
    }
}

/// One line per task's ledger: `5/7 done · 1 no-preview · 1 dropped` (English) — the parts are
/// returned as (done, total, others by status-or-reason) so the view can translate them.
pub fn ledger_counts(items: &[&Deliverable]) -> (usize, usize, Vec<(String, usize)>) {
    let total = items.len();
    let done = items.iter().filter(|d| d.status == "done").count();
    let mut rest: Vec<(String, usize)> = Vec::new();
    for d in items.iter().filter(|d| d.status != "done") {
        let key = if d.status == "dropped" || d.reason.is_empty() { d.status.clone() } else { d.reason.clone() };
        match rest.iter_mut().find(|(k, _)| *k == key) {
            Some((_, n)) => *n += 1,
            None => rest.push((key, 1)),
        }
    }
    (done, total, rest)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn d(rule: &str, status: &str, reason: &str) -> Deliverable {
        Deliverable { task: "T1".into(), id: "L1".into(), rule: rule.into(), status: status.into(), reason: reason.into() }
    }

    #[test]
    fn member_comes_from_the_rule_prefix() {
        assert_eq!(d("gamma-ui", "done", "").member(), "Gamma");
        assert_eq!(d("lambda-adr", "done", "").member(), "Lambda");
        assert_eq!(d("", "done", "").member(), "");
    }

    #[test]
    fn attention_and_open() {
        assert!(d("x", "conditionally-complete", "no-preview").needs_attention());
        assert!(d("x", "incomplete", "login-needed").needs_attention());
        assert!(!d("x", "done", "").needs_attention());
        assert!(d("x", "in-progress", "").is_open() && !d("x", "dropped", "out-of-scope").is_open());
    }

    #[test]
    fn counts_group_by_reason_then_status() {
        let items = [d("a", "done", ""), d("b", "done", ""), d("c", "conditionally-complete", "no-preview"),
                     d("d", "conditionally-complete", "no-preview"), d("e", "dropped", "out-of-scope"), d("f", "open", "")];
        let refs: Vec<&Deliverable> = items.iter().collect();
        let (done, total, rest) = ledger_counts(&refs);
        assert_eq!((done, total), (2, 6));
        assert_eq!(rest, vec![("no-preview".to_string(), 2), ("dropped".to_string(), 1), ("open".to_string(), 1)]);
    }
}
