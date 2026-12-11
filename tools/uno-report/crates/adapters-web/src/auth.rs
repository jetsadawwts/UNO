//! Unlock state of the live server: Google Authenticator codes, recovery codes, sessions and the
//! pause after repeated failures. The failure count, the pause and the newest accepted TOTP step
//! live in an `AuthStateStore` (in production `<vault>/state.json`, shared by every process under
//! an exclusive file lock), so restarting uno-report or starting a second one resets nothing.
//! The file is signed (HMAC keyed from the TOTP secret): a missing, unreadable or edited state
//! counts as a 24-hour pause, which only a recovery code gets through. Sessions stay in this process. A check and its effect (a session, a burned recovery code, the
//! replay mark) happen under both locks, so they cannot interleave with another attempt.
use std::sync::{Arc, Mutex};

use app::ports::{AuthStateStore, AuthVault, MemoryAuthState, PauseState};
use domain::totp::{code_at, sha256_hex};

const STEP: u64 = 30;
/// Wrong codes in a row before everyone is paused.
const MAX_FAILS: u32 = 5;
const PAUSE_SECS: u64 = 300;
const PAUSE_MAX: u64 = 24 * 3600;

#[derive(Debug, PartialEq, Eq)]
pub enum UnlockError {
    NotSetUp,
    /// Wrong code; `left` more tries before the pause (0 = the pause has just started).
    Wrong { left: u32 },
    /// 6-digit codes are not checked for `secs` more seconds (a recovery code still works).
    Paused { secs: u64 },
    /// No random source for the session cookie; nothing was consumed.
    NoRandom,
    /// The shared pause state could not be read or written; nothing was checked.
    State(String),
}

pub struct Auth {
    now: fn() -> u64,
    cookie: fn() -> Option<String>,
    /// (cookie, expiry unix seconds). Searched in full with a constant-time compare.
    sessions: Mutex<Vec<(String, u64)>>,
    state: Arc<dyn AuthStateStore + Send + Sync>,
}

/// Equal strings, in time that does not depend on where they differ (compares digests).
pub fn ct_eq(a: &str, b: &str) -> bool {
    let (x, y) = (sha256_hex(a.as_bytes()), sha256_hex(b.as_bytes()));
    x.bytes().zip(y.bytes()).fold(0u8, |d, (p, q)| d | (p ^ q)) == 0
}

fn new_cookie() -> Option<String> {
    let mut b = [0u8; 32];
    getrandom::getrandom(&mut b).ok()?;
    Some(b.iter().map(|x| format!("{x:02x}")).collect())
}

enum Hit {
    Totp(u64),
    Recovery(String),
}

impl Auth {
    /// Counters kept in memory (tests). Production uses `with_state` and the shared file.
    pub fn new(now: fn() -> u64) -> Self {
        Self::with_cookie_source(now, new_cookie)
    }

    /// Like `new`, with the cookie generator replaced (tests make it fail).
    pub fn with_cookie_source(now: fn() -> u64, cookie: fn() -> Option<String>) -> Self {
        Auth { now, cookie, sessions: Mutex::new(Vec::new()), state: Arc::new(MemoryAuthState::default()) }
    }

    /// Counters kept in `state` (shared between processes when it is a file).
    pub fn with_state(now: fn() -> u64, state: Arc<dyn AuthStateStore + Send + Sync>) -> Self {
        Auth { now, cookie: new_cookie, sessions: Mutex::new(Vec::new()), state }
    }

    fn lock_sessions(&self) -> std::sync::MutexGuard<'_, Vec<(String, u64)>> {
        self.sessions.lock().unwrap_or_else(|e| e.into_inner())
    }

    /// Check `code` (an authenticator code or a recovery code). On success returns a new session
    /// cookie that lasts `minutes` from now. During a pause a 6-digit code gets `Paused` without
    /// being checked; a valid unused recovery code still unlocks and ends the pause.
    pub fn unlock(&self, vault: &impl AuthVault, code: &str, minutes: u32) -> Result<String, UnlockError> {
        let secret = vault.secret().ok_or(UnlockError::NotSetUp)?;
        let now = (self.now)();
        let mut sessions = self.lock_sessions();
        let mut result = Err(UnlockError::NoRandom);
        let signed = self.state.signed();
        self.state
            .update(&mut |st| {
                if signed && !st.is_signed_by(&secret) {
                    // missing, unreadable, edited or from another pairing: fail closed (a
                    // recovery code still gets through)
                    *st = PauseState { pause_until: now + PAUSE_MAX, pause_len: PAUSE_MAX, ..PauseState::default() };
                }
                result = self.attempt(st, &mut sessions, vault, &secret, code.trim(), now, minutes);
                if signed {
                    st.sign(&secret);
                }
            })
            .map_err(UnlockError::State)?;
        result
    }

    #[allow(clippy::too_many_arguments)]
    fn attempt(&self, st: &mut PauseState, sessions: &mut Vec<(String, u64)>, vault: &impl AuthVault, secret: &[u8], code: &str, now: u64, minutes: u32) -> Result<String, UnlockError> {
        let paused = st.pause_until > now;
        let six_digits = code.len() == 6 && code.bytes().all(|b| b.is_ascii_digit());
        if paused && (six_digits || code.is_empty()) {
            return Err(UnlockError::Paused { secs: st.pause_until - now });
        }
        // find a match first; nothing is consumed until the cookie exists
        let mut hit = None;
        if six_digits {
            let cur = now / STEP;
            for step in [cur, cur.saturating_sub(1)] {
                if st.last_step.is_some_and(|l| step <= l) {
                    continue;
                }
                if ct_eq(&code_at(secret, step * STEP), code) {
                    hit = Some(Hit::Totp(step));
                    break;
                }
            }
        } else if !code.is_empty() {
            let hash = sha256_hex(code.to_uppercase().as_bytes());
            if vault.recovery_hashes().contains(&hash) {
                hit = Some(Hit::Recovery(hash));
            }
        }
        if let Some(h) = hit {
            let cookie = (self.cookie)().ok_or(UnlockError::NoRandom)?;
            let ok = match h {
                Hit::Totp(step) => {
                    st.last_step = Some(step);
                    true
                }
                Hit::Recovery(hash) => vault.burn_recovery(&hash).is_ok(),
            };
            if ok {
                st.fails = 0;
                st.pause_len = 0;
                st.pause_until = 0;
                sessions.retain(|(_, e)| *e > now);
                sessions.push((cookie.clone(), now + u64::from(minutes) * 60));
                return Ok(cookie);
            }
        }
        if paused {
            // a wrong recovery code during a pause neither counts nor lengthens it
            return Err(UnlockError::Paused { secs: st.pause_until - now });
        }
        st.fails += 1;
        if st.fails >= MAX_FAILS {
            st.fails = 0;
            st.pause_len = if st.pause_len == 0 { PAUSE_SECS } else { (st.pause_len * 2).min(PAUSE_MAX) };
            st.pause_until = now + st.pause_len;
            return Err(UnlockError::Wrong { left: 0 });
        }
        Err(UnlockError::Wrong { left: MAX_FAILS - st.fails })
    }

    /// Seconds the session still has, None when the cookie is unknown or expired.
    pub fn remaining(&self, cookie: &str) -> Option<u64> {
        let now = (self.now)();
        let sessions = self.lock_sessions();
        let mut found = None;
        for (c, exp) in sessions.iter() {
            if ct_eq(c, cookie) && *exp > now {
                found = Some(exp - now);
            }
        }
        found
    }

    pub fn valid(&self, cookie: &str) -> bool {
        self.remaining(cookie).is_some()
    }

    pub fn lock(&self, cookie: &str) {
        self.lock_sessions().retain(|(c, _)| !ct_eq(c, cookie));
    }
}
