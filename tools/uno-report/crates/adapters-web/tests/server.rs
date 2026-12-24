//! The live server over real sockets: HTTP rules and the pane-diff WebSocket.
use std::collections::BTreeMap;
use std::sync::{Arc, Mutex};
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::Duration;

use adapters_fs::FsStore;
use adapters_web::Server;
use app::ports::*;
use domain::totp::{code_at, sha256_hex};
use domain::{AuditRecord, Snapshot, Task};
use futures_util::{SinkExt, StreamExt};
use tokio::io::{AsyncReadExt, AsyncWriteExt};
use tokio::net::TcpStream;
use tokio::sync::watch;
use tokio_tungstenite::tungstenite::{client::IntoClientRequest, Message};

#[derive(Clone)]
struct Store(Arc<Mutex<(usize, String)>>); // (project count, event time)
impl ProjectStore for Store {
    fn projects(&self) -> Result<Vec<ProjectFiles>, String> {
        let (n, time) = self.0.lock().unwrap().clone();
        Ok((0..n).map(|i| ProjectFiles {
            name: format!("proj{i}"),
            audit: vec![AuditRecord { event: "smoke".into(), time: time.clone(), ..Default::default() }],
            tasks: vec![Task { id: "T1".into(), title: "x".into(), status: "open".into(), ..Default::default() }],
            ..Default::default()
        }).collect())
    }
    fn stamp(&self) -> String { format!("{:?}", self.0.lock().unwrap()) }
    fn shot(&self, project: &str, task: &str, name: &str) -> Option<Vec<u8>> { FsStore { root: fixtures(), registry: None }.shot(project, task, name) }
}
struct Man;
impl ManualSource for Man { fn manual(&self) -> ManualText { ManualText { en: Some("# M".into()), th: None, location: "/m".into() } } }
struct Sess;
impl SessionProbe for Sess { fn open_sessions(&self) -> Option<BTreeMap<String, usize>> { None } }
struct Clk;
impl Clock for Clk { fn now(&self) -> String { "2026-01-15 09:30".into() } }

const SECRET: &[u8] = b"12345678901234567890";
const T0: u64 = 1_700_000_000;
const TOKEN: &str = "tok0123456789abcdef";
const REG: &str = "projects:\n  - name: wiki\n    tier: internal\n    wave: 1\n    autonomy: L1\n    notes: \"\"\n";

/// In-memory settings files, shared with the test so it can look at what was written.
#[derive(Clone, Default)]
struct Mem(Arc<Mutex<MemInner>>);
#[derive(Default)]
struct MemInner { reg: String, team: String, state: String, writes: usize, logs: Vec<serde_json::Value>, lock: u32, lock_fails: bool }
impl Mem {
    fn new() -> Self { let m = Mem::default(); m.0.lock().unwrap().reg = REG.into(); m.0.lock().unwrap().lock = 10; m }
    fn rev(&self) -> String { sha256_hex(self.0.lock().unwrap().reg.as_bytes()) }
    fn team_rev(&self) -> String { sha256_hex(self.0.lock().unwrap().team.as_bytes()) }
}
impl SettingsStore for Mem {
    fn snapshot(&self) -> (Snapshot, BTreeMap<String, String>) {
        let local_ai = domain::read_local_ai(&self.0.lock().unwrap().state);
        let (team, team_fallback, team_error) = domain::read_team(&self.0.lock().unwrap().team);
        let s = Snapshot { registry: domain::read_registry(&self.0.lock().unwrap().reg), team, team_fallback, team_error, local_ai, ..Default::default() };
        (s, BTreeMap::from([("registry".to_string(), self.rev()), ("team".to_string(), self.team_rev())]))
    }
    fn write(&self, file: &FileRef, old_rev: &str, text: String) -> Result<(), WriteError> {
        let current = match file { FileRef::Registry => self.rev(), FileRef::Team => self.team_rev(), _ => return Err(WriteError::Stale) };
        if old_rev != current { return Err(WriteError::Stale); }
        let mut g = self.0.lock().unwrap();
        if *file == FileRef::Team { g.team = text } else { g.reg = text }
        g.writes += 1;
        Ok(())
    }
    fn read(&self, file: &FileRef) -> Option<String> {
        match file { FileRef::Registry => Some(self.0.lock().unwrap().reg.clone()), FileRef::Team => Some(self.0.lock().unwrap().team.clone()), _ => None }
    }
    fn log(&self, line: serde_json::Value) { self.0.lock().unwrap().logs.push(line); }
    fn auto_lock_minutes(&self) -> u32 { self.0.lock().unwrap().lock }
    fn set_auto_lock_minutes(&self, m: u32) -> Result<(), String> {
        let mut g = self.0.lock().unwrap();
        if g.lock_fails { return Err("disk full".into()); }
        g.lock = m;
        Ok(())
    }
}

#[derive(Clone)]
struct Vault(Arc<Mutex<VaultInner>>);
type VaultInner = (Option<Vec<u8>>, Vec<String>);
impl AuthVault for Vault {
    fn secret(&self) -> Option<Vec<u8>> { self.0.lock().unwrap().0.clone() }
    fn recovery_hashes(&self) -> Vec<String> { self.0.lock().unwrap().1.clone() }
    fn burn_recovery(&self, hash: &str) -> Result<(), String> {
        let mut g = self.0.lock().unwrap();
        let before = g.1.len();
        g.1.retain(|h| h != hash);
        if g.1.len() == before { Err("not found".into()) } else { Ok(()) }
    }
}

fn fixed() -> u64 { T0 }

struct Live { port: u16, store: Store, tx: watch::Sender<String>, mem: Mem }

async fn start() -> Live {
    start_with(fixed, true).await
}

async fn start_with(unix_now: fn() -> u64, set_up: bool) -> Live {
    start_full(unix_now, set_up, true).await
}

async fn start_full(unix_now: fn() -> u64, set_up: bool, writable: bool) -> Live {
    let listener = tokio::net::TcpListener::bind(("127.0.0.1", 0)).await.unwrap();
    let port = listener.local_addr().unwrap().port();
    let store = Store(Arc::new(Mutex::new((1, "2026-01-01T00:00".into()))));
    let (tx, rx) = watch::channel("s0".to_string());
    fn stamp() -> String { "m".into() }
    let mem = Mem::new();
    let vault = Vault(Arc::new(Mutex::new((set_up.then(|| SECRET.to_vec()), vec![sha256_hex(b"ABCDE23456")]))));
    let s = Server { port, store: store.clone(), manual: Man, sessions: Sess, clock: Clk, data_label: "/d".into(), manual_stamp: stamp as fn() -> String, changes: rx,
        settings: mem.clone(), vault, token: TOKEN.into(), who: "JWT".into(), unix_now, writable, auth_state: Arc::new(MemoryAuthState::default()) };
    tokio::spawn(async move { axum::serve(listener, s.router()).await.unwrap() });
    Live { port, store, tx, mem }
}

fn fixtures() -> std::path::PathBuf {
    std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../../tests/fixtures/data")
}

/// Raw HTTP/1.1 request; returns (status code, head, body).
async fn http(port: u16, method: &str, path: &str, host: &str) -> (u16, String, String) {
    http_with(port, method, path, host, "").await
}

async fn http_with(port: u16, method: &str, path: &str, host: &str, more: &str) -> (u16, String, String) {
    let mut c = TcpStream::connect(("127.0.0.1", port)).await.unwrap();
    c.write_all(format!("{method} {path} HTTP/1.1\r\nHost: {host}\r\n{more}Connection: close\r\nContent-Length: 0\r\n\r\n").as_bytes()).await.unwrap();
    let mut buf = Vec::new();
    c.read_to_end(&mut buf).await.unwrap();
    let text = String::from_utf8_lossy(&buf).to_string();
    let (head, body) = text.split_once("\r\n\r\n").unwrap_or((&text, ""));
    (head[9..12].parse().unwrap(), head.to_string(), body.to_string())
}

async fn ws(port: u16, origin: Option<&str>) -> Result<tokio_tungstenite::WebSocketStream<tokio_tungstenite::MaybeTlsStream<TcpStream>>, u16> {
    let mut req = format!("ws://127.0.0.1:{port}/ws").into_client_request().unwrap();
    if let Some(o) = origin {
        req.headers_mut().insert("Origin", o.parse().unwrap());
    }
    match tokio_tungstenite::connect_async(req).await {
        Ok((s, _)) => Ok(s),
        Err(tokio_tungstenite::tungstenite::Error::Http(r)) => Err(r.status().as_u16()),
        Err(e) => panic!("{e}"),
    }
}

async fn next_json<S: StreamExt<Item = Result<Message, tokio_tungstenite::tungstenite::Error>> + Unpin>(s: &mut S) -> serde_json::Value {
    loop {
        let m = tokio::time::timeout(Duration::from_secs(3), s.next()).await.expect("no message").unwrap().unwrap();
        if let Message::Text(t) = m {
            return serde_json::from_str(&t).unwrap();
        }
    }
}

#[tokio::test]
async fn root_ok_and_headers() {
    let l = start().await;
    let (code, head, body) = http(l.port, "GET", "/", &format!("localhost:{}", l.port)).await;
    assert_eq!(code, 200);
    let h = head.to_lowercase();
    for want in ["cache-control: no-store", "x-content-type-options: nosniff", "referrer-policy: no-referrer", "content-type: text/html; charset=utf-8"] {
        assert!(h.contains(want), "missing {want}\n{head}");
    }
    assert!(body.contains("window.UNO_LIVE=true;"));
}

#[tokio::test]
async fn version_is_16_hex_with_headers() {
    let l = start().await;
    let (code, head, body) = http(l.port, "GET", "/version?x", &format!("127.0.0.1:{}", l.port)).await;
    assert_eq!(code, 200);
    assert!(head.to_lowercase().contains("cache-control: no-store"));
    assert_eq!(body.len(), 16);
    assert!(body.chars().all(|c| c.is_ascii_hexdigit()));
}

#[tokio::test]
async fn foreign_host_403() {
    let l = start().await;
    for path in ["/", "/version", "/ws", "/nope"] {
        let (code, head, _) = http(l.port, "GET", path, "evil.example").await;
        assert_eq!(code, 403, "{path}");
        assert!(head.to_lowercase().contains("x-content-type-options: nosniff"));
    }
    assert_eq!(http(l.port, "GET", "/", "localhost:1").await.0, 403);
}

#[tokio::test]
async fn a_picture_is_served_to_this_page_only() {
    let l = start().await;
    let host = format!("localhost:{}", l.port);
    let ok = "/shot/alpha/T2/smoke-home-1280.png";
    let (code, head, body) = http(l.port, "GET", ok, &host).await;
    let head = head.to_lowercase();
    assert!(code == 200 && head.contains("content-type: image/png") && head.contains("cross-origin-resource-policy: same-origin") && head.contains("no-store") && body.contains("PNG"), "{code} {head}");
    for bad in ["/shot/alpha/T2/none-1280.png", "/shot/alpha/T2/../screen.json", "/shot/alpha/T2/..%2fscreen.json", "/shot/alpha/%2e%2e/tasks.md", "/shot/%2e%2e/T2/smoke-home-1280.png",
                "/shot/alpha/T2x/smoke-home-1280.png", "/shot/nope/T2/smoke-home-1280.png", "/shot/alpha/T2/screen.json", "/shot/alpha/T2", "/shot/alpha/T2/a/b.png", "/shot//T2/x.png"] {
        assert_eq!(http(l.port, "GET", bad, &host).await.0, 404, "{bad}");
    }
    assert_eq!(http(l.port, "GET", ok, "evil.example").await.0, 403);
    assert_eq!(http(l.port, "POST", ok, &host).await.0, 405);
    for (site, want) in [("cross-site", 403), ("same-site", 403), ("same-origin", 200), ("none", 200)] {
        assert_eq!(http_with(l.port, "GET", ok, &host, &format!("Sec-Fetch-Site: {site}\r\n")).await.0, want, "{site}");
    }
}

#[tokio::test]
async fn post_405_unknown_404() {
    let l = start().await;
    let host = format!("localhost:{}", l.port);
    assert_eq!(http(l.port, "POST", "/", &host).await.0, 405);
    assert_eq!(http(l.port, "POST", "/version", &host).await.0, 405);
    assert_eq!(http(l.port, "GET", "/etc/passwd", &host).await.0, 404);
}

#[tokio::test]
async fn ws_foreign_origin_403() {
    let l = start().await;
    assert_eq!(ws(l.port, Some("https://evil.example")).await.err(), Some(403));
    assert_eq!(ws(l.port, Some(&format!("http://localhost:{}.evil.example", l.port))).await.err(), Some(403));
    assert!(ws(l.port, Some(&format!("http://localhost:{}", l.port))).await.is_ok());
    assert!(ws(l.port, Some(&format!("http://127.0.0.1:{}", l.port))).await.is_ok());
}

#[tokio::test]
async fn ws_no_origin_ok() {
    let l = start().await;
    assert!(ws(l.port, None).await.is_ok());
}

#[tokio::test]
async fn first_message_has_all_panes() {
    let l = start().await;
    let mut s = ws(l.port, None).await.unwrap();
    let v = next_json(&mut s).await;
    let keys: Vec<_> = v["panes"].as_object().unwrap().keys().cloned().collect();
    assert_eq!(keys, ["all", "manual", "ofc-data", "p0", "psel", "s-team", "stats"]);
    assert_eq!(v["sig"].as_str().unwrap().len(), 16);
}

#[tokio::test]
async fn second_message_has_only_changed() {
    let l = start().await;
    let mut s = ws(l.port, None).await.unwrap();
    next_json(&mut s).await;
    l.store.0.lock().unwrap().1 = "2026-01-02T00:00".into();
    l.tx.send("s1".into()).unwrap();
    let v = next_json(&mut s).await;
    let keys: Vec<_> = v["panes"].as_object().unwrap().keys().cloned().collect();
    assert!(keys.contains(&"all".into()) && keys.contains(&"p0".into()), "{keys:?}");
    assert!(!keys.contains(&"manual".into()));
}

#[tokio::test]
async fn project_added_sends_reload() {
    let l = start().await;
    let mut s = ws(l.port, None).await.unwrap();
    next_json(&mut s).await;
    l.store.0.lock().unwrap().0 = 2;
    l.tx.send("s1".into()).unwrap();
    assert_eq!(next_json(&mut s).await["reload"], true);
}

#[tokio::test]
async fn ninth_socket_503() {
    let l = start().await;
    let mut open = Vec::new();
    for _ in 0..8 {
        open.push(ws(l.port, None).await.unwrap());
    }
    assert_eq!(ws(l.port, None).await.err(), Some(503));
    drop(open.pop());
    tokio::time::sleep(Duration::from_millis(200)).await;
    assert!(ws(l.port, None).await.is_ok(), "a closed socket frees its slot");
}

#[tokio::test]
async fn client_text_is_ignored() {
    let l = start().await;
    let mut s = ws(l.port, None).await.unwrap();
    next_json(&mut s).await;
    s.send(Message::text("hello")).await.unwrap();
    let r = tokio::time::timeout(Duration::from_millis(500), s.next()).await;
    assert!(r.is_err(), "server must not answer client text");
    l.tx.send("s1".into()).unwrap();
    assert!(next_json(&mut s).await["panes"].is_object(), "socket still open");
}

#[tokio::test]
async fn root_500_on_store_error() {
    struct Bad;
    impl ProjectStore for Bad {
        fn projects(&self) -> Result<Vec<ProjectFiles>, String> { Err("cannot read /x: gone".into()) }
        fn stamp(&self) -> String { String::new() }
    }
    let listener = tokio::net::TcpListener::bind(("127.0.0.1", 0)).await.unwrap();
    let port = listener.local_addr().unwrap().port();
    let (_tx, rx) = watch::channel(String::new());
    fn stamp() -> String { String::new() }
    let s = Server { port, store: Bad, manual: Man, sessions: Sess, clock: Clk, data_label: String::new(), manual_stamp: stamp as fn() -> String, changes: rx,
        settings: Mem::new(), vault: Vault(Arc::new(Mutex::new((None, vec![])))), token: TOKEN.into(), who: "JWT".into(), unix_now: fixed, writable: true, auth_state: Arc::new(MemoryAuthState::default()) };
    tokio::spawn(async move { axum::serve(listener, s.router()).await.unwrap() });
    let (code, _, body) = http(port, "GET", "/", &format!("localhost:{port}")).await;
    assert_eq!((code, body.as_str()), (500, "cannot read /x: gone"));
}

// ---------- /api ----------

/// Raw request with extra headers and a body; returns (status, head, body).
async fn raw(port: u16, method: &str, path: &str, headers: &[(&str, String)], body: &str) -> (u16, String, String) {
    let mut c = TcpStream::connect(("127.0.0.1", port)).await.unwrap();
    let mut req = format!("{method} {path} HTTP/1.1\r\nHost: localhost:{port}\r\nConnection: close\r\nContent-Length: {}\r\n", body.len());
    for (k, v) in headers {
        req.push_str(&format!("{k}: {v}\r\n"));
    }
    req.push_str("\r\n");
    let _ = c.write_all(req.as_bytes()).await;
    let _ = c.write_all(body.as_bytes()).await;
    let mut buf = Vec::new();
    let _ = c.read_to_end(&mut buf).await;
    let text = String::from_utf8_lossy(&buf).to_string();
    let (head, body) = text.split_once("\r\n\r\n").unwrap_or((&text, ""));
    (head[9..12].parse().unwrap(), head.to_string(), body.to_string())
}

/// POST with the Origin, token and content type a real page sends.
async fn post(l: &Live, path: &str, cookie: Option<&str>, body: &str) -> (u16, String, serde_json::Value) {
    let mut h = vec![("Origin", format!("http://localhost:{}", l.port)), ("X-UNO-Token", TOKEN.into()), ("Content-Type", "application/json".into())];
    if let Some(c) = cookie {
        h.push(("Cookie", format!("uno_s={c}")));
    }
    let (code, head, b) = raw(l.port, "POST", path, &h, body).await;
    (code, head, serde_json::from_str(&b).unwrap_or(serde_json::Value::Null))
}

async fn unlock_code(l: &Live, code: &str) -> (u16, String, serde_json::Value) {
    post(l, "/api/unlock", None, &format!(r#"{{"code":"{code}"}}"#)).await
}

fn cookie_of(head: &str) -> String {
    let line = head.lines().find(|x| x.to_lowercase().starts_with("set-cookie:")).expect("no Set-Cookie");
    line.split_once(':').unwrap().1.trim().strip_prefix("uno_s=").unwrap().split(';').next().unwrap().to_string()
}

async fn unlocked(l: &Live) -> String {
    let (code, head, _) = unlock_code(l, &code_at(SECRET, T0)).await;
    assert_eq!(code, 200);
    cookie_of(&head)
}

fn save_body(l: &Live, changes: &str) -> String {
    format!(r#"{{"changes":{changes},"revs":{{"registry":"{}"}}}}"#, l.mem.rev())
}
fn team_save_body(l: &Live, changes: &str) -> String {
    format!(r#"{{"changes":{changes},"revs":{{"registry":"{}","team":"{}"}}}}"#, l.mem.rev(), l.mem.team_rev())
}
const WAVE2: &str = r#"[{"file":"registry","project":"wiki","field":"wave","old":"1","new":"2"}]"#;

#[tokio::test]
async fn post_without_origin_token_or_json_is_403() {
    let l = start().await;
    let origin = ("Origin", format!("http://localhost:{}", l.port));
    let tok = ("X-UNO-Token", TOKEN.to_string());
    let json = ("Content-Type", "application/json".to_string());
    let body = r#"{"code":"000000"}"#;
    let cases: Vec<Vec<(&str, String)>> = vec![
        vec![tok.clone(), json.clone()],
        vec![origin.clone(), json.clone()],
        vec![origin.clone(), ("X-UNO-Token", "wrong".into()), json.clone()],
        vec![origin.clone(), tok.clone()],
        vec![origin.clone(), tok.clone(), ("Content-Type", "text/plain".into())],
        vec![origin.clone(), tok.clone(), ("Content-Type", "application/jsonx".into())],
        vec![origin.clone(), tok.clone(), ("Content-Type", "application/json-seq".into())],
    ];
    for (i, h) in cases.iter().enumerate() {
        assert_eq!(raw(l.port, "POST", "/api/unlock", h, body).await.0, 403, "case {i}");
        assert_eq!(raw(l.port, "POST", "/api/lock", h, "").await.0, 403, "lock case {i}");
        assert_eq!(raw(l.port, "POST", "/api/settings", h, body).await.0, 403, "settings case {i}");
    }
    assert!(l.mem.0.lock().unwrap().logs.is_empty(), "a refused request must not even reach the code check");
    assert_eq!(unlock_code(&l, &code_at(SECRET, T0)).await.0, 200, "no failure was counted either");
}

#[tokio::test]
async fn post_with_foreign_origin_is_403() {
    let l = start().await;
    for o in ["https://evil.example", &format!("http://localhost:{}.evil.example", l.port), &format!("http://localhost:{}/", l.port), "null", &format!("https://localhost:{}", l.port)] {
        let h = [("Origin", o.to_string()), ("X-UNO-Token", TOKEN.into()), ("Content-Type", "application/json".into())];
        assert_eq!(raw(l.port, "POST", "/api/unlock", &h, &format!(r#"{{"code":"{}"}}"#, code_at(SECRET, T0))).await.0, 403, "{o}");
    }
    let h = [("Origin", format!("http://127.0.0.1:{}", l.port)), ("X-UNO-Token", TOKEN.into()), ("Content-Type", "application/json; charset=utf-8".into())];
    assert_eq!(raw(l.port, "POST", "/api/unlock", &h, &format!(r#"{{"code":"{}"}}"#, code_at(SECRET, T0))).await.0, 200);
}

#[tokio::test]
async fn settings_without_cookie_is_403_and_after_lock_too() {
    let l = start().await;
    assert_eq!(post(&l, "/api/settings", None, &save_body(&l, WAVE2)).await.0, 403);
    assert_eq!(post(&l, "/api/settings", Some(&"0".repeat(64)), &save_body(&l, WAVE2)).await.0, 403);
    let c = unlocked(&l).await;
    let (code, head, _) = post(&l, "/api/lock", Some(&c), "").await;
    assert_eq!(code, 204);
    let h = head.to_lowercase();
    assert!(h.contains("set-cookie: uno_s=;") && h.contains("max-age=0"), "{head}");
    assert_eq!(post(&l, "/api/settings", Some(&c), &save_body(&l, WAVE2)).await.0, 403);
    assert_eq!(l.mem.0.lock().unwrap().writes, 0);
    // the cookie is checked on its own, before the body is looked at
    assert_eq!(post(&l, "/api/settings", None, "{not json").await.0, 403);
    assert_eq!(post(&l, "/api/settings", None, r#"{"changes":[],"revs":{},"auto_lock":7}"#).await.0, 403);
    assert_eq!(l.mem.0.lock().unwrap().lock, 10);
}

#[tokio::test]
async fn unlock_sets_a_strict_cookie_and_saves() {
    let l = start().await;
    let (code, head, body) = unlock_code(&l, &code_at(SECRET, T0)).await;
    assert_eq!((code, body["remaining"].as_u64()), (200, Some(600)));
    let c = cookie_of(&head);
    assert_eq!(c.len(), 64);
    assert!(head.contains("HttpOnly; SameSite=Strict; Path=/; Max-Age=600"), "{head}");
    let (code, _, b) = post(&l, "/api/settings", Some(&c), &save_body(&l, WAVE2)).await;
    assert_eq!((code, b["saved"].as_u64()), (200, Some(1)), "{b}");
    assert!(l.mem.0.lock().unwrap().reg.contains("wave: 2"));
    let logs = l.mem.0.lock().unwrap().logs.clone();
    assert_eq!(logs[0]["kind"], "unlock-ok");
    assert!(!logs.iter().any(|x| x.to_string().contains(&code_at(SECRET, T0))), "a code is never logged");
    // auto_lock alone, and an unknown value
    let (code, _, _) = post(&l, "/api/settings", Some(&c), r#"{"changes":[],"revs":{},"auto_lock":30}"#).await;
    assert_eq!((code, l.mem.0.lock().unwrap().lock), (200, 30));
    let (code, _, _) = post(&l, "/api/settings", Some(&c), r#"{"changes":[],"revs":{},"auto_lock":7}"#).await;
    assert_eq!((code, l.mem.0.lock().unwrap().lock), (422, 30));
    assert_eq!(post(&l, "/api/settings", Some(&c), "{not json").await.0, 400);
}

static CLOCK_A: AtomicU64 = AtomicU64::new(T0);
fn clock_a() -> u64 { CLOCK_A.load(Ordering::SeqCst) }

#[tokio::test]
async fn cookie_expires_after_auto_lock() {
    let l = start_with(clock_a, true).await;
    let c = unlocked(&l).await;
    CLOCK_A.store(T0 + 599, Ordering::SeqCst);
    let (code, _, _) = post(&l, "/api/settings", Some(&c), &save_body(&l, WAVE2)).await;
    assert_eq!(code, 200, "still inside 10 minutes");
    // no sliding: the save above did not extend it
    CLOCK_A.store(T0 + 600, Ordering::SeqCst);
    let (code, _, _) = post(&l, "/api/settings", Some(&c), &save_body(&l, r#"[{"file":"registry","project":"wiki","field":"wave","old":"2","new":"3"}]"#)).await;
    assert_eq!(code, 403);
    let (_, _, g) = (0, 0, get_json(&l, "/api/settings", Some(&c)).await);
    assert_eq!(g["unlocked"], false);
    CLOCK_A.store(T0, Ordering::SeqCst);
}

async fn get_json(l: &Live, path: &str, cookie: Option<&str>) -> serde_json::Value {
    let h: Vec<(&str, String)> = cookie.map(|c| vec![("Cookie", format!("uno_s={c}"))]).unwrap_or_default();
    serde_json::from_str(&raw(l.port, "GET", path, &h, "").await.2).unwrap()
}

#[tokio::test]
async fn unlock_accepts_current_and_previous_step_once() {
    let l = start().await;
    let prev = code_at(SECRET, T0 - 30);
    let cur = code_at(SECRET, T0);
    let old = code_at(SECRET, T0 - 60);
    assert_eq!(unlock_code(&l, &old).await.0, 401, "two steps back is too old");
    assert_eq!(unlock_code(&l, &prev).await.0, 200);
    assert_eq!(unlock_code(&l, &prev).await.0, 401, "never twice");
    assert_eq!(unlock_code(&l, &cur).await.0, 200);
    assert_eq!(unlock_code(&l, &cur).await.0, 401, "never twice");
    assert_eq!(unlock_code(&l, &prev).await.0, 401, "an older step after a newer one stays refused");
    let kinds: Vec<String> = l.mem.0.lock().unwrap().logs.iter().map(|x| x["kind"].as_str().unwrap().to_string()).collect();
    assert_eq!(kinds, ["unlock-fail", "unlock-ok", "unlock-fail", "unlock-ok", "unlock-fail", "unlock-fail"]);
    assert!(l.mem.0.lock().unwrap().logs.iter().all(|x| x.as_object().unwrap().len() == 2), "time and kind only");
}

#[tokio::test]
async fn recovery_code_works_once() {
    let l = start().await;
    assert_eq!(unlock_code(&l, " abcde23456 ").await.0, 200, "trimmed, case-insensitive");
    assert_eq!(unlock_code(&l, "ABCDE23456").await.0, 401);
    assert_eq!(unlock_code(&l, "ZZZZZ99999").await.0, 401);
}

static CLOCK_B: AtomicU64 = AtomicU64::new(T0);
fn clock_b() -> u64 { CLOCK_B.load(Ordering::SeqCst) }

#[tokio::test]
async fn five_wrong_codes_pause_five_minutes() {
    let l = start_with(clock_b, true).await;
    for left in [4, 3, 2, 1, 0] {
        let (code, _, b) = unlock_code(&l, "000000").await;
        assert_eq!((code, b["left"].as_u64()), (401, Some(left)));
    }
    let (code, _, b) = unlock_code(&l, &code_at(SECRET, T0)).await;
    assert_eq!((code, b["secs"].as_u64()), (429, Some(300)), "even the right code waits");
    CLOCK_B.store(T0 + 299, Ordering::SeqCst);
    assert_eq!(unlock_code(&l, &code_at(SECRET, T0 + 299)).await.0, 429);
    CLOCK_B.store(T0 + 300, Ordering::SeqCst);
    assert_eq!(unlock_code(&l, &code_at(SECRET, T0 + 300)).await.0, 200);
    let paused_logs = l.mem.0.lock().unwrap().logs.len();
    assert_eq!(paused_logs, 6, "5 failures and 1 success; paused answers are not logged");
    CLOCK_B.store(T0, Ordering::SeqCst);
}

#[tokio::test]
async fn a_success_resets_the_failure_count() {
    let l = start().await;
    for _ in 0..4 {
        unlock_code(&l, "000000").await;
    }
    assert_eq!(unlock_code(&l, &code_at(SECRET, T0)).await.0, 200);
    let (code, _, b) = unlock_code(&l, "000000").await;
    assert_eq!((code, b["left"].as_u64()), (401, Some(4)));
}

#[tokio::test]
async fn unlock_before_setup_is_409() {
    let l = start_with(fixed, false).await;
    let (code, _, b) = unlock_code(&l, "123456").await;
    assert_eq!((code, b["error"].as_str()), (409, Some("not-set-up")));
    assert_eq!(get_json(&l, "/api/settings", None).await["setup"], false);
}

#[tokio::test]
async fn stale_rev_answers_409() {
    let l = start().await;
    let c = unlocked(&l).await;
    let body = format!(r#"{{"changes":{WAVE2},"revs":{{"registry":"deadbeef"}}}}"#);
    let (code, _, b) = post(&l, "/api/settings", Some(&c), &body).await;
    assert_eq!((code, b["stale"].as_str()), (409, Some("registry")));
    assert_eq!(l.mem.0.lock().unwrap().writes, 0);
}

#[tokio::test]
async fn invalid_change_answers_422_with_index() {
    let l = start().await;
    let c = unlocked(&l).await;
    let two = r#"[{"file":"registry","project":"wiki","field":"wave","old":"1","new":"2"},{"file":"registry","project":"wiki","field":"tier","old":"internal","new":"bogus"}]"#;
    let (code, _, b) = post(&l, "/api/settings", Some(&c), &save_body(&l, two)).await;
    assert_eq!(code, 422, "{b}");
    assert_eq!(b["errors"][0]["index"], 1);
    assert!(b["errors"][0]["en"].is_string() && b["errors"][0]["th"].is_string());
    assert_eq!(l.mem.0.lock().unwrap().writes, 0, "all or nothing");
    assert!(l.mem.0.lock().unwrap().reg.contains("wave: 1"));
}

/// Headers that declare 70 000 bytes, and no body at all.
async fn declared_big(l: &Live, path: &str, cookie: Option<&str>) -> Option<u16> {
    let mut c = TcpStream::connect(("127.0.0.1", l.port)).await.unwrap();
    let mut req = format!("POST {path} HTTP/1.1\r\nHost: localhost:{p}\r\nConnection: close\r\nOrigin: http://localhost:{p}\r\nX-UNO-Token: {TOKEN}\r\nContent-Type: application/json\r\nContent-Length: 70000\r\n", p = l.port);
    if let Some(c) = cookie {
        req.push_str(&format!("Cookie: uno_s={c}\r\n"));
    }
    req.push_str("\r\n");
    c.write_all(req.as_bytes()).await.unwrap();
    let mut buf = Vec::new();
    let _ = tokio::time::timeout(Duration::from_secs(3), c.read_to_end(&mut buf)).await;
    String::from_utf8_lossy(&buf).get(9..12).and_then(|s| s.parse().ok())
}

#[tokio::test]
async fn body_over_64kb_is_413() {
    let l = start().await;
    let c = unlocked(&l).await;
    assert_eq!(declared_big(&l, "/api/settings", Some(&c)).await, Some(413));
    assert_eq!(declared_big(&l, "/api/unlock", None).await, Some(413));
    assert_eq!(l.mem.0.lock().unwrap().writes, 0);
}

#[tokio::test]
async fn get_settings_works_locked_and_shows_no_secret() {
    let l = start().await;
    let (code, head, body) = http(l.port, "GET", "/api/settings", &format!("localhost:{}", l.port)).await;
    assert_eq!(code, 200);
    assert!(head.to_lowercase().contains("cache-control: no-store"));
    let v: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!((v["unlocked"].clone(), v["setup"].clone(), v["auto_lock"].clone()), (false.into(), true.into(), 10.into()));
    assert_eq!(v["snapshot"]["registry"][0]["name"], "wiki");
    assert_eq!(v["codes_left"], 1, "how many recovery codes remain, never the codes");
    assert!(v["history"].is_array());
    assert_eq!(v["revs"]["registry"], l.mem.rev());
    for secret in [TOKEN.to_string(), sha256_hex(b"ABCDE23456"), String::from_utf8_lossy(SECRET).to_string(), "recovery".into()] {
        assert!(!body.contains(&secret), "{secret} leaked: {body}");
    }
    assert_eq!(http(l.port, "GET", "/api/settings", "evil.example").await.0, 403);
    let c = unlocked(&l).await;
    let v = get_json(&l, "/api/settings", Some(&c)).await;
    assert_eq!((v["unlocked"].clone(), v["remaining"].clone()), (true.into(), 600.into()));
}

#[tokio::test]
async fn team_change_saves_over_api() {
    let l = start().await;
    let c = unlocked(&l).await;
    let pin = |v: &str| format!(r#"[{{"file":"team","project":"","field":"security-reviewer","old":"auto","new":"{v}"}}]"#);
    let (code, _, b) = post(&l, "/api/settings", Some(&c), &team_save_body(&l, &pin("opus"))).await;
    assert_eq!((code, b["saved"].as_u64()), (200, Some(1)), "{b}");
    assert_eq!(l.mem.0.lock().unwrap().team, "{\n  \"local_fallback\": \"sonnet\",\n  \"members\": {\n    \"security-reviewer\": \"opus\"\n  },\n  \"version\": 2\n}\n");
    let v = get_json(&l, "/api/settings", Some(&c)).await;
    assert_eq!(v["snapshot"]["team"]["security-reviewer"], "opus");
    assert_eq!(v["snapshot"]["team_error"], false);
    assert_eq!(v["revs"]["team"], l.mem.team_rev());
    // a bad value or member is refused with its index, and nothing is written
    let bad = r#"[{"file":"team","project":"","field":"security-reviewer","old":"opus","new":"gpt"}]"#;
    let (code, _, b) = post(&l, "/api/settings", Some(&c), &team_save_body(&l, bad)).await;
    assert_eq!((code, b["errors"][0]["index"].as_u64()), (422, Some(0)), "{b}");
    // back to auto leaves an empty map
    let (code, _, _) = post(&l, "/api/settings", Some(&c), &team_save_body(&l, &pin("auto").replace("\"old\":\"auto\"", "\"old\":\"opus\""))).await;
    assert_eq!(code, 200);
    assert!(l.mem.0.lock().unwrap().team.contains("\"members\": {}"));
    // an unreadable file is reported, not hidden
    l.mem.0.lock().unwrap().team = "{nope".into();
    assert_eq!(get_json(&l, "/api/settings", Some(&c)).await["snapshot"]["team_error"], true);
}

#[tokio::test]
async fn fallback_select_saves() {
    let l = start().await;
    let c = unlocked(&l).await;
    let set = |old: &str, new: &str| format!(r#"[{{"file":"team","project":"","field":"local_fallback","old":"{old}","new":"{new}"}}]"#);
    let v = get_json(&l, "/api/settings", Some(&c)).await;
    assert_eq!(v["snapshot"]["team_fallback"], "sonnet", "default when the file is missing");
    let (code, _, b) = post(&l, "/api/settings", Some(&c), &team_save_body(&l, &set("sonnet", "opus"))).await;
    assert_eq!((code, b["saved"].as_u64()), (200, Some(1)), "{b}");
    assert_eq!(l.mem.0.lock().unwrap().team, "{\n  \"local_fallback\": \"opus\",\n  \"members\": {},\n  \"version\": 2\n}\n");
    assert_eq!(get_json(&l, "/api/settings", Some(&c)).await["snapshot"]["team_fallback"], "opus");
    assert_eq!(l.mem.0.lock().unwrap().logs.last().unwrap()["field"], "local_fallback");
    let (code, _, b) = post(&l, "/api/settings", Some(&c), &team_save_body(&l, &set("opus", "gpt"))).await;
    assert_eq!((code, b["errors"][0]["index"].as_u64()), (422, Some(0)), "{b}");
    assert!(l.mem.0.lock().unwrap().team.contains("\"local_fallback\": \"opus\""), "refused value not written");
}

#[tokio::test]
async fn tool_less_model_is_refused_over_the_api() {
    let l = start().await;
    let c = unlocked(&l).await;
    l.mem.0.lock().unwrap().state = r#"{"version":1,"up":true,"models":[{"name":"Elysium","model":"qwen4:35b-a3b","tools":true},{"name":"Mu","model":"tiny:1b","tools":false}],"context_tokens":65536,"checked":"2026-12-17T03:04:05Z"}"#.into();
    let pin = |v: &str| format!(r#"[{{"file":"team","project":"","field":"developer","old":"auto","new":"{v}"}}]"#);
    let (code, _, b) = post(&l, "/api/settings", Some(&c), &team_save_body(&l, &pin("local:Mu"))).await;
    assert_eq!((code, b["errors"][0]["index"].as_u64()), (422, Some(0)), "{b}");
    assert!(b["errors"][0]["en"].as_str().unwrap().contains("cannot use tools"), "{b}");
    assert_eq!(l.mem.0.lock().unwrap().writes, 0, "nothing written");
    let (code, _, b) = post(&l, "/api/settings", Some(&c), &team_save_body(&l, &pin("local:Elysium"))).await;
    assert_eq!((code, b["saved"].as_u64()), (200, Some(1)), "{b}");
    assert!(l.mem.0.lock().unwrap().team.contains("\"developer\": \"local:Elysium\""));
    // a model the state does not list is saveable (and a saved one stays when the state changes)
    let (code, _, _) = post(&l, "/api/settings", Some(&c), &team_save_body(&l, &pin("local:Gone").replace("\"old\":\"auto\"", "\"old\":\"local:Elysium\""))).await;
    assert_eq!(code, 200);
}

#[tokio::test]
async fn a_save_refreshes_open_sockets() {
    let l = start().await;
    let mut s = ws(l.port, None).await.unwrap();
    next_json(&mut s).await;
    let c = unlocked(&l).await;
    assert_eq!(post(&l, "/api/settings", Some(&c), &save_body(&l, WAVE2)).await.0, 200);
    assert!(next_json(&mut s).await["panes"].is_object());
}

// ---------- escalating pause ----------

static CLOCK_C: AtomicU64 = AtomicU64::new(T0);
fn clock_c() -> u64 { CLOCK_C.load(Ordering::SeqCst) }
static CLOCK_D: AtomicU64 = AtomicU64::new(T0);
fn clock_d() -> u64 { CLOCK_D.load(Ordering::SeqCst) }
static CLOCK_E: AtomicU64 = AtomicU64::new(T0);
fn clock_e() -> u64 { CLOCK_E.load(Ordering::SeqCst) }

/// Five wrong codes, then one more attempt that must be paused; returns the `secs` it reports.
async fn fail_round(l: &Live) -> u64 {
    for _ in 0..5 {
        assert_eq!(unlock_code(l, "000000").await.0, 401);
    }
    let (code, _, b) = unlock_code(l, "000000").await;
    assert_eq!(code, 429);
    b["secs"].as_u64().unwrap()
}

#[tokio::test]
async fn pauses_double_after_each_round_of_failures() {
    let l = start_with(clock_c, true).await;
    assert_eq!(fail_round(&l).await, 300);
    CLOCK_C.store(T0 + 300, Ordering::SeqCst);
    assert_eq!(fail_round(&l).await, 600);
    CLOCK_C.store(T0 + 900, Ordering::SeqCst);
    assert_eq!(fail_round(&l).await, 1200);
    // 429 reports what is left
    CLOCK_C.store(T0 + 900 + 200, Ordering::SeqCst);
    assert_eq!(unlock_code(&l, "000000").await.2["secs"].as_u64(), Some(1000));
    CLOCK_C.store(T0, Ordering::SeqCst);
}

#[tokio::test]
async fn pause_is_capped_at_a_day() {
    let l = start_with(clock_d, true).await;
    let mut t = T0;
    let mut last = 0;
    for _ in 0..14 {
        CLOCK_D.store(t, Ordering::SeqCst);
        last = fail_round(&l).await;
        assert!(last <= 86_400);
        t += last;
    }
    assert_eq!(last, 86_400);
    CLOCK_D.store(T0, Ordering::SeqCst);
}

#[tokio::test]
async fn success_resets_the_pause_length() {
    let l = start_with(clock_e, true).await;
    assert_eq!(fail_round(&l).await, 300);
    CLOCK_E.store(T0 + 300, Ordering::SeqCst);
    assert_eq!(fail_round(&l).await, 600);
    CLOCK_E.store(T0 + 900, Ordering::SeqCst);
    assert_eq!(unlock_code(&l, &code_at(SECRET, T0 + 900)).await.0, 200);
    assert_eq!(fail_round(&l).await, 300, "back to five minutes");
    CLOCK_E.store(T0, Ordering::SeqCst);
}

static CLOCK_F: AtomicU64 = AtomicU64::new(T0);
fn clock_f() -> u64 { CLOCK_F.load(Ordering::SeqCst) }

#[tokio::test]
async fn recovery_code_works_during_a_pause() {
    let l = start_with(clock_f, true).await;
    assert_eq!(fail_round(&l).await, 300);
    assert_eq!(unlock_code(&l, &code_at(SECRET, T0)).await.0, 429, "a 6-digit code still waits");
    let (code, head, _) = unlock_code(&l, "abcde23456").await;
    assert_eq!(code, 200, "a valid recovery code gets through the pause");
    assert!(!cookie_of(&head).is_empty());
    assert_eq!(unlock_code(&l, "abcde23456").await.0, 401, "burned, and the pause is over");
}

// ---------- M1: auto-lock and changes in one save ----------

#[tokio::test]
async fn auto_lock_failure_writes_no_change() {
    let l = start().await;
    let c = unlocked(&l).await;
    l.mem.0.lock().unwrap().lock_fails = true;
    let body = format!(r#"{{"changes":{WAVE2},"revs":{{"registry":"{}"}},"auto_lock":30}}"#, l.mem.rev());
    let (code, _, b) = post(&l, "/api/settings", Some(&c), &body).await;
    assert_eq!(code, 500);
    assert!(b["partial"].is_null() || b["partial"] == false, "{b}");
    assert_eq!(l.mem.0.lock().unwrap().writes, 0, "auto-lock is written first; its failure stops the save");
}

#[tokio::test]
async fn a_refused_change_puts_the_auto_lock_back() {
    let l = start().await;
    let c = unlocked(&l).await;
    let body = r#"{"changes":[{"file":"registry","project":"wiki","field":"wave","old":"1","new":"2"}],"revs":{"registry":"stale"},"auto_lock":30}"#;
    let (code, _, _) = post(&l, "/api/settings", Some(&c), body).await;
    assert_eq!(code, 409);
    assert_eq!(l.mem.0.lock().unwrap().lock, 10, "nothing of a refused save stays");
    let ok = format!(r#"{{"changes":{WAVE2},"revs":{{"registry":"{}"}},"auto_lock":30}}"#, l.mem.rev());
    assert_eq!(post(&l, "/api/settings", Some(&c), &ok).await.0, 200);
    let g = l.mem.0.lock().unwrap();
    assert_eq!((g.lock, g.writes), (30, 1));
}

// ---------- folders other than the defaults: read-only ----------

#[tokio::test]
async fn not_default_folders_refuse_unlock_and_save() {
    let l = start_full(fixed, true, false).await;
    let (code, _, b) = unlock_code(&l, &code_at(SECRET, T0)).await;
    assert_eq!((code, b["error"].as_str()), (403, Some("not-default-folders")), "even the right code");
    let (code, _, b) = post(&l, "/api/settings", Some("whatever"), &save_body(&l, WAVE2)).await;
    assert_eq!((code, b["error"].as_str()), (403, Some("not-default-folders")));
    assert_eq!(l.mem.0.lock().unwrap().writes, 0);
    assert!(l.mem.0.lock().unwrap().logs.is_empty(), "no attempt was even looked at");
    let g = get_json(&l, "/api/settings", None).await;
    assert_eq!(g["writable"], false);
    assert!(g["snapshot"]["registry"][0]["name"] == "wiki", "the settings can still be read: {g}");
}

#[tokio::test]
async fn not_default_folders_page_is_read_only_with_a_note() {
    let l = start_full(fixed, true, false).await;
    let (code, _, body) = http(l.port, "GET", "/", &format!("localhost:{}", l.port)).await;
    assert_eq!(code, 200);
    assert!(!body.contains("<meta name=\"uno-token\""), "no token: the page cannot post");
    assert!(body.contains("data-state=\"readonly\"") && !body.contains("id=\"s-unlock\""));
    assert!(body.contains("แก้ค่าได้เฉพาะเมื่อ --data และ --uno เป็นโฟลเดอร์ปกติ (~/UNO/data, ~/UNO/uno)"), "Thai note");
    assert!(body.contains("--data and --uno are the default folders"), "English note");
    let w = start().await;
    let (_, _, body) = http(w.port, "GET", "/", &format!("localhost:{}", w.port)).await;
    assert!(body.contains("<meta name=\"uno-token\"") && body.contains("id=\"s-unlock\""), "default folders stay editable");
    assert_eq!(get_json(&w, "/api/settings", None).await["writable"], true);
}

#[test]
fn no_random_source_consumes_nothing() {
    let vault = Vault(Arc::new(Mutex::new((Some(SECRET.to_vec()), vec![sha256_hex(b"ABCDE23456")]))));
    let a = adapters_web::Auth::with_cookie_source(fixed, || None);
    assert_eq!(a.unlock(&vault, "ABCDE23456", 10), Err(adapters_web::UnlockError::NoRandom));
    assert_eq!(vault.recovery_hashes().len(), 1, "the recovery code is still there");
    let code = code_at(SECRET, T0);
    assert_eq!(a.unlock(&vault, &code, 10), Err(adapters_web::UnlockError::NoRandom));
    let b = adapters_web::Auth::new(fixed);
    assert!(b.unlock(&vault, "ABCDE23456", 10).is_ok());
    // a fresh Auth shows the TOTP step was never used up on a failed attempt
    let a2 = adapters_web::Auth::with_cookie_source(fixed, || None);
    let _ = a2.unlock(&vault, &code, 10);
    assert!(a2.unlock(&vault, "000000", 10).is_err());
    assert_eq!(a2.unlock(&vault, "000000", 10), Err(adapters_web::UnlockError::Wrong { left: 3 }), "no-random is not counted as a wrong code");
}

#[tokio::test]
async fn chunked_body_over_64kb_is_refused() {
    let l = start().await;
    let mut c = TcpStream::connect(("127.0.0.1", l.port)).await.unwrap();
    let head = format!("POST /api/unlock HTTP/1.1\r\nHost: localhost:{p}\r\nConnection: close\r\nOrigin: http://localhost:{p}\r\nX-UNO-Token: {TOKEN}\r\nContent-Type: application/json\r\nTransfer-Encoding: chunked\r\n\r\n", p = l.port);
    c.write_all(head.as_bytes()).await.unwrap();
    let mut parts = vec![r#"{"code":""#.to_string()];
    parts.extend((0..10).map(|_| "x".repeat(8192)));
    parts.push(r#""}"#.to_string());
    for p in &parts {
        // the server may answer and close before the last chunk; that is fine
        if c.write_all(format!("{:x}\r\n{p}\r\n", p.len()).as_bytes()).await.is_err() {
            break;
        }
    }
    let _ = c.write_all(b"0\r\n\r\n").await;
    let mut buf = Vec::new();
    let _ = tokio::time::timeout(Duration::from_secs(3), c.read_to_end(&mut buf)).await;
    let status: Option<u16> = String::from_utf8_lossy(&buf).get(9..12).and_then(|s| s.parse().ok());
    assert!(status.is_none() || status == Some(413), "got {status:?}");
    assert!(l.mem.0.lock().unwrap().logs.is_empty(), "the oversized request never reached the code check");
    let (code, _, b) = unlock_code(&l, "000000").await;
    assert_eq!((code, b["left"].as_u64()), (401, Some(4)), "no failure was counted for it");
}
