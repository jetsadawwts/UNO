//! uno-report application layer: ports the adapters implement, and the use cases.
mod dashboard;
pub mod ports;
mod settings;
mod signature;
mod watch;

pub use dashboard::{build_dashboard, Dashboard};
pub use ports::{AuthVault, FileRef, SettingsStore, WriteError};
pub use settings::{apply_changes, ApplyResult};
pub use signature::signature;
pub use watch::Watch;
