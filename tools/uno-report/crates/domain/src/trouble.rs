//! What UNO's hooks refused or failed at lately (v0.5.63), so the owner sees a guard that is wrong or broken.

use std::collections::{BTreeMap, BTreeSet};

use crate::{clip, AuditRecord};

/// Refusals older than this are history.
const WINDOW_SECS: i64 = 7 * 24 * 3600;
/// A rule that refused this often in the window is worth a look: either it is wrong or a member keeps trying.
pub const OFTEN: usize = 5;

/// One rule's refusals, or one hook's crashes, in sessions of the newest plugin version.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Trouble {
    pub crash: bool,
    /// The rule's code, or the hook's name for a crash.
    pub rule: String,
    pub count: usize,
    /// Who was stopped, by name.
    pub who: BTreeSet<String>,
    /// Time of the newest one, as logged.
    pub last: String,
    /// The newest reason, with everything between quotes taken out: it can hold a path or a word of a command.
    pub reason: String,
}

impl Trouble {
    pub fn needs_look(&self) -> bool {
        self.crash || self.count >= OFTEN
    }
}

struct Stop { crash: bool, rule: String, who: String, time: String, reason: String, version: Version }
type Version = Vec<u32>;

/// Collects while records are applied; `judge` makes the list.
#[derive(Default)]
pub struct Stops {
    /// Version of the plugin each session last started with.
    versions: BTreeMap<String, Version>,
    stops: Vec<Stop>,
}

fn version(text: &str) -> Option<Version> {
    text.split('.').map(|n| n.parse().ok()).collect()
}

fn without_quoted(reason: &str) -> String {
    let parts: Vec<&str> = reason.split('\'').collect();
    let mut out = String::new();
    for (i, part) in parts.iter().enumerate() {
        out += if i % 2 == 0 { part } else { "'…'" };
    }
    clip(&out, 160)
}

impl Stops {
    pub(crate) fn see(&mut self, r: &AuditRecord, who: String) {
        if r.action == "session-start" {
            if let Some(v) = version(&r.version) {
                self.versions.insert(r.session.clone(), v);
            }
            return;
        }
        let crash = r.action == "hook-error";
        if !crash && r.action != "blocked" && r.action != "denied" {
            return;
        }
        // Older logs name no version: they are counted in the charts, not here.
        let Some(version) = version(&r.version).or_else(|| self.versions.get(&r.session).cloned()) else { return };
        let rule = if r.action == "denied" { "model-pin" } else { [&r.rule, &r.zone, &r.tool].into_iter().find(|x| !x.is_empty()).map(String::as_str).unwrap_or("") };
        self.stops.push(Stop { crash, rule: clip(rule, 60), who, time: r.time.clone(), reason: without_quoted(&r.reason), version });
    }

    /// Only the newest version seen in this project counts, so an update clears what it fixed. `now` in Unix
    /// seconds; `None` = no time limit. Crashes first, then the most frequent.
    pub(crate) fn judge(&self, now: Option<i64>) -> (String, Vec<Trouble>) {
        let Some(newest) = self.versions.values().chain(self.stops.iter().map(|s| &s.version)).max() else { return Default::default() };
        let mut rows: BTreeMap<(bool, &str), Trouble> = BTreeMap::new();
        for s in self.stops.iter().filter(|s| s.version == *newest) {
            if let (Some(now), Some(at)) = (now, crate::parse_time(&s.time)) {
                if at < now - WINDOW_SECS {
                    continue;
                }
            }
            let row = rows.entry((s.crash, &s.rule)).or_insert_with(|| Trouble { crash: s.crash, rule: s.rule.clone(), ..Default::default() });
            row.count += 1;
            if !s.who.is_empty() {
                row.who.insert(s.who.clone());
            }
            if s.time >= row.last {
                row.last = s.time.clone();
                row.reason = s.reason.clone();
            }
        }
        let mut out: Vec<Trouble> = rows.into_values().collect();
        out.sort_by(|a, b| (b.crash, b.count, &a.rule).cmp(&(a.crash, a.count, &b.rule)));
        (newest.iter().map(u32::to_string).collect::<Vec<_>>().join("."), out)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn rec(time: &str, session: &str, action: &str, rule: &str) -> AuditRecord {
        AuditRecord { time: time.into(), session: session.into(), action: action.into(), rule: rule.into(), ..Default::default() }
    }
    fn start(session: &str, version: &str) -> AuditRecord {
        AuditRecord { version: version.into(), ..rec("2026-12-20T00:00:00+00:00", session, "session-start", "") }
    }
    fn stops(records: &[AuditRecord]) -> Stops {
        let mut s = Stops::default();
        for r in records { s.see(r, "Mu".into()); }
        s
    }
    const T: &str = "2026-12-25T00:00:00+00:00";

    #[test]
    fn only_the_newest_version_counts() {
        let s = stops(&[start("a", "0.5.9"), start("b", "0.5.63"), rec(T, "a", "blocked", "linked"), rec(T, "b", "blocked", "secrets"), rec(T, "old", "blocked", "linked")]);
        let (v, t) = s.judge(None);
        assert_eq!(v, "0.5.63", "compared as numbers");
        assert_eq!(t.iter().map(|t| (t.rule.as_str(), t.count)).collect::<Vec<_>>(), [("secrets", 1)]);
        let updated = stops(&[start("b", "0.5.63"), rec(T, "b", "blocked", "linked"), start("c", "0.5.64")]);
        assert!(updated.judge(None).1.is_empty(), "a start of a newer version clears the list");
    }

    #[test]
    fn a_session_that_restarts_after_an_update_counts_as_the_new_version() {
        let s = stops(&[start("a", "0.5.63"), rec(T, "a", "blocked", "x"), start("a", "0.5.64"), rec(T, "a", "blocked", "y")]);
        assert_eq!(s.judge(None).1.iter().map(|t| t.rule.as_str()).collect::<Vec<_>>(), ["y"]);
    }

    #[test]
    fn crashes_come_first_and_old_ones_leave_after_a_week() {
        let now = crate::parse_time(T);
        let mut crash = rec(T, "", "hook-error", "guard_links");
        crash.version = "0.5.63".into();
        let mut recs = vec![start("a", "0.5.63"), rec("2026-12-17T23:59:59+00:00", "a", "blocked", "gone"), crash];
        recs.extend((0..OFTEN).map(|_| rec("2026-12-18T00:00:00+00:00", "a", "blocked", "linked")));
        let (_, t) = stops(&recs).judge(now);
        assert_eq!(t.iter().map(|t| (t.crash, t.rule.as_str(), t.count, t.needs_look())).collect::<Vec<_>>(),
                   [(true, "guard_links", 1, true), (false, "linked", OFTEN, true)]);
        assert!(!Trouble { count: OFTEN - 1, ..Default::default() }.needs_look());
    }

    #[test]
    fn model_denials_are_named_and_quoted_words_are_taken_out() {
        let mut d = rec(T, "a", "denied", "");
        d.reason = "The owner pinned Beta to model 'opus', but 'HN 123' passed".into();
        let (_, t) = stops(&[start("a", "0.5.63"), d]).judge(None);
        assert_eq!((t[0].rule.as_str(), t[0].reason.as_str()), ("model-pin", "The owner pinned Beta to model '…', but '…' passed"));
        assert_eq!(without_quoted("a 'cut off"), "a '…'");
        assert!(t[0].who.contains("Mu"));
    }

    #[test]
    fn nothing_without_a_version() {
        assert_eq!(stops(&[rec(T, "a", "blocked", "linked")]).judge(None), (String::new(), vec![]));
    }
}
