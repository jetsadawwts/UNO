//! Operating-system adapters: local time and the server check (a TCP connection, nothing sent).
use std::net::{TcpStream, ToSocketAddrs};
use std::process::Command;
use std::time::Duration;

use app::ports::Clock;

mod setup;
mod state;
mod vault;
pub use setup::setup_auth;
pub use state::FileAuthState;
pub use vault::{passwd_home, qr_unicode, random_bytes, settings_writable, vault_dir, OsVault};

/// Local time from `date`, as `YYYY-MM-DD HH:MM`; empty when `date` cannot run.
pub struct SystemClock;

impl Clock for SystemClock {
    fn now(&self) -> String {
        Command::new("date").arg("+%Y-%m-%d %H:%M").output().ok()
            .map(|o| String::from_utf8_lossy(&o.stdout).trim().to_string()).unwrap_or_default()
    }
    fn secs(&self) -> Option<i64> {
        std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).ok().map(|d| d.as_secs() as i64)
    }
}

/// Current time in UTC as RFC 3339 (`2026-01-02T03:04:05+00:00`), from `date -u`.
pub fn utc_now() -> String {
    Command::new("date").args(["-u", "+%Y-%m-%dT%H:%M:%S+00:00"]).output().ok()
        .map(|o| String::from_utf8_lossy(&o.stdout).trim().to_string()).unwrap_or_default()
}

/// `host`, `host:port` or a URL → host and port (80, or 443 for `https://`).
pub fn host_port(target: &str) -> Option<(String, u16)> {
    let (scheme, rest) = target.split_once("://").unwrap_or(("http", target));
    let authority = rest.split(['/', '?', '#']).next()?.rsplit('@').next()?;
    let default = if scheme.eq_ignore_ascii_case("https") { 443 } else { 80 };
    let (host, port) = match authority.rsplit_once(':') {
        Some((h, p)) if !h.contains(']') || h.ends_with(']') => (h, p.parse().ok()?),
        _ => (authority, default),
    };
    (!host.is_empty()).then(|| (host.trim_matches(['[', ']']).to_string(), port))
}

/// Does the host accept a TCP connection within `timeout`? Only the connection is opened and
/// closed: no request is sent and nothing is read.
pub fn reachable(target: &str, timeout: Duration) -> bool {
    let Some((host, port)) = host_port(target) else { return false };
    let Ok(addrs) = (host.as_str(), port).to_socket_addrs() else { return false };
    addrs.into_iter().any(|a| TcpStream::connect_timeout(&a, timeout).is_ok())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn host_and_port_from_profile_entries() {
        assert_eq!(host_port("uat.example.org:28080"), Some(("uat.example.org".into(), 28080)));
        assert_eq!(host_port("https://app.example.org/health"), Some(("app.example.org".into(), 443)));
        assert_eq!(host_port("api.example.org"), Some(("api.example.org".into(), 80)));
        assert_eq!(host_port(concat!("http://u:p", "@", "h.example:81/x")), Some(("h.example".into(), 81)));
        assert_eq!(host_port("bad:port"), None);
    }

    #[test]
    fn reachable_only_while_something_listens() {
        let l = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        let target = format!("127.0.0.1:{}", l.local_addr().unwrap().port());
        assert!(reachable(&target, Duration::from_secs(2)));
        drop(l);
        assert!(!reachable(&target, Duration::from_secs(2)));
    }

    #[test]
    fn utc_now_is_rfc3339() {
        let n = utc_now();
        assert!(n.len() == 25 && n.ends_with("+00:00"), "{n}");
    }

    struct Dirs(std::path::PathBuf);
    impl Drop for Dirs {
        fn drop(&mut self) {
            let _ = std::fs::remove_dir_all(&self.0);
        }
    }
    fn dirs(tag: &str) -> Dirs {
        let d = std::env::temp_dir().join(format!("uno-writable-{}-{tag}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        for sub in ["home/UNO/data", "home/UNO/uno", "elsewhere/data", "elsewhere/uno"] {
            std::fs::create_dir_all(d.join(sub)).unwrap();
        }
        Dirs(d)
    }

    #[test]
    fn settings_are_writable_only_with_the_default_folders() {
        let d = dirs("plain");
        let home = d.0.join("home");
        let (data, uno) = (home.join("UNO/data"), home.join("UNO/uno"));
        assert!(settings_writable(&home, &data, &uno));
        // the same folders spelled differently still count
        assert!(settings_writable(&home, &home.join("UNO/./data"), &home.join("UNO/data/../uno")));
        assert!(!settings_writable(&home, &d.0.join("elsewhere/data"), &uno), "--data elsewhere");
        assert!(!settings_writable(&home, &data, &d.0.join("elsewhere/uno")), "--uno elsewhere");
        assert!(!settings_writable(&home, &d.0.join("missing"), &uno), "a folder that does not exist");
        assert!(!settings_writable(&d.0.join("nohome"), &data, &uno), "home without UNO folders");
    }

    #[cfg(unix)]
    #[test]
    fn a_symlink_to_the_default_folder_counts_as_it() {
        let d = dirs("link");
        let home = d.0.join("home");
        std::os::unix::fs::symlink(home.join("UNO/data"), d.0.join("data-link")).unwrap();
        assert!(settings_writable(&home, &d.0.join("data-link"), &home.join("UNO/uno")));
    }

    #[test]
    fn passwd_home_is_absolute_and_the_vault_lives_under_it() {
        let home = passwd_home().expect("this user has a passwd entry");
        assert!(home.is_absolute(), "{}", home.display());
        let v = OsVault::owner().unwrap();
        assert_eq!(v.dir(), home.join("UNO/data/.auth"));
    }

    #[test]
    fn clock_has_date_and_minutes() {
        let n = SystemClock.now();
        assert_eq!(n.len(), 16, "{n}");
        assert_eq!((&n[4..5], &n[10..11], &n[13..14]), ("-", " ", ":"));
    }
}
