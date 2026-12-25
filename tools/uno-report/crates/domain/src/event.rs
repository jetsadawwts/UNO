/// One line of `audit.log`, as plain strings. Missing fields are empty.
#[derive(Default, Clone, Debug, PartialEq)]
pub struct AuditRecord {
    pub time: String,
    pub event: String,
    pub action: String,
    pub backend: String,
    pub task: String,
    pub rule: String,
    pub zone: String,
    pub tool: String,
    pub command: String,
    pub file: String,
    pub name: String,
    pub description: String,
    /// Claude Code session id, when the hook knew it.
    pub session: String,
    /// Heartbeat only: running, between, waiting, done or error, and since when.
    pub state: String,
    pub since: String,
    /// Why a hook refused, or what it crashed on (v0.5.63).
    pub reason: String,
    /// Version of the plugin whose hook wrote it: heartbeat, `session-start` and `hook-error`.
    pub version: String,
    /// `office.log` only: Claude Code agent id of a subagent.
    pub agent: String,
    /// `tokens.log` only: input, output, cache read and cache write token counts of one stop.
    pub tokens: [u64; 4],
    /// `tokens.log` only (v0.5.47): the model used, and the `model:` pinned for the member ("" = none).
    pub model: String,
    pub expected: String,
}

/// Result of uno-report's server check for one host of a project (`server-checks.json`).
#[derive(Clone, Debug, PartialEq)]
pub struct HostCheck {
    /// `host[:port]` or the URL from the project profile.
    pub target: String,
    pub up: bool,
    /// When the host went up or down (RFC 3339); `time` is the latest check.
    pub since: String,
    pub time: String,
}

/// What one session is doing now, from its heartbeat file.
#[derive(Clone, Debug, PartialEq)]
pub struct Live {
    pub session: String,
    pub time: String,
    pub since: String,
    pub state: String,
    pub who: String,
    pub tool: String,
    pub task: String,
    pub version: String,
}

/// What an activity-feed entry says happened. Text for people is made by the views.
#[derive(Clone, Debug, PartialEq)]
pub enum EventKind {
    PlanApproved { task: String },
    Smoke,
    /// `who`: the member whose call was stopped (`Uno` for the main thread).
    Blocked { who: String, rule: String },
    AskedOwner { command: String },
    Edited { who: String, file: String },
    Agent { who: String, description: String },
    Skill { name: String },
    /// Latest tool use, from the heartbeat hook.
    Tool { who: String, tool: String },
}

#[derive(Clone, Debug, PartialEq)]
pub struct Event {
    pub time: String,
    pub kind: EventKind,
}
