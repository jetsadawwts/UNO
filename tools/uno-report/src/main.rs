//! uno-report: one local HTML page with the UNO dashboard and the manual.
//!
//! Composition root: parses the command line and wires the adapters to the use cases.
//! See `ARCHITECTURE.md` for the layers. Reads every project folder in the UNO data dir
//! (default `~/UNO/data`) and writes `<data>/uno-report.html`, or serves it live on
//! 127.0.0.1. No data leaves the machine and no external scripts or fonts are used; with `--serve`
//! it also opens a TCP connection to each host a project profile lists (server check, nothing sent).
//!
//! Usage: uno-report [--data DIR] [--out FILE] [--manual FILE] [--open] [--watch MINUTES] [--serve [--port N]]


use std::collections::BTreeMap;
use std::env;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::thread;
use std::time::Duration;

use clap::Parser;

use adapters_file::write_atomic;
use adapters_fs::{check_targets, FsSettings, manual_stamp, read_checks, write_checks, AuditSessions, FsChangeFeed, FsManual, FsStore};
use adapters_os::{reachable, utc_now, OsVault, SystemClock};
use adapters_web::{render_page, PageMode, Server};
use app::ports::{ChangeFeed, Clock, ManualSource, SessionProbe, SettingsStore};

/// Test seam: `UNO_REPORT_FAKE_SESSIONS="alpha=1,beta=0"` → fixed counts, `"none"` → lsof unavailable.
fn fake_sessions(v: &str) -> Option<BTreeMap<String, usize>> {
    if v == "none" {
        return None;
    }
    Some(v.split(',').filter_map(|kv| kv.split_once('=')).filter_map(|(k, n)| Some((k.to_string(), n.parse().ok()?))).collect())
}


/// Test seams: `UNO_REPORT_FAKE_NOW` fixes the clock, `UNO_REPORT_FAKE_SESSIONS` the session counts.
struct LocalClock;
impl Clock for LocalClock {
    fn now(&self) -> String {
        env::var("UNO_REPORT_FAKE_NOW").unwrap_or_else(|_| SystemClock.now())
    }
    fn secs(&self) -> Option<i64> {
        if env::var_os("UNO_REPORT_FAKE_NOW").is_some() { None } else { SystemClock.secs() }
    }
}
/// Open sessions from the data folder's audit events (`AuditSessions`), or the test seam.
struct LocalSessions(PathBuf);
impl SessionProbe for LocalSessions {
    fn open_sessions(&self) -> Option<BTreeMap<String, usize>> {
        match env::var("UNO_REPORT_FAKE_SESSIONS") {
            Ok(v) => fake_sessions(&v),
            Err(_) => AuditSessions { root: self.0.clone() }.open_sessions(),
        }
    }
}

fn build(data: &Path, uno: &Path, out: &Path, manual_path: &Path, watch: Option<u64>) -> Result<usize, String> {
    let d = app::build_dashboard(&FsStore { root: data.to_path_buf(), registry: Some(uno.join("registry").join("projects.yaml")) }, &LocalSessions(data.to_path_buf()), &LocalClock)?;
    let m = FsManual { en_path: manual_path.to_path_buf() }.manual();
    // The Settings tab shows the files read-only (a file page cannot edit anything).
    let (snapshot, _) = FsSettings { data: data.to_path_buf(), uno: uno.to_path_buf() }.snapshot();
    write_atomic(out, &render_page(&d, &m, &data.display().to_string(), &PageMode::File { watch }, None, Some(&snapshot)))?;
    Ok(d.projects.len())
}

/// Without file events (the watcher could not start) the page still updates every `TICK`.
struct TickOnly;
impl ChangeFeed for TickOnly {
    fn wait(&self, timeout: Duration) -> bool {
        thread::sleep(timeout);
        false
    }
}

/// Session counts have no events, so the watcher also re-checks every `TICK`.
const TICK: Duration = Duration::from_secs(5);

/// Background thread: file changes (or every `TICK`) → new signature → every live socket.
fn spawn_watcher(data: PathBuf, registry: PathBuf, manual_path: PathBuf, tx: tokio::sync::watch::Sender<String>) {
    thread::spawn(move || {
        let store = FsStore { root: data.clone(), registry: Some(registry) };
        let feed: Box<dyn ChangeFeed> = match FsChangeFeed::new(&data, &manual_path) {
            Ok(f) => Box::new(f),
            Err(e) => {
                eprintln!("uno-report: {e}; checking every {} s instead", TICK.as_secs());
                Box::new(TickOnly)
            }
        };
        let mut watch = app::Watch::new();
        loop {
            if let Some(sig) = watch.step(feed.as_ref(), &store, &manual_stamp(&manual_path), &LocalSessions(data.clone()), TICK) {
                tx.send_replace(sig);
            }
        }
    });
}

/// How often, and how long to wait for a host.
const CHECK_EVERY: Duration = Duration::from_secs(60);
const CHECK_TIMEOUT: Duration = Duration::from_secs(5);

/// Background thread (`--serve` only): every minute, try a TCP connection to each host the
/// project profiles list (`- Health:` or `- Allowed hosts:` under `## Preview`) and keep the
/// result in the project's `server-checks.json`. The file is rewritten only when a host goes up
/// or down (or the list changes), so the watcher refreshes the page only then.
fn spawn_server_checks(data: PathBuf) {
    thread::spawn(move || loop {
        for (dir, targets) in check_targets(&data) {
            let now = utc_now();
            let old = read_checks(&dir);
            let ups: Vec<bool> = thread::scope(|s| {
                let jobs: Vec<_> = targets.iter().map(|t| s.spawn(move || reachable(t, CHECK_TIMEOUT))).collect();
                jobs.into_iter().map(|j| j.join().unwrap_or(false)).collect()
            });
            let new: Vec<domain::HostCheck> = targets.iter().zip(ups).map(|(t, up)| {
                let since = old.iter().find(|c| &c.target == t && c.up == up).map(|c| c.since.clone()).unwrap_or_else(|| now.clone());
                domain::HostCheck { target: t.clone(), up, since, time: now.clone() }
            }).collect();
            let same = old.len() == new.len() && old.iter().zip(&new).all(|(a, b)| a.target == b.target && a.up == b.up);
            if !same {
                if let Err(e) = write_checks(&dir, &new) {
                    eprintln!("uno-report: cannot write {}: {e}", dir.join(adapters_fs::CHECKS_FILE).display());
                }
            }
        }
        thread::sleep(CHECK_EVERY);
    });
}

fn now() -> String {
    LocalClock.now()
}

const HELP: &str = "uno-report [--data DIR] [--out FILE] [--manual FILE] [--open] [--watch MINUTES] [--serve [--port N] [--no-server-checks]] [--uno DIR] [--setup-auth] [--version]\n\
                    \n  default data: ~/UNO/data, out: <data>/uno-report.html\n\
                    \n  manual: <data>/manual.md (English) and <data>/manual.th.md (Thai, optional)\n\
                    \n  --watch N  regenerate every N minutes until stopped (Ctrl+C)\n\
                    \n  --serve    live dashboard at http://localhost:8765 (127.0.0.1 only), updates within seconds\n\
                    \n  --no-server-checks  with --serve: do not check the hosts in the project profiles\n\
                    \n  --setup-auth  pair Google Authenticator for the Settings page (QR code + 10 recovery codes), then exit\n\
                    \n  --uno DIR  the UNO plugin folder (default ~/UNO/uno)";

/// Flags as in v0.5.12. Values are parsed leniently: a bad `--watch` means no watch, a bad
/// `--port` means 8765, and unknown arguments are ignored (`ignore_errors`).
#[derive(Parser)]
#[command(name = "uno-report", disable_help_flag = true, disable_version_flag = true, ignore_errors = true)]
struct Cli {
    #[arg(long)]
    data: Option<PathBuf>,
    #[arg(long)]
    uno: Option<PathBuf>,
    #[arg(long = "setup-auth")]
    setup_auth: bool,
    #[arg(long)]
    out: Option<PathBuf>,
    #[arg(long)]
    manual: Option<PathBuf>,
    #[arg(long)]
    open: bool,
    #[arg(long)]
    watch: Option<String>,
    #[arg(long)]
    serve: bool,
    #[arg(long = "no-server-checks")]
    no_server_checks: bool,
    #[arg(long)]
    port: Option<String>,
    #[arg(short = 'h', long = "help")]
    help: bool,
    #[arg(short = 'V', long = "version")]
    version: bool,
}

/// Make argv look like what v0.5.12 accepted before clap sees it: unknown arguments are
/// dropped (clap stops at the first one), and each flag keeps only its first occurrence
/// (v0.5.12 read the first value; clap rejects repeats). Value flags take the next argument.
fn known_args(args: impl Iterator<Item = String>) -> Vec<String> {
    const VALUE: &[&str] = &["--data", "--uno", "--out", "--manual", "--watch", "--port"];
    const SWITCH: &[&str] = &["--open", "--serve", "--no-server-checks", "--setup-auth", "--help", "-h", "--version", "-V"];
    let mut args = args;
    let mut out: Vec<String> = args.next().into_iter().collect();
    let mut seen: Vec<String> = Vec::new();
    while let Some(a) = args.next() {
        let key = if a == "-h" { "--help".to_string() } else { a.clone() };
        let first = !seen.contains(&key);
        if VALUE.contains(&a.as_str()) {
            if let Some(v) = args.next() {
                if first {
                    out.extend([a, v]);
                }
            }
        } else if SWITCH.contains(&a.as_str()) && first {
            out.push(a);
        }
        seen.push(key);
    }
    out
}

/// `git config user.name`, or `owner`.
fn git_user() -> String {
    Command::new("git").args(["config", "user.name"]).output().ok()
        .map(|o| String::from_utf8_lossy(&o.stdout).trim().to_string()).filter(|n| !n.is_empty()).unwrap_or_else(|| "owner".into())
}

fn unix_now() -> u64 {
    std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0)
}

/// Terminal-only pairing (see `adapters_os::setup_auth`). Always the owner's fixed vault
/// (`<passwd home>/UNO/data/.auth`, Keychain on macOS); `--data` does not move it.
fn run_setup_auth() -> Result<(), String> {
    use std::io::IsTerminal;
    let account = git_user();
    let tty = std::io::stdin().is_terminal() && std::io::stdout().is_terminal();
    let vault = OsVault::owner()?;
    adapters_os::setup_auth(tty, &mut std::io::stdin().lock(), &mut std::io::stdout(), &vault, &unix_now, &account, &adapters_os::random_bytes)
}

/// Settings may be written only when the server runs on the owner's default folders
/// (`<passwd home>/UNO/data` and `<passwd home>/UNO/uno`), so a server started on planted
/// folders can never edit the real registry. Unknown home → read-only.
fn settings_writable(data: &Path, uno: &Path) -> bool {
    adapters_os::passwd_home().is_some_and(|home| adapters_os::settings_writable(&home, data, uno))
}

fn main() {
    let cli = Cli::parse_from(known_args(env::args()));
    if cli.help {
        println!("{HELP}");
        return;
    }
    if cli.version {
        println!("uno-report {}", env!("CARGO_PKG_VERSION"));
        return;
    }
    let home = env::var("HOME").unwrap_or_default();
    let data = cli.data.unwrap_or_else(|| PathBuf::from(format!("{home}/UNO/data")));
    let out = cli.out.unwrap_or_else(|| data.join("uno-report.html"));
    if cli.setup_auth {
        if let Err(e) = run_setup_auth() {
            eprintln!("uno-report: {e}");
            std::process::exit(1);
        }
        return;
    }
    let manual_path = cli.manual.unwrap_or_else(|| data.join("manual.md"));
    let uno = cli.uno.unwrap_or_else(|| PathBuf::from(format!("{home}/UNO/uno")));
    let watch: Option<u64> = cli.watch.and_then(|v| v.parse().ok()).filter(|m| *m > 0);
    if cli.serve {
        let port: u16 = cli.port.and_then(|v| v.parse().ok()).unwrap_or(8765);
        let stamp_path = manual_path.clone();
        let (changes_tx, changes) = tokio::sync::watch::channel(String::new());
        spawn_watcher(data.clone(), uno.join("registry").join("projects.yaml"), manual_path.clone(), changes_tx);
        if !cli.no_server_checks {
            spawn_server_checks(data.clone());
        }
        let token = match adapters_os::random_bytes(32) {
            Ok(b) => b.iter().map(|x| format!("{x:02x}")).collect::<String>(),
            Err(e) => {
                eprintln!("uno-report: {e}");
                std::process::exit(1);
            }
        };
        let vault = match OsVault::owner() {
            Ok(v) => v,
            Err(e) => {
                eprintln!("uno-report: {e}");
                std::process::exit(1);
            }
        };
        let writable = settings_writable(&data, &uno);
        if !writable {
            eprintln!("uno-report: --data or --uno is not the default folder (~/UNO/data, ~/UNO/uno); the Settings tab is read-only");
        }
        let server = Server {
            port,
            store: FsStore { root: data.clone(), registry: Some(uno.join("registry").join("projects.yaml")) },
            manual: FsManual { en_path: manual_path },
            sessions: LocalSessions(data.clone()),
            clock: LocalClock,
            data_label: data.display().to_string(),
            manual_stamp: move || manual_stamp(&stamp_path),
            changes,
            settings: FsSettings { data: data.clone(), uno: uno.clone() },
            token,
            who: git_user(),
            unix_now,
            writable,
            auth_state: std::sync::Arc::new(adapters_os::FileAuthState { path: vault.state_path() }),
            vault,
        };
        let rt = tokio::runtime::Runtime::new().expect("tokio runtime");
        rt.block_on(server.run(cli.open));
        std::process::exit(0);
    }

    let run = || match build(&data, &uno, &out, &manual_path, watch) {
        Ok(n) => println!("uno-report: {} · {n} projects → {}", now(), out.display()),
        Err(e) => eprintln!("uno-report: {e}"),
    };
    run();
    if cli.open {
        let _ = Command::new("open").arg(&out).status();
    }
    if let Some(m) = watch {
        println!("uno-report: regenerating every {m} min (Ctrl+C to stop)");
        loop {
            thread::sleep(Duration::from_secs(m * 60));
            run();
        }
    }
}
