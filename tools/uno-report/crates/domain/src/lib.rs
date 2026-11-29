//! uno-report domain: plain data and the rules that count it. No I/O.
mod agent;
mod event;
mod handoff;
mod project;
mod sessions;
mod task;

pub use agent::agent_name;
pub use event::{AuditRecord, Event, EventKind, HostCheck, Live};
pub use handoff::{handoffs, member, Call, Handoff, Step};
pub use project::Project;
pub use sessions::{open_sessions, parse_time, SESSION_IDLE_SECS};
pub use task::{clip, is_open, Task, DONE, DROPPED, RECENT_KEEP};
