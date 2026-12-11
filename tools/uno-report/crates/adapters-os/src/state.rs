//! The unlock counters in `<vault>/state.json` (with their mac; `Auth` checks and writes it) (mode 0600, folder 0700), shared by every
//! uno-report process of this user. Each update holds an exclusive `flock` on the file from the
//! read to the write, so two servers (or a restart) never lose or reset a failure.
use std::fs;
use std::io::{Read, Seek, SeekFrom, Write};
use std::os::unix::fs::{OpenOptionsExt, PermissionsExt};
use std::os::unix::io::AsRawFd;
use std::path::PathBuf;

use app::ports::{AuthStateStore, PauseState};
use serde_json::{json, Value};

pub struct FileAuthState {
    pub path: PathBuf,
}

fn parse(text: &str) -> PauseState {
    let v: Value = serde_json::from_str(text).unwrap_or(Value::Null);
    let n = |k: &str| v.get(k).and_then(Value::as_u64);
    PauseState {
        fails: n("fails").unwrap_or(0).min(u64::from(u32::MAX)) as u32,
        pause_until: n("pause_until").unwrap_or(0),
        pause_len: n("pause_len").unwrap_or(0),
        last_step: n("last_step"),
        mac: v.get("mac").and_then(Value::as_str).unwrap_or("").to_string(),
    }
}

fn render(s: &PauseState) -> String {
    json!({"fails": s.fails, "pause_until": s.pause_until, "pause_len": s.pause_len, "last_step": s.last_step, "mac": s.mac}).to_string()
}

/// Exclusive lock on `fd` until the file is closed (retries when a signal interrupts the wait).
fn lock_exclusive(fd: i32) -> std::io::Result<()> {
    loop {
        // SAFETY: flock on a descriptor this process owns; it only blocks.
        if unsafe { libc::flock(fd, libc::LOCK_EX) } == 0 {
            return Ok(());
        }
        let e = std::io::Error::last_os_error();
        if e.kind() != std::io::ErrorKind::Interrupted {
            return Err(e);
        }
    }
}

impl AuthStateStore for FileAuthState {
    fn update(&self, f: &mut dyn FnMut(&mut PauseState)) -> Result<(), String> {
        let shown = self.path.display();
        if let Some(dir) = self.path.parent() {
            crate::vault::private_dir(dir)?;
        }
        // O_NOFOLLOW: a link planted at the state path is refused, never followed
        let mut file = fs::OpenOptions::new()
            .read(true)
            .write(true)
            .create(true)
            .truncate(false)
            .mode(0o600)
            .custom_flags(libc::O_NOFOLLOW | libc::O_CLOEXEC)
            .open(&self.path)
            .map_err(|e| format!("cannot open {shown}: {e}"))?;
        lock_exclusive(file.as_raw_fd()).map_err(|e| format!("cannot lock {shown}: {e}"))?;
        file.set_permissions(fs::Permissions::from_mode(0o600)).map_err(|e| format!("cannot protect {shown}: {e}"))?;
        let mut bytes = Vec::new();
        file.read_to_end(&mut bytes).map_err(|e| format!("cannot read {shown}: {e}"))?;
        // bytes that are not text read like junk: an unsigned state (the 24 h pause applies)
        let text = String::from_utf8(bytes).unwrap_or_default();
        let before = parse(&text);
        let mut st = before.clone();
        f(&mut st);
        if st != before || text.trim().is_empty() {
            file.set_len(0).map_err(|e| format!("cannot write {shown}: {e}"))?;
            file.seek(SeekFrom::Start(0)).map_err(|e| format!("cannot write {shown}: {e}"))?;
            file.write_all(render(&st).as_bytes()).and_then(|_| file.sync_all()).map_err(|e| format!("cannot write {shown}: {e}"))?;
        }
        Ok(())
        // closing the file releases the lock
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn tmp(tag: &str) -> PathBuf {
        let d = std::env::temp_dir().join(format!("uno-state-{}-{tag}", std::process::id()));
        let _ = fs::remove_dir_all(&d);
        d
    }

    #[test]
    fn state_round_trips_with_private_modes() {
        let d = tmp("modes");
        let s = FileAuthState { path: d.join(".auth/state.json") };
        s.update(&mut |st| {
            assert_eq!(*st, PauseState::default());
            st.fails = 3;
            st.last_step = Some(42);
        })
        .unwrap();
        let other = FileAuthState { path: d.join(".auth/state.json") };
        other.update(&mut |st| assert_eq!((st.fails, st.last_step), (3, Some(42)))).unwrap();
        let mode = |p: PathBuf| fs::metadata(p).unwrap().permissions().mode() & 0o777;
        assert_eq!(mode(d.join(".auth")), 0o700);
        assert_eq!(mode(d.join(".auth/state.json")), 0o600);
        let _ = fs::remove_dir_all(&d);
    }

    #[test]
    fn concurrent_updates_never_lose_a_count() {
        let d = tmp("race");
        let path = d.join(".auth/state.json");
        std::thread::scope(|s| {
            for _ in 0..8 {
                let p = path.clone();
                s.spawn(move || {
                    let st = FileAuthState { path: p };
                    for _ in 0..25 {
                        st.update(&mut |x| x.fails += 1).unwrap();
                    }
                });
            }
        });
        FileAuthState { path }.update(&mut |x| assert_eq!(x.fails, 200)).unwrap();
        let _ = fs::remove_dir_all(&d);
    }

    #[test]
    fn a_link_at_the_state_path_is_refused() {
        let d = tmp("link");
        fs::create_dir_all(d.join(".auth")).unwrap();
        fs::write(d.join("elsewhere.json"), "{\"fails\":0}").unwrap();
        std::os::unix::fs::symlink(d.join("elsewhere.json"), d.join(".auth/state.json")).unwrap();
        let s = FileAuthState { path: d.join(".auth/state.json") };
        assert!(s.update(&mut |x| x.fails = 9).is_err());
        assert_eq!(fs::read_to_string(d.join("elsewhere.json")).unwrap(), "{\"fails\":0}");
        let _ = fs::remove_dir_all(&d);
    }

    #[test]
    fn junk_reads_as_a_fresh_state() {
        assert_eq!(parse("not json"), PauseState::default());
        assert_eq!(parse(""), PauseState::default());
        let s = PauseState { fails: 2, pause_until: 9, pause_len: 300, last_step: Some(7), mac: "ab".into() };
        assert_eq!(parse(&render(&s)), s);
    }
}
