//! HTML views, charts, assets and the local live server.
mod api;
mod assets;
mod auth;
mod charts;
mod home;
mod html;
mod manual;
mod manual_doc;
mod office;
mod panes;
mod project_page;
mod stats;
mod tests_tab;
mod server;
mod settings_view;
mod views;

pub(crate) use assets::*;
pub(crate) use charts::*;
pub(crate) use html::*;
pub(crate) use office::*;
pub use manual::manual_html;
pub use manual_doc::{md_to_html, parse_manual, Job, ManualDoc, Topic};
pub use panes::{diff_message, render_panes, Panes};
pub use auth::{Auth, UnlockError};
pub use server::Server;
pub use settings_view::settings_view;
pub use views::{render_page, PageMode};
