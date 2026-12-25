use std::collections::{BTreeMap, BTreeSet};

use crate::{agent_name, fit, Fit, ModelRow, clip, is_open, member, AuditRecord, Call, Deliverable, Event, EventKind, HostCheck, Live, Step, Task, RECENT_KEEP};

/// Token counts (numbers only; never any content) from `tokens.log`.
#[derive(Default, Clone, Copy, Debug, PartialEq)]
pub struct TokenUse {
    pub input: u64,
    pub output: u64,
    pub cache_read: u64,
    pub cache_write: u64,
}

impl TokenUse {
    pub fn add(&mut self, t: [u64; 4]) {
        self.input = self.input.saturating_add(t[0]);
        self.output = self.output.saturating_add(t[1]);
        self.cache_read = self.cache_read.saturating_add(t[2]);
        self.cache_write = self.cache_write.saturating_add(t[3]);
    }
    pub fn merge(&mut self, o: &TokenUse) {
        self.add([o.input, o.output, o.cache_read, o.cache_write]);
    }
    /// Tokens the model read fresh or wrote: input + cache write + output.
    pub fn fresh(&self) -> u64 {
        self.input.saturating_add(self.cache_write).saturating_add(self.output)
    }
    pub fn is_empty(&self) -> bool {
        *self == TokenUse::default()
    }
    /// Share of the input that came from the cache, in whole percent (0 when there was no input).
    pub fn cache_share(&self) -> u64 {
        let all = self.cache_read.saturating_add(self.input).saturating_add(self.cache_write);
        if all == 0 { 0 } else { (self.cache_read as u128 * 100 / all as u128) as u64 }
    }
}

/// Everything the dashboard shows about one project folder in `~/UNO/data`.
#[derive(Default)]
pub struct Project {
    pub name: String,
    pub events: usize,
    pub first: String,
    pub last: String,
    pub approvals: usize,
    pub approvals_local: usize,
    pub smoke: usize,
    pub asked_owner: usize,
    pub edits_normal: usize,
    pub edits_review: usize,
    pub blocked: BTreeMap<String, usize>,
    pub agents: BTreeMap<String, usize>,
    pub per_day: BTreeMap<String, usize>,
    pub approvals_by_day: BTreeMap<String, usize>,
    pub recent: Vec<Event>,
    /// Newest heartbeat, if any.
    pub beat: Option<Event>,
    /// One entry per session with a heartbeat state, newest first.
    pub live: Vec<Live>,
    /// Latest `session-end` time by session id.
    pub ended: BTreeMap<String, String>,
    pub sessions: usize,
    pub tasks: Vec<Task>,
    /// v0.5.48: `ready` and `proposed` tasks in the order to do them (filled in `finish`).
    pub queue: Vec<crate::QueueItem>,
    /// v0.5.54: how other projects' tasks stand, for `<project>:T<n>` dependencies. Absent = missing.
    pub cross: BTreeMap<(String, String), crate::Cross>,
    /// Projects linked to this one in the registry (v0.5.54), sorted.
    pub linked: Vec<String>,
    /// Agent calls from Uno, oldest first (all of them, not only the recent feed).
    pub calls: Vec<Call>,
    /// `office.log` steps (start, tool, stop, return).
    pub steps: Vec<Step>,
    /// uno-report's latest server checks (`server-checks.json`), one per host.
    pub checks: Vec<HostCheck>,
    /// Ledger items of every task that has a ledger (v0.5.39).
    pub deliverables: Vec<Deliverable>,
    /// Test results of the tasks that have any, newest first (v0.5.60).
    pub tests: Vec<crate::TestResult>,
    /// `tokens.log` (v0.5.44): all tokens, by member and by day. Changes no count.
    pub tokens: TokenUse,
    pub tokens_by_member: BTreeMap<String, TokenUse>,
    pub tokens_by_day: BTreeMap<String, TokenUse>,
    /// v0.5.47: token use by member and model, judged in `finish` (largest first).
    pub models: Vec<ModelRow>,
    /// Refusals and crashes of UNO's hooks in the newest version used here (v0.5.63), and that version; see [`Project::judge_troubles`].
    pub troubles: Vec<crate::Trouble>,
    pub trouble_version: String,
    #[doc(hidden)]
    pub stops: crate::Stops,
    /// Token stops waiting for `finish`: Uno's line of a session often comes after its members'.
    /// Internal; public only so other crates can build a `Project { .., ..Default::default() }`.
    #[doc(hidden)]
    pub token_stops: Vec<TokenStop>,
}

#[doc(hidden)]
#[derive(Default)]
pub struct TokenStop {
    time: Option<i64>,
    session: String,
    /// The name as logged (`uno`, `core:developer`, `superpowers:x`, `Explore`).
    raw: String,
    who: String,
    model: String,
    expected: String,
    tokens: [u64; 4],
}

/// Who made a guarded call (`allowed` / `blocked`): the guards write `uno` for the main thread and
/// the agent type for a member since v0.5.22; older lines have no name, so nobody is named.
fn doer(raw: &str) -> String {
    if raw.is_empty() { String::new() } else { agent_name(raw) }
}

impl Project {
    pub fn count_status(&self, wanted: &[&str]) -> usize {
        self.tasks.iter().filter(|t| wanted.contains(&t.status.as_str())).count()
    }
    pub fn blocked_total(&self) -> usize {
        self.blocked.values().sum()
    }
    pub fn reviews(&self) -> usize {
        *self.agents.get("Epsilon").unwrap_or(&0)
    }
    pub fn open(&self) -> usize {
        self.tasks.iter().filter(|t| is_open(t)).count()
    }

    /// Ledger items of one task, in ledger order.
    pub fn deliverables_of(&self, task: &str) -> Vec<&Deliverable> {
        self.deliverables.iter().filter(|d| d.task == task).collect()
    }

    /// Ledger items of tasks still open (or with no row in `tasks.md`).
    pub fn open_task_deliverables(&self) -> Vec<&Deliverable> {
        self.deliverables.iter()
            .filter(|d| self.tasks.iter().find(|t| t.id == d.task).map(is_open).unwrap_or(true))
            .collect()
    }

    /// Items needing the owner's look (conditionally-complete or incomplete) in open tasks.
    pub fn attention(&self) -> usize {
        self.open_task_deliverables().into_iter().filter(|d| d.needs_attention()).count()
    }

    /// What the team did last: the newest logged event or heartbeat. A logged event says more,
    /// so it wins a tie. Session start and end are not activity.
    pub fn activity(&self) -> Option<&Event> {
        match (self.recent.first(), self.beat.as_ref()) {
            (Some(e), Some(b)) if b.time > e.time => Some(b),
            (Some(e), _) => Some(e),
            (None, b) => b,
        }
    }

    /// Count one audit record. Call [`Project::finish`] after the last one.
    pub fn apply(&mut self, r: &AuditRecord) {
        if r.action == "server-check" {
            // Server checks by uno-report, for the Office tab only: change no count.
            if !r.file.is_empty() {
                self.checks.retain(|c| c.target != r.file);
                self.checks.push(HostCheck { target: clip(&r.file, 120), up: r.state == "up", since: r.since.clone(), time: r.time.clone() });
            }
            return;
        }
        if r.action == "tokens" {
            // Token counts only: no event, no count, nothing in the feed.
            if r.tokens != [0; 4] && !r.time.is_empty() {
                let who = if r.name.is_empty() || r.name.eq_ignore_ascii_case("uno") { "Uno".to_string() } else { agent_name(&r.name) };
                self.tokens.add(r.tokens);
                self.tokens_by_member.entry(who.clone()).or_default().add(r.tokens);
                self.tokens_by_day.entry(r.time.chars().take(10).collect()).or_default().add(r.tokens);
                self.token_stops.push(TokenStop { time: crate::parse_time(&r.time), session: r.session.clone(), raw: clip(&r.name, 64), who, model: clip(&r.model, 64),
                                                  expected: clip(&r.expected, 64), tokens: r.tokens });
            }
            return;
        }
        if r.action == "office" {
            // Work trail for the Office tab only: changes no count.
            if !r.time.is_empty() && !r.session.is_empty() {
                self.steps.push(Step { time: r.time.clone(), session: r.session.clone(), agent: clip(&r.agent, 64), who: member(&r.name),
                                       kind: clip(&r.event, 12), tool: clip(&r.tool, 60) });
            }
            return;
        }
        if r.action == "heartbeat" {
            // Liveness only: not an event, so it changes no count and stays out of the feed.
            if !r.time.is_empty() && self.beat.as_ref().is_none_or(|b| r.time > b.time) {
                let who = if r.name.is_empty() { "Uno".to_string() } else { agent_name(&r.name) };
                self.beat = Some(Event { time: r.time.clone(), kind: EventKind::Tool { who, tool: clip(&r.tool, 60) } });
            }
            if !r.time.is_empty() && !r.session.is_empty() && !r.state.is_empty() {
                let who = if r.name.is_empty() { "Uno".to_string() } else { agent_name(&r.name) };
                self.live.push(Live { session: r.session.clone(), time: r.time.clone(), since: r.since.clone(), state: r.state.clone(), who, tool: clip(&r.tool, 60), task: clip(&r.task, 12), version: clip(&r.version, 20) });
            }
            return;
        }
        self.stops.see(r, doer(&r.name));
        self.events += 1;
        if r.action == "session-end" && r.time > *self.ended.entry(r.session.clone()).or_default() {
            self.ended.insert(r.session.clone(), r.time.clone());
        }
        let time = &r.time;
        let day: String = time.chars().take(10).collect();
        if !time.is_empty() {
            if self.first.is_empty() || *time < self.first {
                self.first = time.clone();
            }
            if *time > self.last {
                self.last = time.clone();
            }
            *self.per_day.entry(day.clone()).or_default() += 1;
        }
        let kind = match (r.event.as_str(), r.action.as_str()) {
            ("plan-approved", _) => {
                self.approvals += 1;
                *self.approvals_by_day.entry(day).or_default() += 1;
                // `local-ai` is the `uno` launcher's LiteLLM gateway (v0.5.55): not a local approval
                if !r.backend.is_empty() && r.backend != "anthropic" && r.backend != "local-ai" {
                    self.approvals_local += 1;
                }
                Some(EventKind::PlanApproved { task: r.task.clone() })
            }
            ("smoke", _) => {
                self.smoke += 1;
                Some(EventKind::Smoke)
            }
            (_, "blocked") => {
                let rule = [&r.rule, &r.zone, &r.tool].into_iter().find(|x| !x.is_empty()).cloned().unwrap_or_default();
                *self.blocked.entry(rule.clone()).or_default() += 1;
                Some(EventKind::Blocked { who: doer(&r.name), rule })
            }
            (_, "asked-owner") => {
                self.asked_owner += 1;
                Some(EventKind::AskedOwner { command: clip(&r.command, 60) })
            }
            (_, "allowed") => {
                match r.zone.as_str() {
                    "review" => self.edits_review += 1,
                    _ => self.edits_normal += 1,
                }
                Some(EventKind::Edited { who: doer(&r.name), file: clip(&r.file, 60) })
            }
            (_, "called") if matches!(r.tool.as_str(), "Agent" | "Task") => {
                let who = agent_name(&r.name);
                *self.agents.entry(who.clone()).or_default() += 1;
                if !time.is_empty() {
                    self.calls.push(Call { time: time.clone(), session: r.session.clone(), who: who.clone(), description: clip(&r.description, 120) });
                }
                Some(EventKind::Agent { who, description: clip(&r.description, 60) })
            }
            (_, "called") => Some(EventKind::Skill { name: r.name.clone() }),
            _ => None,
        };
        if let (Some(kind), false) = (kind, time.is_empty()) {
            self.recent.push(Event { time: time.clone(), kind });
        }
    }

    /// Newest events first, at most [`RECENT_KEEP`].
    pub fn finish(&mut self) {
        let cross = &self.cross;
        self.queue = crate::queue(&self.tasks, |p, t| {
            cross.get(&(p.to_string(), t.to_string())).copied().unwrap_or(crate::Cross::Missing)
        });
        let ended = &self.ended;
        self.live.retain(|l| ended.get(&l.session).is_none_or(|end| *end < l.time));
        self.live.sort_by(|a, b| b.time.cmp(&a.time));
        self.recent.sort_by(|a, b| b.time.cmp(&a.time));
        self.recent.truncate(RECENT_KEEP);
        self.judge_models();
    }

    /// Fill `troubles` from the records applied so far. `now`: Unix seconds, `None` = no time limit.
    pub fn judge_troubles(&mut self, now: Option<i64>) {
        (self.trouble_version, self.troubles) = self.stops.judge(now);
    }

    /// Ones that did not use the model they should have (see [`fit`]).
    pub fn model_mismatches(&self) -> usize {
        self.models.iter().map(|m| m.mismatches).sum()
    }

    fn judge_models(&mut self) {
        let mut lead: BTreeMap<&str, BTreeSet<String>> = BTreeMap::new();
        for s in self.token_stops.iter().filter(|s| s.who == "Uno" && !s.model.is_empty()) {
            lead.entry(&s.session).or_default().insert(s.model.clone());
        }
        let none = BTreeSet::new();
        let mut rows: BTreeMap<(String, String), ModelRow> = BTreeMap::new();
        for s in &self.token_stops {
            let row = rows.entry((s.who.clone(), s.model.clone())).or_insert_with(|| ModelRow {
                member: s.who.clone(), model: s.model.clone(), ..Default::default() });
            row.tokens.add(s.tokens);
            row.stops += 1;
            row.seen(s.time, s.time);
            // Only UNO's own members (`core:`) are judged: other agents' pins are not known here.
            let f = if s.who == "Uno" {
                Fit::Lead
            } else if !s.raw.starts_with("core:") {
                Fit::Unknown
            } else {
                fit(&s.model, &s.expected, lead.get(s.session.as_str()).unwrap_or(&none))
            };
            match f {
                Fit::Lead => row.lead = true,
                Fit::Mismatch => {
                    row.mismatches += 1;
                    row.mismatched = row.mismatched.max(s.time);
                }
                Fit::Unknown => row.unknown += 1,
                Fit::Match => {}
            }
        }
        let mut models: Vec<ModelRow> = rows.into_values().collect();
        models.sort_by_key(|m| std::cmp::Reverse(m.tokens.fresh()));
        self.models = models;
    }
}

#[cfg(test)]
mod tests {
    use crate::*;

    fn rec(f: impl FnOnce(&mut AuditRecord)) -> AuditRecord {
        let mut r = AuditRecord::default();
        f(&mut r);
        r
    }

    fn agent_call(time: &str) -> AuditRecord {
        rec(|r| { r.action = "called".into(); r.tool = "Agent".into(); r.name = "core:intake-triager".into(); r.description = "Write spec".into(); r.session = "s1".into(); r.time = time.into(); })
    }
    fn beat(time: &str, tool: &str, name: &str) -> AuditRecord {
        rec(|r| { r.action = "heartbeat".into(); r.tool = tool.into(); r.name = name.into(); r.session = "s1".into(); r.time = time.into(); })
    }
    fn built(records: &[AuditRecord]) -> Project {
        let mut p = Project::default();
        for r in records { p.apply(r); }
        p.finish();
        p
    }

    #[test]
    fn session_start_and_end_are_not_activity() {
        let p = built(&[
            agent_call("2026-01-02T03:05:49+00:00"),
            rec(|r| { r.action = "session-start".into(); r.session = "s2".into(); r.time = "2026-01-02T03:47:38+00:00".into(); }),
            rec(|r| { r.action = "session-end".into(); r.session = "s2".into(); r.time = "2026-01-02T03:47:56+00:00".into(); }),
        ]);
        assert_eq!(p.activity().map(|e| e.time.clone()), Some("2026-01-02T03:05:49+00:00".into()));
    }

    #[test]
    fn newer_heartbeat_is_the_activity() {
        let p = built(&[agent_call("2026-01-02T03:00:00+00:00"), beat("2026-01-02T03:10:00+00:00", "Read", "")]);
        let a = p.activity().unwrap();
        assert_eq!((a.time.as_str(), &a.kind), ("2026-01-02T03:10:00+00:00", &EventKind::Tool { who: "Uno".into(), tool: "Read".into() }));
    }

    #[test]
    fn heartbeat_names_the_subagent() {
        let p = built(&[beat("2026-01-02T03:10:00+00:00", "Grep", "core:codebase-explorer")]);
        assert_eq!(p.activity().unwrap().kind, EventKind::Tool { who: "Beta".into(), tool: "Grep".into() });
    }

    #[test]
    fn heartbeat_is_not_counted_or_listed() {
        let p = built(&[beat("2026-01-02T03:10:00+00:00", "Read", "")]);
        assert_eq!((p.events, p.per_day.len(), p.recent.len()), (0, 0, 0));
        assert!(p.first.is_empty() && p.last.is_empty() && p.agents.is_empty() && p.blocked.is_empty());
    }

    #[test]
    fn logged_event_wins_over_older_or_same_time_heartbeat() {
        for t in ["2026-01-02T03:00:00+00:00", "2026-01-02T02:59:00+00:00"] {
            let p = built(&[agent_call("2026-01-02T03:00:00+00:00"), beat(t, "Agent", "")]);
            assert!(matches!(p.activity().unwrap().kind, EventKind::Agent { .. }), "{t}");
        }
    }

    fn live(session: &str, time: &str, state: &str, task: &str) -> AuditRecord {
        rec(|r| { r.action = "heartbeat".into(); r.session = session.into(); r.time = time.into(); r.since = time.into(); r.state = state.into(); r.tool = "Bash".into(); r.task = task.into(); })
    }

    #[test]
    fn each_session_has_its_own_live_entry_newest_first() {
        let p = built(&[live("a", "2026-01-02T03:00:00+00:00", "running", "T38"), live("b", "2026-01-02T03:01:00+00:00", "waiting", "")]);
        let got: Vec<_> = p.live.iter().map(|l| (l.session.as_str(), l.state.as_str(), l.task.as_str(), l.who.as_str(), l.tool.as_str())).collect();
        assert_eq!(got, [("b", "waiting", "", "Uno", "Bash"), ("a", "running", "T38", "Uno", "Bash")]);
        assert_eq!((p.events, p.recent.len()), (0, 0));
    }

    #[test]
    fn ended_session_has_no_live_entry_unless_it_came_back() {
        let end = |t: &str| rec(|r| { r.action = "session-end".into(); r.session = "a".into(); r.time = t.into(); });
        let gone = built(&[end("2026-01-02T03:05:00+00:00"), live("a", "2026-01-02T03:00:00+00:00", "running", "")]);
        assert!(gone.live.is_empty());
        let back = built(&[end("2026-01-02T03:05:00+00:00"), live("a", "2026-01-02T03:06:00+00:00", "running", "")]);
        assert_eq!(back.live.len(), 1);
    }

    #[test]
    fn heartbeat_without_state_has_no_live_entry() {
        let p = built(&[beat("2026-01-02T03:10:00+00:00", "Read", "")]);
        assert!(p.live.is_empty() && p.beat.is_some());
    }

    #[test]
    fn apply_plan_approved_local_backend() {
        let mut p = Project::default();
        p.apply(&rec(|r| { r.event = "plan-approved".into(); r.backend = "ollama".into(); r.task = "T3".into(); r.time = "2026-01-02T10:00".into(); }));
        assert_eq!((p.approvals, p.approvals_local), (1, 1));
        assert_eq!(p.approvals_by_day["2026-01-02"], 1);
        assert_eq!(p.recent[0].kind, EventKind::PlanApproved { task: "T3".into() });
    }

    #[test]
    fn apply_plan_approved_anthropic_is_not_local() {
        let mut p = Project::default();
        p.apply(&rec(|r| { r.event = "plan-approved".into(); r.backend = "anthropic".into(); r.time = "2026-01-02T10:00".into(); }));
        assert_eq!((p.approvals, p.approvals_local), (1, 0));
    }

    #[test]
    fn local_ai_backend_is_not_local() {
        let mut p = Project::default();
        p.apply(&rec(|r| { r.event = "plan-approved".into(); r.backend = "local-ai".into(); r.time = "2026-01-02T10:00".into(); }));
        assert_eq!((p.approvals, p.approvals_local), (1, 0));
    }

    #[test]
    fn apply_blocked_falls_back_rule_zone_tool() {
        let mut p = Project::default();
        p.apply(&rec(|r| { r.action = "blocked".into(); r.zone = "forbidden".into(); r.tool = "Edit".into(); r.time = "2026-01-02T10:00".into(); }));
        assert_eq!(p.blocked["forbidden"], 1);
        assert_eq!(p.blocked_total(), 1);
        assert_eq!(p.recent[0].kind, EventKind::Blocked { who: String::new(), rule: "forbidden".into() });
    }

    #[test]
    fn server_checks_change_no_count_and_keep_the_latest_per_host() {
        let mut p = Project::default();
        for (state, time) in [("up", "2026-01-02T10:00:00+00:00"), ("down", "2026-01-02T10:05:00+00:00")] {
            p.apply(&rec(|r| { r.action = "server-check".into(); r.file = "uat.example:8080".into(); r.state = state.into(); r.since = time.into(); r.time = time.into(); }));
        }
        assert_eq!(p.events, 0);
        assert_eq!(p.checks, vec![HostCheck { target: "uat.example:8080".into(), up: false, since: "2026-01-02T10:05:00+00:00".into(), time: "2026-01-02T10:05:00+00:00".into() }]);
    }

    #[test]
    fn edits_and_blocks_carry_the_member() {
        let mut p = Project::default();
        p.apply(&rec(|r| { r.action = "allowed".into(); r.file = "src/a.ts".into(); r.name = "core:developer".into(); r.time = "2026-01-02T10:00".into(); }));
        p.apply(&rec(|r| { r.action = "blocked".into(); r.rule = "lead-delegates".into(); r.name = "uno".into(); r.time = "2026-01-02T10:01".into(); }));
        assert_eq!(p.recent[0].kind, EventKind::Edited { who: "Mu".into(), file: "src/a.ts".into() });
        assert_eq!(p.recent[1].kind, EventKind::Blocked { who: "Uno".into(), rule: "lead-delegates".into() });
        assert_eq!(p.edits_normal, 1);
        assert!(p.agents.is_empty(), "an edit is not an agent call");
    }

    #[test]
    fn apply_without_time_counts_event_only() {
        let mut p = Project::default();
        p.apply(&rec(|r| r.event = "smoke".into()));
        assert_eq!((p.events, p.smoke), (1, 1));
        assert!(p.per_day.is_empty());
        assert!(p.recent.is_empty());
        assert!(p.first.is_empty() && p.last.is_empty());
    }

    #[test]
    fn apply_called_agent_maps_name() {
        let mut p = Project::default();
        p.apply(&rec(|r| { r.action = "called".into(); r.tool = "Agent".into(); r.name = "core:security-reviewer".into(); r.description = "Review".into(); r.time = "2026-01-02T10:00".into(); }));
        assert_eq!(p.agents["Epsilon"], 1);
        assert_eq!(p.reviews(), 1);
        assert_eq!(p.recent[0].kind, EventKind::Agent { who: "Epsilon".into(), description: "Review".into() });
    }

    #[test]
    fn apply_called_skill_and_edits_and_owner() {
        let mut p = Project::default();
        p.apply(&rec(|r| { r.action = "called".into(); r.tool = "Skill".into(); r.name = "core:work".into(); r.time = "t1".into(); }));
        p.apply(&rec(|r| { r.action = "allowed".into(); r.zone = "review".into(); r.file = "a".into(); r.time = "t2".into(); }));
        p.apply(&rec(|r| { r.action = "allowed".into(); r.file = "b".into(); r.time = "t3".into(); }));
        p.apply(&rec(|r| { r.action = "asked-owner".into(); r.command = "x".repeat(70); r.time = "t4".into(); }));
        assert_eq!((p.edits_review, p.edits_normal, p.asked_owner), (1, 1, 1));
        assert_eq!(p.recent[0].kind, EventKind::Skill { name: "core:work".into() });
        assert_eq!(p.recent[3].kind, EventKind::AskedOwner { command: format!("{}…", "x".repeat(60)) });
    }

    #[test]
    fn first_and_last_track_extremes() {
        let mut p = Project::default();
        for t in ["2026-01-05T00:00", "2026-01-01T00:00", "2026-01-09T00:00"] {
            p.apply(&rec(|r| { r.event = "smoke".into(); r.time = t.into(); }));
        }
        assert_eq!((p.first.as_str(), p.last.as_str()), ("2026-01-01T00:00", "2026-01-09T00:00"));
        assert_eq!(p.per_day.len(), 3);
    }

    #[test]
    fn finish_keeps_newest_40() {
        let mut p = Project::default();
        for i in 0..45 {
            p.apply(&rec(|r| { r.event = "smoke".into(); r.time = format!("2026-01-01T00:{i:02}"); }));
        }
        p.finish();
        assert_eq!(p.recent.len(), RECENT_KEEP);
        assert_eq!(p.recent[0].time, "2026-01-01T00:44");
    }

    #[test]
    fn is_open_excludes_done_merged_dropped_wont() {
        let t = |s: &str| Task { id: "T1".into(), title: String::new(), status: s.into(), ..Default::default() };
        for s in ["done", "merged", "dropped", "won't", "wont"] {
            assert!(!is_open(&t(s)), "{s}");
        }
        assert!(is_open(&t("open")) && is_open(&t("")));
    }

    #[test]
    fn count_status_and_open() {
        let t = |s: &str| Task { id: "T1".into(), title: String::new(), status: s.into(), ..Default::default() };
        let p = Project { tasks: vec![t("done"), t("merged"), t("open"), t("dropped")], ..Default::default() };
        assert_eq!(p.count_status(DONE), 2);
        assert_eq!(p.count_status(DROPPED), 1);
        assert_eq!(p.open(), 1);
    }

    #[test]
    fn agent_name_known_and_unknown() {
        assert_eq!(agent_name("core:architect"), "Lambda");
        assert_eq!(agent_name("core:developer"), "Mu");
        assert_eq!(agent_name("x:foo"), "foo");
        assert_eq!(agent_name("plain"), "plain");
    }

    #[test]
    fn clip_counts_chars_not_bytes() {
        assert_eq!(clip("สวัสดีครับ", 3), "สวั…");
        assert_eq!(clip("abc", 3), "abc");
    }

    #[test]
    fn attention_counts_open_tasks_only() {
        let task = |id: &str, status: &str| Task { id: id.into(), title: String::new(), status: status.into(), ..Default::default() };
        let item = |task: &str, status: &str| Deliverable { task: task.into(), id: "L1".into(), rule: "gamma-ui".into(),
                                                          status: status.into(), reason: "no-preview".into() };
        let p = Project {
            tasks: vec![task("T1", "in-review"), task("T2", "done")],
            deliverables: vec![item("T1", "conditionally-complete"), item("T1", "done"), item("T2", "incomplete"),
                               item("T9", "incomplete")],
            ..Default::default()
        };
        assert_eq!(p.attention(), 2, "T1's item and T9 (no task row) count; done task T2 does not");
        assert_eq!(p.deliverables_of("T1").len(), 2);
    }

    #[test]
    fn tokens_add_up_by_member_and_day_without_changing_any_count() {
        let tk = |time: &str, name: &str, t: [u64; 4]| rec(|r| { r.action = "tokens".into(); r.time = time.into(); r.name = name.into(); r.tokens = t; });
        let p = built(&[
            tk("2026-01-02T03:05:49+00:00", "uno", [10, 20, 300, 40]),
            tk("2026-01-02T04:00:00+00:00", "core:doc-writer", [1, 2, 3, 4]),
            tk("2026-01-03T04:00:00+00:00", "uno", [5, 5, 0, 0]),
            tk("2026-01-03T05:00:00+00:00", "uno", [0, 0, 0, 0]),
        ]);
        assert_eq!((p.tokens.input, p.tokens.output, p.tokens.cache_read, p.tokens.cache_write), (16, 27, 303, 44));
        assert_eq!(p.tokens.fresh(), 16 + 27 + 44);
        assert_eq!(p.tokens_by_day.len(), 2, "an all-zero line adds nothing");
        assert_eq!(p.tokens_by_member["Uno"].input, 15);
        assert!(p.tokens_by_member.len() == 2);
        assert!(p.recent.is_empty() && p.tasks.is_empty(), "token lines are not events");
        assert_eq!(p.tokens.cache_share(), 303 * 100 / (303 + 16 + 44));
        assert_eq!(Project::default().tokens.cache_share(), 0);
    }

    #[test]
    fn models_group_by_member_and_model_and_flag_mismatches() {
        let tk = |s: &str, name: &str, model: &str, exp: &str| rec(|r| {
            r.action = "tokens".into(); r.time = "2026-01-02T03:00:00+00:00".into(); r.session = s.into();
            r.name = name.into(); r.model = model.into(); r.expected = exp.into(); r.tokens = [1000, 1000, 0, 0];
        });
        let p = built(&[
            tk("s1", "core:developer", "qwen3.8:27b", ""),
            tk("s1", "core:doc-writer", "claude-opus-5-5", ""),
            tk("s1", "uno", "claude-opus-5-5", ""),
            tk("s2", "core:test-writer", "claude-opus-5-5", ""),
            tk("s1", "superpowers:code-reviewer", "claude-sonnet-5-5", ""),
            tk("s1", "Explore", "claude-haiku-5-5", ""),
        ]);
        let row = |m: &str| p.models.iter().find(|r| r.member == m).unwrap();
        assert_eq!((row("Mu").model.as_str(), row("Mu").mismatches, row("Mu").stops), ("qwen3.8:27b", 1, 1));
        assert_eq!((row("Theta").mismatches, row("Theta").unknown), (0, 0));
        assert_eq!(row("Delta").unknown, 1);
        assert!(row("Uno").lead && row("Uno").mismatches == 0);
        assert_eq!(p.model_mismatches(), 1, "agents UNO does not own are not judged");
        assert_eq!(p.models.len(), 6);
        assert_eq!(p.models.iter().filter(|r| r.model.contains("sonnet") || r.model.contains("haiku")).map(|r| r.unknown).sum::<usize>(), 2);
        assert_eq!(p.tokens.input, 6000, "totals unchanged");
        assert!(p.recent.is_empty());
    }

    #[test]
    fn models_keep_first_and_last_use() {
        let (early, late) = ("2026-01-02T03:00:00+00:00", "2026-01-03T03:00:00+00:00");
        let tk = |time: &str| rec(|r| {
            r.action = "tokens".into(); r.time = time.into(); r.session = "s1".into();
            r.name = "core:developer".into(); r.model = "claude-opus-5-5".into(); r.tokens = [1000, 0, 0, 0];
        });
        let p = built(&[tk(late), tk(early), tk("")]);
        assert_eq!(p.models.len(), 1);
        assert_eq!((p.models[0].stops, p.models[0].first, p.models[0].last), (2, crate::parse_time(early), crate::parse_time(late)), "a line with no time is not counted");
    }

    #[test]
    fn model_times_compare_across_utc_offsets() {
        let tk = |time: &str, name: &str, model: &str| rec(|r| {
            r.action = "tokens".into(); r.time = time.into(); r.session = "s1".into();
            r.name = name.into(); r.model = model.into(); r.expected = "opus".into(); r.tokens = [1000, 0, 0, 0];
        });
        // Mu ran at 02:00Z, before Uno's first 5.6 run at 03:00Z, though "09:00" sorts after "03:00"
        let idle = built(&[tk("2026-01-02T09:00:00+07:00", "core:developer", "claude-opus-5-5"), tk("2026-01-02T03:00:00+00:00", "uno", "claude-opus-5-6")]);
        assert_eq!(crate::behind(&idle.models, "Mu"), None);
        assert_eq!(crate::last_used(&idle.models, "opus").unwrap().to_string(), "5.6");
        let late = built(&[tk("2026-01-02T03:00:00+00:00", "core:developer", "claude-opus-5-5"), tk("2026-01-02T09:00:00+07:00", "uno", "claude-opus-5-6")]);
        assert!(crate::behind(&late.models, "Mu").is_some());
    }
}
