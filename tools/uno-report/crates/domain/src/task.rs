/// A row of a project's `tasks.md` table.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Task {
    pub id: String,
    pub title: String,
    pub status: String,
    /// `P1`, `P2`, `P3`, or "" when the column is missing or holds something else (v0.5.48).
    pub priority: String,
    /// Every `T<digits>` in the `depends_on` column, first occurrence only (v0.5.48).
    pub depends_on: Vec<String>,
    /// `<project>:T<n>` tokens of the `depends_on` column as (project, `T<n>`), first occurrence only (v0.5.54).
    /// They are never in `depends_on`.
    pub cross_deps: Vec<(String, String)>,
    /// The task came from another project: its Notes cell starts with `from <project> T<n>` (v0.5.54).
    pub origin: Option<(String, String)>,
}

pub const DONE: &[&str] = &["done", "merged"];
pub const DROPPED: &[&str] = &["dropped", "won't", "wont"];
/// How many recent events each project keeps for the activity feed.
pub const RECENT_KEEP: usize = 40;

pub fn is_open(t: &Task) -> bool {
    !DONE.contains(&t.status.as_str()) && !DROPPED.contains(&t.status.as_str())
}

/// Shorten to `n` characters (not bytes), adding `…` when cut.
pub fn clip(s: &str, n: usize) -> String {
    if s.chars().count() <= n { s.to_string() } else { format!("{}…", s.chars().take(n).collect::<String>()) }
}

/// The one project-name rule (same as `NAME` in `links.py`): `[A-Za-z0-9][A-Za-z0-9_-]*`, 1 to 64 characters, matched
/// case-sensitively (`BR-API` and `br-api` are two names). No dots, no slashes.
pub fn valid_project_name(n: &str) -> bool {
    n.chars().next().is_some_and(|c| c.is_ascii_alphanumeric())
        && n.chars().count() <= 64
        && n.chars().all(|c| c.is_ascii_alphanumeric() || c == '_' || c == '-')
}
