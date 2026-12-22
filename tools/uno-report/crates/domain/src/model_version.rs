//! Which version of a Claude model was used, and who runs an older one than the others (v0.5.58).
use std::fmt;

use crate::ModelRow;

/// A Claude version as in the model name (`claude-opus-5-6` = 5.6). Compares by number: 5.10 > 5.6.
#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub struct Version {
    pub major: u32,
    pub minor: u32,
}

impl fmt::Display for Version {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}.{}", self.major, self.minor)
    }
}

/// A member whose latest run was on an older version than the others use.
#[derive(Debug, PartialEq)]
pub struct Behind {
    pub family: String,
    pub used: Version,
    pub others: Version,
}

/// Family and version of `claude-<family>-<major>[-<minor>][-<yyyymmdd>]`; `None` for any other name.
pub fn claude_version(model: &str) -> Option<(&str, Version)> {
    let digits = |s: &str, len: std::ops::RangeInclusive<usize>| len.contains(&s.len()) && s.bytes().all(|b| b.is_ascii_digit());
    let (family, rest) = model.strip_prefix("claude-")?.split_once('-')?;
    if family.is_empty() || !family.bytes().all(|b| b.is_ascii_lowercase()) {
        return None;
    }
    let mut parts: Vec<&str> = rest.split('-').collect();
    if parts.len() > 1 && parts.last().is_some_and(|d| digits(d, 8..=8)) {
        parts.pop();
    }
    if parts.len() > 2 || !parts.iter().all(|n| digits(n, 1..=2)) {
        return None;
    }
    let major = parts[0].parse().ok()?;
    let minor = parts.get(1).map_or(Some(0), |n| n.parse().ok())?;
    Some((family, Version { major, minor }))
}

/// The rows of `family` with a known time and version, as (last use, version, row).
fn of_family<'a>(rows: &'a [ModelRow], family: &'a str) -> impl Iterator<Item = (i64, Version, &'a ModelRow)> {
    rows.iter().filter_map(move |r| {
        let (_, v) = claude_version(&r.model).filter(|(f, _)| *f == family)?;
        Some((r.last?, v, r))
    })
}

/// The version of `family` used most recently, by anyone: by time, so it follows a step back too.
pub fn last_used(rows: &[ModelRow], family: &str) -> Option<Version> {
    of_family(rows, family).max_by_key(|(t, v, _)| (*t, *v)).map(|(_, v, _)| v)
}

/// `Some` when `member`'s latest run used an older version than the one the others used last, and
/// the others had first used that version before this run (a member idle since then is not behind).
/// A latest run that was a mismatch is `None`: the mismatch says it.
pub fn behind(rows: &[ModelRow], member: &str) -> Option<Behind> {
    let mine = rows.iter().filter(|r| r.member == member && r.last.is_some()).max_by_key(|r| r.last)?;
    if mine.mismatched == mine.last {
        return None;
    }
    let (family, used) = claude_version(&mine.model)?;
    let others: Vec<(i64, Version, &ModelRow)> = of_family(rows, family).filter(|(_, _, r)| r.member != member).collect();
    let newest = others.iter().max_by_key(|(t, v, _)| (*t, *v))?.1;
    let since = others.iter().filter(|(_, v, _)| *v == newest).filter_map(|(_, _, r)| r.first).min();
    (newest > used && since < mine.last).then(|| Behind { family: family.to_string(), used, others: newest })
}

#[cfg(test)]
mod tests {
    use super::*;

    fn row(member: &str, model: &str, first: &str, last: &str) -> ModelRow {
        let secs = |t: &str| t.strip_prefix('t').and_then(|n| n.parse().ok());
        ModelRow { member: member.into(), model: model.into(), first: secs(first), last: secs(last), ..Default::default() }
    }

    #[test]
    fn a_tie_in_time_goes_to_the_newer_version() {
        let mut r = [row("Uno", "claude-opus-5-6", "t01", "t05"), row("Mu", "claude-opus-5-5", "t01", "t05")];
        assert_eq!(last_used(&r, "opus").unwrap().to_string(), "5.6");
        r.reverse();
        assert_eq!(last_used(&r, "opus").unwrap().to_string(), "5.6");
    }

    #[test]
    fn behind_leaves_a_latest_run_that_mismatched_to_the_mismatch() {
        let uno = row("Uno", "claude-opus-5-6", "t01", "t04");
        let now = ModelRow { mismatches: 1, mismatched: Some(5), ..row("Mu", "claude-opus-5-5", "t02", "t05") };
        assert_eq!(behind(&[uno.clone(), now], "Mu"), None);
        let old = ModelRow { mismatches: 1, mismatched: Some(2), ..row("Mu", "claude-opus-5-5", "t02", "t05") };
        assert!(behind(&[uno, old], "Mu").is_some(), "an old mismatch does not hide it");
    }

    #[test]
    fn claude_version_reads_family_and_numbers() {
        assert_eq!(claude_version("claude-opus-5-6"), Some(("opus", Version { major: 5, minor: 6 })));
        assert_eq!(claude_version("claude-opus-5-6-20261201"), claude_version("claude-opus-5-6"));
        assert_eq!(claude_version("claude-sonnet-5"), Some(("sonnet", Version { major: 5, minor: 0 })));
        assert_eq!(claude_version("claude-sonnet-5-20261201"), claude_version("claude-sonnet-5"));
        for bad in ["", "?", "opus", "Elysium", "qwen4:35b-a3b", "claude-3-5-sonnet", "claude-opus-x", "claude-opus-5-6-beta", "claude-opus", "claude-opus-"] {
            assert_eq!(claude_version(bad), None, "{bad}");
        }
        assert!(Version { major: 5, minor: 10 } > Version { major: 5, minor: 6 });
    }

    #[test]
    fn last_used_is_latest_by_time_not_highest() {
        let r = [row("Uno", "claude-opus-5-6", "t01", "t05"), row("Mu", "claude-opus-5-5", "t06", "t07")];
        assert_eq!(last_used(&r, "opus").unwrap().to_string(), "5.5");
        assert_eq!(last_used(&r, "haiku"), None);
        assert_eq!(last_used(&[row("Mu", "claude-opus-5-6", "", "")], "opus"), None);
    }

    #[test]
    fn behind_flags_only_a_member_that_ran_after_others_moved_on() {
        let flagged = [row("Uno", "claude-opus-5-6", "t03", "t04"), row("Mu", "claude-opus-5-5", "t01", "t05")];
        let b = behind(&flagged, "Mu").unwrap();
        assert_eq!((b.family.as_str(), b.used.to_string(), b.others.to_string()), ("opus", "5.5".into(), "5.6".into()));
        let idle = [row("Uno", "claude-opus-5-6", "t03", "t09"), row("Mu", "claude-opus-5-5", "t01", "t02")];
        assert_eq!(behind(&idle, "Mu"), None, "idle since before the new version");
        let rolled_back = [row("Uno", "claude-opus-5-6", "t01", "t02"), row("Uno", "claude-opus-5-5", "t03", "t04"), row("Mu", "claude-opus-5-5", "t05", "t06")];
        assert_eq!(behind(&rolled_back, "Mu"), None, "the team went back on purpose");
        let moved = [row("Uno", "claude-opus-5-6", "t03", "t04"), row("Mu", "claude-opus-5-5", "t01", "t05"), row("Mu", "claude-opus-5-6", "t06", "t07")];
        assert_eq!(behind(&moved, "Mu"), None, "Mu's own latest run counts");
        let other_family = [row("Uno", "claude-opus-5-6", "t01", "t04"), row("Mu", "claude-sonnet-5-5", "t02", "t05")];
        assert_eq!(behind(&other_family, "Mu"), None);
        let local = [row("Uno", "claude-opus-5-6", "t01", "t04"), row("Mu", "Elysium", "t02", "t05")];
        assert_eq!(behind(&local, "Mu"), None);
        assert_eq!(behind(&flagged, "Theta"), None, "never used");
        let no_time = [row("Uno", "claude-opus-5-6", "t01", "t04"), row("Mu", "claude-opus-5-5", "", "")];
        assert_eq!(behind(&no_time, "Mu"), None);
    }
}
