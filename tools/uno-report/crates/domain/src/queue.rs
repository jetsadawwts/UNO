//! Which task to do first (v0.5.48). Same rules as `plugins/core/scripts/task_queue.py`; both pass
//! `tests/fixtures/task_queue_cases.json`.
use std::collections::{BTreeMap, BTreeSet};

use crate::{Task, DONE, DROPPED};

#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub enum Group {
    /// `ready`, nothing left to wait for.
    Ready,
    /// `proposed`: needs the owner before it can start.
    Proposed,
    /// A dependency is not done yet, dropped, missing, or leads back to the task.
    Waiting,
}

/// State of a task in another project (v0.5.54), read from that project's `tasks.md`.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Cross {
    /// `done` or `merged`.
    Done,
    /// Any other status.
    Open,
    /// Unknown project or task, or an unreadable file.
    Missing,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Why {
    Open,
    Dropped,
    Missing,
    Cycle,
}

#[derive(Clone, Debug, PartialEq)]
pub struct QueueItem {
    pub id: String,
    pub title: String,
    pub group: Group,
    /// The task's own priority (1–3), `None` when not set.
    pub own: Option<u8>,
    /// Best of its own and that of every open task waiting on it (unset counts as 2).
    pub effective: u8,
    /// The waiting task that raised `effective` above `own`.
    pub raised_by: Option<String>,
    /// What the task waits for: a local id (`T4`) or `<project> T<n>` for a cross-project dependency.
    pub waits: Vec<(String, Why)>,
    /// `(project, T<n>)` of the task in another project this one was proposed from (v0.5.54).
    pub origin: Option<(String, String)>,
}

fn own(t: &Task) -> Option<u8> {
    t.priority.strip_prefix('P').and_then(|d| d.parse().ok()).filter(|n| (1..=3).contains(n))
}

fn rank(t: &Task) -> u8 {
    own(t).unwrap_or(2)
}

fn num(id: &str) -> u64 {
    id[1..].parse().unwrap_or(u64::MAX)
}

/// The `ready` and `proposed` tasks in the order to do them.
/// `cross(project, id)` says how another project's task stands.
pub fn queue(tasks: &[Task], cross: impl Fn(&str, &str) -> Cross) -> Vec<QueueItem> {
    let by_id: BTreeMap<&str, &Task> = tasks.iter().map(|t| (t.id.as_str(), t)).collect();
    let is_open = |t: &Task| !DONE.contains(&t.status.as_str()) && !DROPPED.contains(&t.status.as_str());
    let mut waiters: BTreeMap<&str, Vec<&str>> = BTreeMap::new();
    for t in tasks.iter().filter(|t| is_open(t)) {
        for d in &t.depends_on {
            waiters.entry(d.as_str()).or_default().push(t.id.as_str());
        }
    }
    let reaches = |start: &str, target: &str| {
        let (mut stack, mut seen) = (vec![start], BTreeSet::new());
        while let Some(cur) = stack.pop() {
            if cur == target {
                return true;
            }
            // a closed task no longer waits on anything: its old depends_on cannot close a cycle
            if !seen.insert(cur) || !by_id.get(cur).is_some_and(|t| is_open(t)) {
                continue;
            }
            if let Some(t) = by_id.get(cur) {
                stack.extend(t.depends_on.iter().map(String::as_str));
            }
        }
        false
    };
    let all_waiters = |id: &str| {
        let (mut out, mut stack): (BTreeSet<&str>, Vec<&str>) = (BTreeSet::new(), waiters.get(id).cloned().unwrap_or_default());
        while let Some(w) = stack.pop() {
            if w == id || !out.insert(w) {
                continue;
            }
            stack.extend(waiters.get(w).cloned().unwrap_or_default());
        }
        out
    };
    let mut items: Vec<QueueItem> = Vec::new();
    for t in tasks.iter().filter(|t| t.status == "ready" || t.status == "proposed") {
        let mine = rank(t);
        let mut best: Option<&str> = None;
        for w in all_waiters(&t.id) {
            let r = rank(by_id[w]);
            if r < mine && best.is_none_or(|b| (r, num(w), w) < (rank(by_id[b]), num(b), b)) {
                best = Some(w);
            }
        }
        let mut waits = Vec::new();
        for d in &t.depends_on {
            let why = if *d == t.id || reaches(d, &t.id) {
                Some(Why::Cycle)
            } else {
                match by_id.get(d.as_str()) {
                    None => Some(Why::Missing),
                    Some(dt) if DROPPED.contains(&dt.status.as_str()) => Some(Why::Dropped),
                    Some(dt) if !DONE.contains(&dt.status.as_str()) => Some(Why::Open),
                    _ => None,
                }
            };
            if let Some(w) = why {
                waits.push((d.clone(), w));
            }
        }
        // `home.rs` tells a cross wait from a local one by the space in `"{project} {id}"`; keep this format.
        for (project, id) in &t.cross_deps {
            match cross(project, id) {
                Cross::Done => {}
                Cross::Open => waits.push((format!("{project} {id}"), Why::Open)),
                Cross::Missing => waits.push((format!("{project} {id}"), Why::Missing)),
            }
        }
        let group = if !waits.is_empty() { Group::Waiting } else if t.status == "ready" { Group::Ready } else { Group::Proposed };
        items.push(QueueItem {
            id: t.id.clone(), title: t.title.clone(), group, own: own(t),
            effective: best.map(|b| rank(by_id[b])).unwrap_or(mine), raised_by: best.map(str::to_string), waits, origin: t.origin.clone(),
        });
    }
    items.sort_by(|a, b| (a.group, a.effective, a.own.unwrap_or(2), num(&a.id), &a.id)
        .cmp(&(b.group, b.effective, b.own.unwrap_or(2), num(&b.id), &b.id)));
    items
}
