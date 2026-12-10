//! The unlock pause is shared by every uno-report process through `<vault>/state.json` (C2):
//! a restart or a second server does not reset it.
use std::path::PathBuf;
use std::sync::{Arc, Mutex};

use adapters_os::FileAuthState;
use adapters_web::{Auth, UnlockError};
use app::ports::{AuthStateStore, AuthVault};
use domain::totp::{code_at, sha256_hex};

const SECRET: &[u8] = b"12345678901234567890";
const T0: u64 = 1_700_000_000;
const RECOVERY: &str = "ABCDE23456";

struct Vault(Mutex<Vec<String>>);
impl AuthVault for Vault {
    fn secret(&self) -> Option<Vec<u8>> {
        Some(SECRET.to_vec())
    }
    fn recovery_hashes(&self) -> Vec<String> {
        self.0.lock().unwrap().clone()
    }
    fn burn_recovery(&self, hash: &str) -> Result<(), String> {
        let mut g = self.0.lock().unwrap();
        let before = g.len();
        g.retain(|h| h != hash);
        if g.len() == before { Err("not found".into()) } else { Ok(()) }
    }
}
fn vault() -> Vault {
    Vault(Mutex::new(vec![sha256_hex(RECOVERY.as_bytes())]))
}

struct Tmp(PathBuf);
impl Drop for Tmp {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}
fn tmp(tag: &str) -> Tmp {
    let d = std::env::temp_dir().join(format!("uno-auth-state-{}-{tag}", std::process::id()));
    let _ = std::fs::remove_dir_all(&d);
    Tmp(d)
}
fn state(t: &Tmp) -> Arc<dyn AuthStateStore + Send + Sync> {
    Arc::new(FileAuthState { path: t.0.join(".auth/state.json") })
}
fn fixed() -> u64 {
    T0
}

#[test]
fn the_pause_survives_a_restart() {
    let t = tmp("restart");
    let v = vault();
    let a = Auth::with_state(fixed, state(&t));
    for _ in 0..5 {
        assert!(matches!(a.unlock(&v, "000000", 10), Err(UnlockError::Wrong { .. })));
    }
    drop(a);
    // a new process (a new Auth on the same file) is still paused, even for the right code
    let b = Auth::with_state(fixed, state(&t));
    assert_eq!(b.unlock(&v, &code_at(SECRET, T0), 10), Err(UnlockError::Paused { secs: 300 }));
}

#[test]
fn two_servers_share_one_failure_count() {
    let t = tmp("shared");
    let v = vault();
    let (a, b) = (Auth::with_state(fixed, state(&t)), Auth::with_state(fixed, state(&t)));
    assert_eq!(a.unlock(&v, "000000", 10), Err(UnlockError::Wrong { left: 4 }));
    assert_eq!(b.unlock(&v, "000000", 10), Err(UnlockError::Wrong { left: 3 }));
    assert_eq!(a.unlock(&v, "000000", 10), Err(UnlockError::Wrong { left: 2 }));
    assert_eq!(b.unlock(&v, "000000", 10), Err(UnlockError::Wrong { left: 1 }));
    assert_eq!(a.unlock(&v, "000000", 10), Err(UnlockError::Wrong { left: 0 }));
    assert_eq!(b.unlock(&v, "000000", 10), Err(UnlockError::Paused { secs: 300 }));
}

#[test]
fn a_code_used_by_one_server_is_refused_by_the_other() {
    let t = tmp("replay");
    let v = vault();
    let (a, b) = (Auth::with_state(fixed, state(&t)), Auth::with_state(fixed, state(&t)));
    let code = code_at(SECRET, T0);
    assert!(a.unlock(&v, &code, 10).is_ok());
    assert_eq!(b.unlock(&v, &code, 10), Err(UnlockError::Wrong { left: 4 }));
}

#[test]
fn a_recovery_code_works_during_a_pause_and_resets_it() {
    let t = tmp("recovery");
    let v = vault();
    let a = Auth::with_state(fixed, state(&t));
    for _ in 0..5 {
        let _ = a.unlock(&v, "000000", 10);
    }
    assert_eq!(a.unlock(&v, &code_at(SECRET, T0), 10), Err(UnlockError::Paused { secs: 300 }), "6 digits are not even checked");
    assert_eq!(a.unlock(&v, "ZZZZZ99999", 10), Err(UnlockError::Paused { secs: 300 }), "a wrong recovery code is still paused");
    assert!(a.unlock(&v, &RECOVERY.to_lowercase(), 10).is_ok(), "a valid recovery code gets through");
    assert!(v.recovery_hashes().is_empty(), "and is burned");
    let b = Auth::with_state(fixed, state(&t));
    assert_eq!(b.unlock(&v, "000000", 10), Err(UnlockError::Wrong { left: 4 }), "the counters were reset for everyone");
}
