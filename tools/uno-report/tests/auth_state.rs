//! The unlock pause is shared by every uno-report process through `<vault>/state.json` (C2):
//! a restart or a second server does not reset it.
use std::path::PathBuf;
use std::sync::{Arc, Mutex};

use adapters_os::FileAuthState;
use adapters_web::{Auth, UnlockError};
use app::ports::{AuthStateStore, AuthVault, PauseState};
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
/// A fresh state signed with `secret`, as `--setup-auth` leaves it.
fn seed_with(t: &Tmp, secret: &[u8]) {
    state(t).update(&mut |st| *st = PauseState::fresh(secret)).unwrap();
}
fn seeded(tag: &str) -> Tmp {
    let t = tmp(tag);
    seed_with(&t, SECRET);
    t
}
fn fixed() -> u64 {
    T0
}

#[test]
fn the_pause_survives_a_restart() {
    let t = seeded("restart");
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
    let t = seeded("shared");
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
    let t = seeded("replay");
    let v = vault();
    let (a, b) = (Auth::with_state(fixed, state(&t)), Auth::with_state(fixed, state(&t)));
    let code = code_at(SECRET, T0);
    assert!(a.unlock(&v, &code, 10).is_ok());
    assert_eq!(b.unlock(&v, &code, 10), Err(UnlockError::Wrong { left: 4 }));
}

#[test]
fn a_recovery_code_works_during_a_pause_and_resets_it() {
    let t = seeded("recovery");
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

// ---------- extra round: the state file is signed and fails closed ----------

const DAY: u64 = 24 * 3600;

#[test]
fn a_missing_state_pauses_six_digit_codes_for_a_day() {
    let t = tmp("missing");
    let v = vault();
    let a = Auth::with_state(fixed, state(&t));
    assert_eq!(a.unlock(&v, &code_at(SECRET, T0), 10), Err(UnlockError::Paused { secs: DAY }));
}

#[test]
fn a_corrupt_or_unsigned_state_pauses_six_digit_codes() {
    for (tag, text) in [("junk", "not json"), ("plain", "{\"fails\":0}")] {
        let t = tmp(tag);
        std::fs::create_dir_all(t.0.join(".auth")).unwrap();
        std::fs::write(t.0.join(".auth/state.json"), text).unwrap();
        let a = Auth::with_state(fixed, state(&t));
        assert_eq!(a.unlock(&vault(), &code_at(SECRET, T0), 10), Err(UnlockError::Paused { secs: DAY }), "{tag}");
    }
}

#[test]
fn a_recovery_code_still_unlocks_and_leaves_a_signed_state() {
    for (tag, text) in [("rec-missing", None), ("rec-plain", Some("{\"fails\":0}"))] {
        let t = tmp(tag);
        if let Some(text) = text {
            std::fs::create_dir_all(t.0.join(".auth")).unwrap();
            std::fs::write(t.0.join(".auth/state.json"), text).unwrap();
        }
        let v = vault();
        let a = Auth::with_state(fixed, state(&t));
        assert!(a.unlock(&v, RECOVERY, 10).is_ok(), "{tag}");
        let saved = std::fs::read_to_string(t.0.join(".auth/state.json")).unwrap();
        assert!(saved.contains("\"mac\""), "{tag}: {saved}");
        // a new process trusts the rewritten state: the right code works
        let b = Auth::with_state(fixed, state(&t));
        assert!(b.unlock(&v, &code_at(SECRET, T0), 10).is_ok(), "{tag}");
    }
}

#[test]
fn a_state_signed_with_another_secret_is_rejected() {
    let t = tmp("foreign");
    seed_with(&t, b"another secret 12345");
    let a = Auth::with_state(fixed, state(&t));
    assert_eq!(a.unlock(&vault(), &code_at(SECRET, T0), 10), Err(UnlockError::Paused { secs: DAY }));
}

#[test]
fn setup_writes_a_signed_state_so_the_first_unlock_works() {
    use std::io::Cursor;
    let t = tmp("setup");
    let v = adapters_os::OsVault::at(t.0.join(".auth"));
    let random = |n: usize| -> Result<Vec<u8>, String> { Ok((0..n).map(|i| (i * 37 + 11) as u8).collect()) };
    let secret = random(20).unwrap();
    let mut out = Vec::new();
    let input = format!("{}\n", code_at(&secret, T0));
    adapters_os::setup_auth(true, &mut Cursor::new(input.into_bytes()), &mut out, &v, &|| T0, "owner", &random).unwrap();
    assert!(std::fs::read_to_string(v.state_path()).unwrap().contains("\"mac\""));
    let a = Auth::with_state(fixed, Arc::new(FileAuthState { path: v.state_path() }));
    assert!(a.unlock(&v, &code_at(&secret, T0), 10).is_ok(), "the first unlock after pairing is not paused");
}

#[test]
fn a_state_that_is_not_text_is_treated_as_unsigned() {
    let t = tmp("bytes");
    std::fs::create_dir_all(t.0.join(".auth")).unwrap();
    std::fs::write(t.0.join(".auth/state.json"), [0xffu8, 0xfe]).unwrap();
    let v = vault();
    let a = Auth::with_state(fixed, state(&t));
    assert_eq!(a.unlock(&v, &code_at(SECRET, T0), 10), Err(UnlockError::Paused { secs: DAY }));
    assert!(a.unlock(&v, RECOVERY, 10).is_ok(), "a recovery code still gets in");
    let saved = std::fs::read_to_string(t.0.join(".auth/state.json")).unwrap();
    assert!(saved.contains("\"mac\""), "{saved}");
}

// ---------- a failed re-pair keeps the old pairing ----------

const OLD: &[u8] = b"12345678901234567890";

/// A file vault already paired with `OLD`, one recovery code and a signed state.
fn paired(tag: &str) -> (Tmp, adapters_os::OsVault) {
    let t = tmp(tag);
    let v = adapters_os::OsVault::at(t.0.join(".auth"));
    v.store_secret(OLD).unwrap();
    v.store_recovery(&[sha256_hex(RECOVERY.as_bytes())]).unwrap();
    FileAuthState { path: v.state_path() }.update(&mut |st| *st = PauseState::fresh(OLD)).unwrap();
    (t, v)
}

fn repair(v: &adapters_os::OsVault) -> (Result<(), String>, Vec<u8>) {
    use std::io::Cursor;
    let random = |n: usize| -> Result<Vec<u8>, String> { Ok((0..n).map(|i| (i * 53 + 7) as u8).collect()) };
    let new = random(20).unwrap();
    // the old code passes the gate, then the new code confirms the new pairing
    let input = format!("{}\n{}\n", code_at(OLD, T0 - 30), code_at(&new, T0));
    let mut out = Vec::new();
    (adapters_os::setup_auth(true, &mut Cursor::new(input.into_bytes()), &mut out, v, &|| T0, "owner", &random), new)
}

#[test]
fn a_repair_whose_secret_cannot_be_stored_keeps_the_old_pairing() {
    let (_t, v) = paired("repair-secret");
    let state_before = std::fs::read(v.state_path()).unwrap();
    // `.totp.tmp` is a folder, so the new secret cannot be written
    std::fs::create_dir_all(v.dir().join(".totp.tmp/x")).unwrap();
    let (r, _) = repair(&v);
    assert!(r.unwrap_err().contains(".totp.tmp"), "it failed at the secret, past the gate");
    assert_eq!(v.secret().unwrap(), OLD, "old secret kept");
    assert_eq!(v.recovery_hashes(), vec![sha256_hex(RECOVERY.as_bytes())], "old recovery codes kept");
    assert_eq!(std::fs::read(v.state_path()).unwrap(), state_before, "old signed state kept");
    let a = Auth::with_state(fixed, Arc::new(FileAuthState { path: v.state_path() }));
    assert!(a.unlock(&v, &code_at(OLD, T0), 10).is_ok(), "the old pairing still unlocks");
}

#[test]
fn a_repair_whose_recovery_codes_cannot_be_stored_leaves_the_new_secret_working() {
    let (_t, v) = paired("repair-recovery");
    std::fs::create_dir_all(v.dir().join(".recovery.tmp/x")).unwrap();
    let (r, new) = repair(&v);
    assert!(r.unwrap_err().contains(".recovery.tmp"), "it failed at the recovery codes, past the gate");
    assert_eq!(v.secret().unwrap(), new);
    let a = Auth::with_state(fixed, Arc::new(FileAuthState { path: v.state_path() }));
    assert!(a.unlock(&v, &code_at(&new, T0), 10).is_ok(), "the new app code unlocks without a pause");
}
