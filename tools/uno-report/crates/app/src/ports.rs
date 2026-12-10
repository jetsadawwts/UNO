//! Ports: what the use cases need from the outside world. Adapters implement them.
use std::collections::BTreeMap;

use domain::{AuditRecord, Deliverable, Task};

/// The raw files of one project folder, already parsed.
#[derive(Default)]
pub struct ProjectFiles {
    pub name: String,
    pub audit: Vec<AuditRecord>,
    pub tasks: Vec<Task>,
    /// Ledger items of the project's tasks (`tasks/<task>/ledger.json`, v0.5.39).
    pub deliverables: Vec<Deliverable>,
}

pub trait ProjectStore {
    /// Projects sorted by name. Folders starting with `_` or `.`, and folders with neither
    /// `audit.log` nor `tasks.md`, are left out. Err carries a message for people.
    fn projects(&self) -> Result<Vec<ProjectFiles>, String>;
    /// Cheap fingerprint (sizes and modification times) of the files the page shows.
    fn stamp(&self) -> String;
}

/// Manual source text (Markdown) in each language, and where it was looked for.
pub struct ManualText {
    pub en: Option<String>,
    pub th: Option<String>,
    pub location: String,
}

pub trait ManualSource {
    fn manual(&self) -> ManualText;
}

pub trait SessionProbe {
    /// Open Claude Code sessions by project name; None when they cannot be counted.
    fn open_sessions(&self) -> Option<BTreeMap<String, usize>>;
}

pub trait Clock {
    /// Local time as `YYYY-MM-DD HH:MM`.
    fn now(&self) -> String;
}

pub trait ChangeFeed {
    /// Block up to `timeout`; true when watched files changed (already debounced).
    fn wait(&self, timeout: std::time::Duration) -> bool;
}

/// A file the Settings page may change. Labels double as keys of the `rev` map.
#[derive(Clone, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub enum FileRef {
    Registry,
    /// Project profile, by project name.
    Profile(String),
    /// `.uno/zones` of a project, by project name.
    Zones(String),
}

impl FileRef {
    /// `registry`, `profile:<name>` or `zones:<name>`.
    pub fn label(&self) -> String {
        match self {
            FileRef::Registry => "registry".into(),
            FileRef::Profile(n) => format!("profile:{n}"),
            FileRef::Zones(n) => format!("zones:{n}"),
        }
    }
}

#[derive(Debug, PartialEq, Eq)]
pub enum WriteError {
    /// The file changed since `old_rev` was read.
    Stale,
    /// The adapter will not write this file (outside the allowed set).
    Refused(String),
    Io(String),
}

pub trait SettingsStore {
    /// Current settings, and the sha256 hex of each file as read, keyed by `FileRef::label()`.
    fn snapshot(&self) -> (domain::Snapshot, BTreeMap<String, String>);
    /// Replace the file when its current rev is still `old_rev`.
    fn write(&self, file: &FileRef, old_rev: &str, text: String) -> Result<(), WriteError>;
    fn read(&self, file: &FileRef) -> Option<String>;
    /// Append one history line (a JSON object); never put a code in it.
    fn log(&self, line: serde_json::Value);
    /// The newest `n` history lines, newest first (the page shows the last 20).
    fn history(&self, _n: usize) -> Vec<serde_json::Value> {
        Vec::new()
    }
    fn auto_lock_minutes(&self) -> u32;
    fn set_auto_lock_minutes(&self, m: u32) -> Result<(), String>;
}

pub trait AuthVault {
    fn secret(&self) -> Option<Vec<u8>>;
    fn recovery_hashes(&self) -> Vec<String>;
    fn burn_recovery(&self, hash: &str) -> Result<(), String>;
}

/// Unlock counters shared by every uno-report process of this user (sessions are not in it: they
/// stay in the memory of the process that made them).
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct PauseState {
    /// Wrong codes in a row.
    pub fails: u32,
    /// Unix seconds; no 6-digit code is checked before then.
    pub pause_until: u64,
    /// Length of the last pause; the next one doubles it (0 = none yet).
    pub pause_len: u64,
    /// Newest TOTP step accepted; that step and older ones never work again.
    pub last_step: Option<u64>,
}

pub trait AuthStateStore {
    /// Read the state, let `f` change it and write it back, all under one exclusive lock, so
    /// two processes never interleave. Err when the state cannot be read or written safely.
    fn update(&self, f: &mut dyn FnMut(&mut PauseState)) -> Result<(), String>;
}

/// The state in this process only (tests, and nothing else).
#[derive(Default)]
pub struct MemoryAuthState(std::sync::Mutex<PauseState>);

impl AuthStateStore for MemoryAuthState {
    fn update(&self, f: &mut dyn FnMut(&mut PauseState)) -> Result<(), String> {
        f(&mut self.0.lock().unwrap_or_else(|e| e.into_inner()));
        Ok(())
    }
}
