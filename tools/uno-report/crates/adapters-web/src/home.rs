//! The overview page (v0.5.49): what needs the owner first, the queue across projects, four numbers,
//! recent activity and one card per project.

use domain::{Project, QueueItem};

/// What the owner should act on, most urgent kind first (v0.5.49).
#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub(crate) enum AttnKind {
    Escalated,
    Model,
    Deliverables,
    Approval,
}

#[derive(Clone, Debug)]
pub(crate) struct Attn {
    pub kind: AttnKind,
    pub project: String,
    /// The project page's id, `p{index}`.
    pub pid: String,
    pub task: Option<String>,
    pub en: String,
    pub th: String,
}

fn task_num(id: &str) -> u64 {
    id.get(1..).and_then(|n| n.parse().ok()).unwrap_or(u64::MAX)
}

/// Everything that needs the owner, from data the dashboard already has: escalated tasks, members
/// on the wrong model, open tasks with unfinished subtasks, and proposed tasks waiting for approval.
pub(crate) fn attention(projects: &[Project]) -> Vec<Attn> {
    let mut out = Vec::new();
    for (i, p) in projects.iter().enumerate() {
        let item = |kind, task: Option<&str>, en: String, th: String| Attn {
            kind, project: p.name.clone(), pid: format!("p{i}"), task: task.map(str::to_string), en, th };
        for t in p.tasks.iter().filter(|t| t.status == "escalated") {
            out.push(item(AttnKind::Escalated, Some(&t.id), format!("{} is escalated: {}", t.id, t.title),
                          format!("{} ต้องให้คุณตัดสินใจ: {}", t.id, t.title)));
        }
        for m in p.models.iter().filter(|m| !m.lead && m.mismatches > 0) {
            out.push(item(AttnKind::Model, None, format!("{} used another model ({})", m.member, m.model),
                          format!("{} ใช้โมเดลไม่ตรง ({})", m.member, m.model)));
        }
        let mut open_subtasks: Vec<(&str, usize)> = Vec::new();
        for d in p.open_task_deliverables().into_iter().filter(|d| d.is_open()) {
            match open_subtasks.iter_mut().find(|(t, _)| *t == d.task) {
                Some(x) => x.1 += 1,
                None => open_subtasks.push((d.task.as_str(), 1)),
            }
        }
        for (t, n) in open_subtasks {
            out.push(item(AttnKind::Deliverables, Some(t), format!("{t}: {n} subtasks not done"),
                          format!("{t}: งานย่อย {n} รายการยังไม่เสร็จ")));
        }
        for t in p.tasks.iter().filter(|t| t.status == "proposed") {
            out.push(item(AttnKind::Approval, Some(&t.id), format!("{} waits for your approval: {}", t.id, t.title),
                          format!("{} รออนุมัติ: {}", t.id, t.title)));
        }
    }
    out.sort_by(|a, b| (a.kind, &a.project, a.task.as_deref().map(task_num), &a.en)
        .cmp(&(b.kind, &b.project, b.task.as_deref().map(task_num), &b.en)));
    out
}

/// Every project's queue as one: group, effective priority, own priority, project name, task number.
pub(crate) fn global_queue(projects: &[Project]) -> Vec<(usize, &QueueItem)> {
    let mut all: Vec<(usize, &QueueItem)> = projects.iter().enumerate().flat_map(|(i, p)| p.queue.iter().map(move |q| (i, q))).collect();
    all.sort_by(|(a, x), (b, y)| (x.group, x.effective, x.own.unwrap_or(2), &projects[*a].name, task_num(&x.id), &x.id)
        .cmp(&(y.group, y.effective, y.own.unwrap_or(2), &projects[*b].name, task_num(&y.id), &y.id)));
    all
}

#[cfg(test)]
mod tests {
    use super::*;
    use domain::{AuditRecord, Deliverable, Project, Task};

    pub(crate) fn task(id: &str, status: &str, prio: &str) -> Task {
        Task { id: id.into(), title: format!("task {id}"), status: status.into(), priority: prio.into(), ..Default::default() }
    }

    pub(crate) fn sample() -> Vec<Project> {
        let mut a = Project { name: "a".into(), tasks: vec![task("T1", "escalated", ""), task("T2", "in-progress", ""), task("T3", "proposed", "P2"),
                                                               task("T4", "ready", "P2")], ..Default::default() };
        a.deliverables = ["open", "incomplete", "done"].iter().map(|s| Deliverable { task: "T2".into(), id: "L1".into(),
            rule: "mu-code".into(), status: s.to_string(), reason: String::new() }).collect();
        let tk = |n: &str, m: &str| AuditRecord { action: "tokens".into(), time: "2026-01-02T03:04:05+00:00".into(), session: "s1".into(),
                                                  name: n.into(), model: m.into(), tokens: [1, 0, 0, 0], ..Default::default() };
        a.apply(&tk("core:doc-writer", "other"));
        a.apply(&tk("uno", "claude-opus-5-5"));
        a.finish();
        let mut b = Project { name: "b".into(), tasks: vec![task("T9", "ready", "P1"), task("T8", "proposed", "")], ..Default::default() };
        b.finish();
        vec![a, b]
    }

    #[test]
    fn nothing_open_means_no_attention() {
        let mut p = Project { name: "q".into(), tasks: vec![task("T1", "done", "")], ..Default::default() };
        p.finish();
        assert!(attention(&[p]).is_empty());
    }

    #[test]
    fn attention_kinds_come_in_order_with_their_project() {
        let at = attention(&sample());
        let kinds: Vec<(AttnKind, &str, &str)> = at.iter().map(|a| (a.kind, a.project.as_str(), a.pid.as_str())).collect();
        assert_eq!(kinds, vec![(AttnKind::Escalated, "a", "p0"), (AttnKind::Model, "a", "p0"), (AttnKind::Deliverables, "a", "p0"),
                               (AttnKind::Approval, "a", "p0"), (AttnKind::Approval, "b", "p1")]);
        let del = at.iter().find(|a| a.kind == AttnKind::Deliverables).unwrap();
        assert!(del.en.contains("2 subtasks not done") && del.th.contains("งานย่อย 2 รายการยังไม่เสร็จ"), "{} / {}", del.en, del.th);
        assert_eq!(del.task.as_deref(), Some("T2"));
        assert!(!at.iter().any(|a| a.en.contains("Uno")), "the lead row is never a mismatch");
    }

    #[test]
    fn global_queue_ranks_across_projects() {
        let ps = sample();
        let q: Vec<(usize, &str)> = global_queue(&ps).into_iter().map(|(i, it)| (i, it.id.as_str())).collect();
        assert_eq!(q, vec![(1, "T9"), (0, "T4"), (0, "T3"), (1, "T8")], "ready before proposed; P1 before P2; then project name");
    }
}
