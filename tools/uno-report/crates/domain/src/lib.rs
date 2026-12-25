//! uno-report domain: plain data and the rules that count it. No I/O.
mod agent;
mod deliverable;
mod event;
mod handoff;
mod model_fit;
mod model_version;
mod project;
mod queue;
mod sessions;
mod settings;
mod task;
mod testing;
mod trouble;
pub mod totp;

pub use agent::agent_name;
pub use deliverable::{ledger_counts, Deliverable};
pub use event::{AuditRecord, Event, EventKind, HostCheck, Live};
pub use model_fit::{fit, Fit, ModelRow};
pub use model_version::{behind, claude_version, last_used, Behind, Version};
pub use handoff::{handoffs, member, Call, Handoff, Step};
pub use project::{Project, TokenUse};
pub use queue::{queue, Cross, Group, QueueItem, Why};
pub use sessions::{open_sessions, format_time, parse_time, SESSION_IDLE_SECS};
pub use task::{clip, is_open, valid_project_name, Task, DONE, DROPPED, RECENT_KEEP};
pub use trouble::{Trouble, Stops, OFTEN};
pub use testing::{test_result, Case, Flow, Part, Screen, Sources, TestResult, Word};
pub use settings::{
    edit_preview, edit_registry, edit_team, edit_team_context_tokens, edit_team_fallback, edit_zones, host_allowed, host_entries, read_local_ai, read_preview, read_registry, read_team, read_team_context_tokens, read_zones, team_is_newer,
    validate, MEMBER_IDS,
    Change, FieldError, LocalAiState, LocalModel, RegistryEntry, SettingFile, Snapshot,
};
