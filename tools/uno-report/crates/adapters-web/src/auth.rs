//! Unlock state of the live server: Google Authenticator codes, recovery codes, sessions and the
//! pause after repeated failures. One mutex guards all of it, so a check and its effect (a
//! session, a burned recovery code, the replay mark) cannot interleave with another request.
use std::sync::Mutex;

use app::ports::AuthVault;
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
    Paused { secs: u64 },
    /// No random source for the session cookie; nothing was consumed.
    NoRandom,
}

#[derive(Default)]
struct State {
    /// (cookie, expiry unix seconds). Searched in full with a constant-time compare.
    sessions: Vec<(String, u64)>,
    fails: u32,
    pause_until: u64,
    /// Length of the last pause; the next one doubles it (0 = none yet). Only a success resets it.
    pause_len: u64,
    /// Newest TOTP step accepted; a code of this step or an older one is never accepted again.
    last_step: Option<u64>,
}

pub struct Auth {
    now: fn() -> u64,
    cookie: fn() -> Option<String>,
    st: Mutex<State>,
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

impl Auth {
    pub fn new(now: fn() -> u64) -> Self {
        Self::with_cookie_source(now, new_cookie)
    }

    /// Like `new`, with the cookie generator replaced (tests make it fail).
    pub fn with_cookie_source(now: fn() -> u64, cookie: fn() -> Option<String>) -> Self {
        Auth { now, cookie, st: Mutex::new(State::default()) }
    }

    fn lock_state(&self) -> std::sync::MutexGuard<'_, State> {
        self.st.lock().unwrap_or_else(|e| e.into_inner())
    }

    /// Check `code` (an authenticator code or a recovery code). On success returns a new session
    /// cookie that lasts `minutes` from now.
    pub fn unlock(&self, vault: &impl AuthVault, code: &str, minutes: u32) -> Result<String, UnlockError> {
        let secret = vault.secret().ok_or(UnlockError::NotSetUp)?;
        let now = (self.now)();
        let mut st = self.lock_state();
        if st.pause_until > now {
            return Err(UnlockError::Paused { secs: st.pause_until - now });
        }
        let code = code.trim();
        // find a match first; nothing is consumed until the cookie exists
        enum Hit {
            Totp(u64),
            Recovery(String),
        }
        let mut hit = None;
        if code.len() == 6 && code.bytes().all(|b| b.is_ascii_digit()) {
            let cur = now / STEP;
            for step in [cur, cur.saturating_sub(1)] {
                if st.last_step.is_some_and(|l| step <= l) {
                    continue;
                }
                if ct_eq(&code_at(&secret, step * STEP), code) {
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
                st.sessions.retain(|(_, e)| *e > now);
                st.sessions.push((cookie.clone(), now + u64::from(minutes) * 60));
                return Ok(cookie);
            }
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
        let st = self.lock_state();
        let mut found = None;
        for (c, exp) in &st.sessions {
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
        self.lock_state().sessions.retain(|(c, _)| !ct_eq(c, cookie));
    }
}
