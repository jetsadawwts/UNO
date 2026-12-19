//! `/api`: read settings, unlock, lock and save. Every POST passes the same gate, in this order:
//! Host (middleware) -> body size (413, from the body limit) -> Origin -> `X-UNO-Token` ->
//! `Content-Type: application/json` -> the route; saving also needs a live session cookie.
//! Any failed check answers 403 and nothing is written. A server that is not `writable` (not the
//! default folders) answers 403 `not-default-folders` to unlock and save before any other check.
use std::collections::BTreeMap;
use std::sync::Arc;

use app::ports::{AuthVault, Clock, ManualSource, ProjectStore, SessionProbe, SettingsStore};
use app::ApplyResult;
use axum::body::Bytes;
use axum::extract::State;
use axum::http::header::{CONTENT_TYPE, COOKIE, ORIGIN, SET_COOKIE};
use axum::http::{HeaderMap, HeaderValue, StatusCode};
use axum::response::{IntoResponse, Response};
use domain::{Change, SettingFile, Snapshot};
use serde_json::{json, Value};

use crate::auth::{ct_eq, UnlockError};
use crate::server::{plain, Shared};

type Sh<S, M, P, C, F, T, V> = Arc<Shared<S, M, P, C, F, T, V>>;
pub(crate) const MAX_BODY: usize = 64 * 1024;
const COOKIE_NAME: &str = "uno_s";
const LOCK_CHOICES: [u64; 3] = [5, 10, 30];

fn json_res(code: StatusCode, v: Value) -> Response {
    (code, [(CONTENT_TYPE, "application/json")], v.to_string()).into_response()
}

/// 413 as soon as the headers declare more than `MAX_BODY` bytes, without waiting for the body.
pub(crate) async fn declared_size(req: axum::extract::Request, next: axum::middleware::Next) -> Response {
    let len = req.headers().get(axum::http::header::CONTENT_LENGTH).and_then(|v| v.to_str().ok()).and_then(|v| v.trim().parse::<u64>().ok());
    if len.is_some_and(|n| n > MAX_BODY as u64) {
        return plain(StatusCode::PAYLOAD_TOO_LARGE, "too large");
    }
    next.run(req).await
}

fn forbidden() -> Response {
    plain(StatusCode::FORBIDDEN, "forbidden")
}

/// The server was started on folders other than the owner's defaults: nothing may be unlocked or written.
fn not_default_folders() -> Response {
    json_res(StatusCode::FORBIDDEN, json!({"error": "not-default-folders"}))
}

fn header(h: &HeaderMap, name: impl axum::http::header::AsHeaderName) -> &str {
    h.get(name).and_then(|v| v.to_str().ok()).unwrap_or("")
}

/// Origin, token and content type of a POST. Err is the 403 to send.
fn guard(port: u16, token: &str, h: &HeaderMap) -> Result<(), Box<Response>> {
    let origin = header(h, ORIGIN);
    if origin != format!("http://localhost:{port}") && origin != format!("http://127.0.0.1:{port}") {
        return Err(Box::new(forbidden()));
    }
    if token.is_empty() || !ct_eq(header(h, "x-uno-token"), token) {
        return Err(Box::new(forbidden()));
    }
    let media = header(h, CONTENT_TYPE).split(';').next().unwrap_or("").trim();
    if !media.eq_ignore_ascii_case("application/json") {
        return Err(Box::new(forbidden()));
    }
    Ok(())
}

/// The `uno_s` cookie value, empty when absent.
fn session_cookie(h: &HeaderMap) -> String {
    for v in h.get_all(COOKIE) {
        for part in v.to_str().unwrap_or("").split(';') {
            if let Some((k, val)) = part.trim().split_once('=') {
                if k == COOKIE_NAME {
                    return val.to_string();
                }
            }
        }
    }
    String::new()
}

fn set_cookie(res: &mut Response, value: &str, max_age: u64) {
    let c = format!("{COOKIE_NAME}={value}; HttpOnly; SameSite=Strict; Path=/; Max-Age={max_age}");
    if let Ok(v) = HeaderValue::from_str(&c) {
        res.headers_mut().append(SET_COOKIE, v);
    }
}

fn snapshot_json(s: &Snapshot) -> Value {
    let registry: Vec<Value> = s.registry.iter().map(|e| json!({
        "name": e.name, "tier": e.tier, "wave": e.wave, "owner": e.owner,
        "autonomy": e.autonomy, "onboarding": e.onboarding, "notes": e.notes,
    })).collect();
    let zones: BTreeMap<&String, Value> = s.zones.iter().map(|(k, (f, r))| (k, json!({"forbidden": f, "review": r}))).collect();
    json!({"registry": registry, "preview": s.preview, "zones": zones, "team": s.team, "team_fallback": s.team_fallback, "team_error": s.team_error, "team_newer": s.team_newer})
}

pub(crate) async fn get_settings<S, M, P, C, F, T, V>(State(sh): State<Sh<S, M, P, C, F, T, V>>, headers: HeaderMap) -> Response
where
    S: ProjectStore + Send + Sync + 'static,
    M: ManualSource + Send + Sync + 'static,
    P: SessionProbe + Send + Sync + 'static,
    C: Clock + Send + Sync + 'static,
    F: Fn() -> String + Send + Sync + 'static,
    T: SettingsStore + Send + Sync + 'static,
    V: AuthVault + Send + Sync + 'static,
{
    let cookie = session_cookie(&headers);
    let r = tokio::task::spawn_blocking(move || {
        let s = &sh.server;
        let (snap, revs) = s.settings.snapshot();
        let remaining = sh.auth.remaining(&cookie);
        json!({
            "snapshot": snapshot_json(&snap),
            "revs": revs,
            "unlocked": remaining.is_some(),
            "remaining": remaining.unwrap_or(0),
            "setup": s.vault.secret().is_some(),
            "codes_left": s.vault.recovery_hashes().len(),
            "history": s.settings.history(20),
            "auto_lock": s.settings.auto_lock_minutes(),
            "writable": s.writable,
        })
    })
    .await;
    match r {
        Ok(v) => json_res(StatusCode::OK, v),
        Err(_) => json_res(StatusCode::INTERNAL_SERVER_ERROR, json!({"error": "read failed"})),
    }
}

pub(crate) async fn unlock<S, M, P, C, F, T, V>(State(sh): State<Sh<S, M, P, C, F, T, V>>, headers: HeaderMap, body: Bytes) -> Response
where
    S: ProjectStore + Send + Sync + 'static,
    M: ManualSource + Send + Sync + 'static,
    P: SessionProbe + Send + Sync + 'static,
    C: Clock + Send + Sync + 'static,
    F: Fn() -> String + Send + Sync + 'static,
    T: SettingsStore + Send + Sync + 'static,
    V: AuthVault + Send + Sync + 'static,
{
    if !sh.server.writable {
        return not_default_folders();
    }
    if let Err(r) = guard(sh.server.port, &sh.server.token, &headers) {
        return *r;
    }
    let code = match serde_json::from_slice::<Value>(&body).ok().and_then(|v| v.get("code").and_then(Value::as_str).map(String::from)) {
        Some(c) => c,
        None => return json_res(StatusCode::BAD_REQUEST, json!({"error": "bad-request"})),
    };
    let r = tokio::task::spawn_blocking(move || {
        let s = &sh.server;
        let minutes = s.settings.auto_lock_minutes();
        let res = sh.auth.unlock(&s.vault, &code, minutes);
        let kind = match &res {
            Ok(_) => Some("unlock-ok"),
            Err(UnlockError::Wrong { .. }) => Some("unlock-fail"),
            _ => None,
        };
        if let Some(k) = kind {
            s.settings.log(json!({"time": s.clock.now(), "kind": k}));
        }
        match res {
            Ok(cookie) => {
                let secs = sh.auth.remaining(&cookie).unwrap_or(0);
                let mut r = json_res(StatusCode::OK, json!({"remaining": secs}));
                set_cookie(&mut r, &cookie, secs);
                r
            }
            Err(UnlockError::NotSetUp) => json_res(StatusCode::CONFLICT, json!({"error": "not-set-up"})),
            Err(UnlockError::Wrong { left }) => json_res(StatusCode::UNAUTHORIZED, json!({"left": left})),
            Err(UnlockError::NoRandom) => json_res(StatusCode::INTERNAL_SERVER_ERROR, json!({"error": "no-random"})),
            Err(UnlockError::Paused { secs }) => json_res(StatusCode::TOO_MANY_REQUESTS, json!({"secs": secs})),
            Err(UnlockError::State(e)) => {
                eprintln!("uno-report: unlock state: {e}");
                json_res(StatusCode::INTERNAL_SERVER_ERROR, json!({"error": "state"}))
            }
        }
    })
    .await;
    r.unwrap_or_else(|_| json_res(StatusCode::INTERNAL_SERVER_ERROR, json!({"error": "unlock failed"})))
}

pub(crate) async fn lock<S, M, P, C, F, T, V>(State(sh): State<Sh<S, M, P, C, F, T, V>>, headers: HeaderMap, _body: Bytes) -> Response
where
    S: ProjectStore + Send + Sync + 'static,
    M: ManualSource + Send + Sync + 'static,
    P: SessionProbe + Send + Sync + 'static,
    C: Clock + Send + Sync + 'static,
    F: Fn() -> String + Send + Sync + 'static,
    T: SettingsStore + Send + Sync + 'static,
    V: AuthVault + Send + Sync + 'static,
{
    if let Err(r) = guard(sh.server.port, &sh.server.token, &headers) {
        return *r;
    }
    sh.auth.lock(&session_cookie(&headers));
    let mut r = StatusCode::NO_CONTENT.into_response();
    set_cookie(&mut r, "", 0);
    r
}

/// The request body of `POST /api/settings`, or None when malformed.
type Save = (Vec<Change>, BTreeMap<String, String>, Option<u64>);

fn parse_save(body: &[u8]) -> Option<Save> {
    let v: Value = serde_json::from_slice(body).ok()?;
    let o = v.as_object()?;
    let mut changes = Vec::new();
    for c in o.get("changes")?.as_array()? {
        let c = c.as_object()?;
        let text = |k: &str| c.get(k).and_then(Value::as_str).map(String::from);
        let file = match c.get("file")?.as_str()? {
            "registry" => SettingFile::Registry,
            "preview" => SettingFile::Preview,
            "zones" => SettingFile::Zones,
            "team" => SettingFile::Team,
            _ => return None,
        };
        let confirm = match c.get("confirm") {
            None | Some(Value::Null) => None,
            Some(x) => Some(x.as_str()?.to_string()),
        };
        changes.push(Change { file, project: text("project")?, field: text("field")?, old: text("old")?, new: text("new")?, confirm });
    }
    let mut revs = BTreeMap::new();
    for (k, x) in o.get("revs")?.as_object()? {
        revs.insert(k.clone(), x.as_str()?.to_string());
    }
    let auto = match o.get("auto_lock") {
        None | Some(Value::Null) => None,
        // anything that is not a whole number maps to a value no choice matches
        Some(x) => Some(x.as_u64().unwrap_or(0)),
    };
    Some((changes, revs, auto))
}

/// Saves run one at a time in this process (the file revs guard against other processes).
static SAVE: std::sync::Mutex<()> = std::sync::Mutex::new(());

/// Status and body for a save that was not completed. `partial` is true when files may have
/// changed anyway (a rollback failed), so the page must not say "nothing was written".
fn refusal(applied: ApplyResult) -> (StatusCode, Value) {
    match applied {
        ApplyResult::Saved(n) => (StatusCode::OK, json!({"saved": n})),
        ApplyResult::Invalid(errs) => {
            let list: Vec<Value> = errs.iter().map(|e| json!({"index": e.index, "en": e.en, "th": e.th})).collect();
            (StatusCode::UNPROCESSABLE_ENTITY, json!({"errors": list}))
        }
        ApplyResult::Stale(label) => (StatusCode::CONFLICT, json!({"stale": label})),
        ApplyResult::Failed(msg) => {
            let partial = msg.starts_with("rollback failed");
            (StatusCode::INTERNAL_SERVER_ERROR, json!({"error": msg, "partial": partial}))
        }
    }
}

pub(crate) async fn post_settings<S, M, P, C, F, T, V>(State(sh): State<Sh<S, M, P, C, F, T, V>>, headers: HeaderMap, body: Bytes) -> Response
where
    S: ProjectStore + Send + Sync + 'static,
    M: ManualSource + Send + Sync + 'static,
    P: SessionProbe + Send + Sync + 'static,
    C: Clock + Send + Sync + 'static,
    F: Fn() -> String + Send + Sync + 'static,
    T: SettingsStore + Send + Sync + 'static,
    V: AuthVault + Send + Sync + 'static,
{
    if !sh.server.writable {
        return not_default_folders();
    }
    if let Err(r) = guard(sh.server.port, &sh.server.token, &headers) {
        return *r;
    }
    let cookie = session_cookie(&headers);
    if !sh.auth.valid(&cookie) {
        return forbidden();
    }
    let Some((changes, revs, auto)) = parse_save(&body) else {
        return json_res(StatusCode::BAD_REQUEST, json!({"error": "bad-request"}));
    };
    if let Some(a) = auto {
        if !LOCK_CHOICES.contains(&a) {
            return json_res(StatusCode::UNPROCESSABLE_ENTITY, json!({"error": "auto-lock must be 5, 10 or 30"}));
        }
    }
    let r = tokio::task::spawn_blocking(move || {
        let s = &sh.server;
        let _one_at_a_time = SAVE.lock().unwrap_or_else(|e| e.into_inner());
        // the session may have ended while this request waited
        if !sh.auth.valid(&cookie) {
            return forbidden();
        }
        // auto-lock first: if it fails, nothing else has been written yet
        let old_auto = s.settings.auto_lock_minutes();
        let mut auto_set = false;
        if let Some(a) = auto {
            if a as u32 != old_auto {
                if let Err(e) = s.settings.set_auto_lock_minutes(a as u32) {
                    return json_res(StatusCode::INTERNAL_SERVER_ERROR, json!({"error": e}));
                }
                auto_set = true;
            }
        }
        let applied = if changes.is_empty() {
            ApplyResult::Saved(0)
        } else {
            app::apply_changes(&s.settings, &changes, &revs, &s.who, &s.clock.now())
        };
        if let ApplyResult::Saved(n) = applied {
            sh.bump.send_modify(|n| *n += 1);
            return json_res(StatusCode::OK, json!({"saved": n}));
        }
        // the changes were not saved: put the auto-lock back as it was
        let auto_kept = auto_set && s.settings.set_auto_lock_minutes(old_auto).is_err();
        let (code, mut body) = refusal(applied);
        if auto_kept {
            body["partial"] = json!(true);
            body["auto_lock_saved"] = json!(true);
        }
        json_res(code, body)
    })
    .await;
    r.unwrap_or_else(|_| json_res(StatusCode::INTERNAL_SERVER_ERROR, json!({"error": "save failed"})))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_failed_rollback_is_reported_as_partial() {
        let (code, b) = refusal(ApplyResult::Failed("rollback failed for registry".into()));
        assert_eq!((code, b["partial"].as_bool()), (StatusCode::INTERNAL_SERVER_ERROR, Some(true)));
        let (_, b) = refusal(ApplyResult::Failed("registry: disk full".into()));
        assert_eq!(b["partial"].as_bool(), Some(false), "an earlier file was restored");
    }
}
