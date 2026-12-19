use super::*;
use std::sync::atomic::{AtomicUsize, Ordering};

static N: AtomicUsize = AtomicUsize::new(0);

struct Tmp(PathBuf);
impl Tmp {
    fn new() -> Self {
        let d = std::env::temp_dir().join(format!("uno-settings-{}-{}", std::process::id(), N.fetch_add(1, Ordering::SeqCst)));
        let _ = fs::remove_dir_all(&d);
        fs::create_dir_all(d.join("data")).unwrap();
        fs::create_dir_all(d.join("uno/registry")).unwrap();
        Tmp(d)
    }
    fn store(&self) -> FsSettings {
        FsSettings { data: self.0.join("data"), uno: self.0.join("uno") }
    }
}
impl Drop for Tmp {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

const PROFILE: &str = "# P\n\n## Preview\n- Run: npm run dev\n- Health: http://localhost:3000/health\n\n## Other\nx\n";
const ZONES: &str = "[forbidden]\n.env\n\n[review]\n**/auth/**\n";
const REGISTRY: &str = "projects:\n  - name: wiki\n    tier: open\n    wave: 1\n";

fn proj(t: &Tmp) {
    let d = t.0.join("data/wiki");
    fs::create_dir_all(&d).unwrap();
    fs::write(d.join("project-profile.md"), PROFILE).unwrap();
    fs::write(d.join("zones"), ZONES).unwrap();
    fs::write(t.0.join("uno/registry/projects.yaml"), REGISTRY).unwrap();
}

fn rev(s: &str) -> String {
    domain::totp::sha256_hex(s.as_bytes())
}

#[test]
fn write_is_atomic_and_keeps_a_bak_and_mode() {
    let t = Tmp::new();
    proj(&t);
    let s = t.store();
    let f = t.0.join("data/wiki/zones");
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        fs::set_permissions(&f, fs::Permissions::from_mode(0o640)).unwrap();
    }
    let new = "[forbidden]\n.env\nsecrets/**\n\n[review]\n**/auth/**\n".to_string();
    s.write(&FileRef::Zones("wiki".into()), &rev(ZONES), new.clone()).unwrap();
    assert_eq!(fs::read_to_string(&f).unwrap(), new);
    assert_eq!(fs::read_to_string(t.0.join("data/wiki/zones.bak")).unwrap(), ZONES);
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        assert_eq!(fs::metadata(&f).unwrap().permissions().mode() & 0o777, 0o640);
    }
    let left: Vec<_> = fs::read_dir(t.0.join("data/wiki")).unwrap().flatten().map(|e| e.file_name().to_string_lossy().to_string()).collect();
    assert!(left.iter().all(|n| !n.ends_with(".tmp")), "no temp file left: {left:?}");
    assert_eq!(s.read(&FileRef::Zones("wiki".into())).unwrap(), new);
}

#[test]
fn stale_rev_is_refused() {
    let t = Tmp::new();
    proj(&t);
    let s = t.store();
    let r = s.write(&FileRef::Zones("wiki".into()), &rev("something else"), "x".into());
    assert_eq!(r, Err(WriteError::Stale));
    assert_eq!(fs::read_to_string(t.0.join("data/wiki/zones")).unwrap(), ZONES);
    assert!(!t.0.join("data/wiki/zones.bak").exists());
}

#[test]
fn names_cannot_leave_their_folder() {
    let t = Tmp::new();
    proj(&t);
    let s = t.store();
    for bad in ["..", ".", "", "a/b", "a\\b", ".x", "_x"] {
        let r = s.write(&FileRef::Zones(bad.into()), "r", "x".into());
        assert!(matches!(r, Err(WriteError::Refused(_))), "{bad:?} -> {r:?}");
        assert_eq!(s.read(&FileRef::Profile(bad.into())), None);
    }
    #[cfg(unix)]
    {
        use std::os::unix::fs::symlink;
        let outside = t.0.join("outside-zones");
        fs::write(&outside, ZONES).unwrap();
        fs::create_dir_all(t.0.join("data/linked")).unwrap();
        symlink(&outside, t.0.join("data/linked/zones")).unwrap();
        let r = s.write(&FileRef::Zones("linked".into()), &rev(ZONES), "x".into());
        assert!(matches!(r, Err(WriteError::Refused(_))), "{r:?}");
        assert_eq!(fs::read_to_string(&outside).unwrap(), ZONES);
        // a project folder that is a symlink out of data
        let other = t.0.join("other-folder");
        fs::create_dir_all(&other).unwrap();
        fs::write(other.join("zones"), ZONES).unwrap();
        symlink(&other, t.0.join("data/escape")).unwrap();
        let r = s.write(&FileRef::Zones("escape".into()), &rev(ZONES), "x".into());
        assert!(matches!(r, Err(WriteError::Refused(_))), "{r:?}");
        assert_eq!(fs::read_to_string(other.join("zones")).unwrap(), ZONES);
        // registry symlinked outside <uno>/registry
        let reg = t.0.join("uno/registry/projects.yaml");
        fs::remove_file(&reg).unwrap();
        let out_reg = t.0.join("out-reg.yaml");
        fs::write(&out_reg, REGISTRY).unwrap();
        symlink(&out_reg, &reg).unwrap();
        let r = s.write(&FileRef::Registry, &rev(REGISTRY), "x".into());
        assert!(matches!(r, Err(WriteError::Refused(_))), "{r:?}");
    }
}

#[test]
fn missing_files_are_left_out_of_the_snapshot() {
    let t = Tmp::new();
    let s = t.store();
    let (snap, revs) = s.snapshot();
    assert!(snap.registry.is_empty() && snap.preview.is_empty() && snap.zones.is_empty());
    // only the team file has a rev when absent: the rev of "no file" (sha256 of nothing)
    assert_eq!(revs.keys().collect::<Vec<_>>(), ["team"]);
    assert_eq!(revs["team"], rev(""));
    proj(&t);
    fs::create_dir_all(t.0.join("data/bare")).unwrap();
    fs::create_dir_all(t.0.join("data/_hidden")).unwrap();
    fs::write(t.0.join("data/_hidden/zones"), ZONES).unwrap();
    fs::create_dir_all(t.0.join("data/halfway")).unwrap();
    fs::write(t.0.join("data/halfway/zones"), ZONES).unwrap();
    let (snap, revs) = s.snapshot();
    assert_eq!(snap.registry[0].name, "wiki");
    assert_eq!(snap.preview.keys().collect::<Vec<_>>(), ["wiki"]);
    assert_eq!(snap.zones.keys().collect::<Vec<_>>(), ["halfway", "wiki"]);
    assert_eq!(revs.get("registry"), Some(&rev(REGISTRY)));
    assert_eq!(revs.get("profile:wiki"), Some(&rev(PROFILE)));
    assert_eq!(revs.get("zones:halfway"), Some(&rev(ZONES)));
    assert!(!revs.contains_key("profile:halfway") && !revs.contains_key("zones:_hidden") && !revs.contains_key("zones:bare"));
}

#[test]
fn hooks_read_edited_files() {
    let t = Tmp::new();
    proj(&t);
    let s = t.store();
    let (_, revs) = s.snapshot();
    let zones = s.read(&FileRef::Zones("wiki".into())).unwrap();
    let z = domain::edit_zones(&zones, "forbidden", None, Some("secrets/**")).unwrap();
    s.write(&FileRef::Zones("wiki".into()), &revs["zones:wiki"], z).unwrap();
    let prof = s.read(&FileRef::Profile("wiki".into())).unwrap();
    let p = domain::edit_preview(&prof, "Health", "http://uat.example.org/health").unwrap();
    s.write(&FileRef::Profile("wiki".into()), &revs["profile:wiki"], p).unwrap();

    let edited = s.read(&FileRef::Profile("wiki".into())).unwrap();
    assert!(crate::checks::profile_targets(&edited).contains(&"http://uat.example.org/health".to_string()));

    let root = t.0.join("proj");
    fs::create_dir_all(&root).unwrap();
    #[cfg(unix)]
    std::os::unix::fs::symlink(t.0.join("data/wiki"), root.join(".uno")).unwrap();
    #[cfg(not(unix))]
    {
        fs::create_dir_all(root.join(".uno")).unwrap();
        fs::copy(t.0.join("data/wiki/zones"), root.join(".uno/zones")).unwrap();
    }
    let hook = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../../../plugins/core/hooks");
    let out = std::process::Command::new("python3")
        .arg("-c")
        .arg("import sys, json; sys.path.insert(0, sys.argv[1]); import guard_zones; print(json.dumps(guard_zones.load_zones(sys.argv[2])))")
        .arg(&hook)
        .arg(&root)
        .output()
        .expect("python3");
    assert!(out.status.success(), "{}", String::from_utf8_lossy(&out.stderr));
    let v: serde_json::Value = serde_json::from_slice(&out.stdout).unwrap();
    let forbidden: Vec<&str> = v["forbidden"].as_array().unwrap().iter().filter_map(|x| x.as_str()).collect();
    assert!(forbidden.contains(&"secrets/**") && forbidden.contains(&".env"), "{forbidden:?}");
}

/// The host set guard_browser.py reads from `<root>/.uno/project-profile.md`.
fn browser_hosts(root: &Path) -> Vec<String> {
    let hook = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../../../plugins/core/hooks");
    let out = std::process::Command::new("python3")
        .arg("-c")
        .arg("import sys, json; sys.path.insert(0, sys.argv[1]); import guard_browser; print(json.dumps(sorted(guard_browser.preview(sys.argv[2])[1])))")
        .arg(&hook)
        .arg(root)
        .output()
        .expect("python3");
    assert!(out.status.success(), "{}", String::from_utf8_lossy(&out.stderr));
    serde_json::from_slice(&out.stdout).unwrap()
}

#[cfg(unix)]
#[test]
fn browser_guard_reads_the_hosts_that_were_saved() {
    let t = Tmp::new();
    proj(&t);
    let s = t.store();
    let (snap, revs) = s.snapshot();
    let saved = "dev.test, localhost:5173 https://uat.example.org/health";
    let change = domain::Change {
        file: domain::SettingFile::Preview,
        project: "wiki".into(),
        field: "Allowed hosts".into(),
        old: String::new(),
        new: saved.into(),
        confirm: None,
    };
    assert!(domain::validate(std::slice::from_ref(&change), &snap).is_empty());
    let p = domain::edit_preview(&s.read(&FileRef::Profile("wiki".into())).unwrap(), "Allowed hosts", saved).unwrap();
    s.write(&FileRef::Profile("wiki".into()), &revs["profile:wiki"], p).unwrap();
    let root = t.0.join("proj");
    fs::create_dir_all(&root).unwrap();
    std::os::unix::fs::symlink(t.0.join("data/wiki"), root.join(".uno")).unwrap();
    assert_eq!(browser_hosts(&root), ["dev.test", "localhost:5173", "uat.example.org"]);
    // the value from the review is refused, so it can never reach the file
    let bypass = domain::Change { new: "dev.test ( prod.example.com".into(), ..change };
    assert!(!domain::validate(&[bypass], &snap).is_empty());
}

#[cfg(unix)]
#[test]
fn zones_are_read_the_same_by_the_page_and_the_hook() {
    let t = Tmp::new();
    proj(&t);
    let messy = "# top\n  [ Forbidden ]  \n  .env  \n\t.uno/zones\n\n[review]\n**/auth/**\n[other]\nnot-a-zone\n[FORBIDDEN]\nsecrets/**\n[x\n  # note\n";
    fs::write(t.0.join("data/wiki/zones"), messy).unwrap();
    let root = t.0.join("proj");
    fs::create_dir_all(&root).unwrap();
    std::os::unix::fs::symlink(t.0.join("data/wiki"), root.join(".uno")).unwrap();
    let hook = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../../../plugins/core/hooks");
    let out = std::process::Command::new("python3")
        .arg("-c")
        .arg("import sys, json; sys.path.insert(0, sys.argv[1]); import guard_zones; print(json.dumps(guard_zones.load_zones(sys.argv[2])))")
        .arg(&hook)
        .arg(&root)
        .output()
        .expect("python3");
    assert!(out.status.success(), "{}", String::from_utf8_lossy(&out.stderr));
    let v: serde_json::Value = serde_json::from_slice(&out.stdout).unwrap();
    let (f, r) = t.store().snapshot().0.zones["wiki"].clone();
    assert_eq!(serde_json::json!(f), v["forbidden"]);
    assert_eq!(serde_json::json!(r), v["review"]);
}

#[test]
fn history_is_appended_as_json_lines() {
    let t = Tmp::new();
    let s = t.store();
    s.log(serde_json::json!({"time": "2026-12-10 09:00", "kind": "edit"}));
    s.log(serde_json::json!({"time": "2026-12-10 09:01", "kind": "edit2"}));
    let p = t.0.join("data/settings-history.log");
    let text = fs::read_to_string(&p).unwrap();
    let lines: Vec<&str> = text.lines().collect();
    assert_eq!(lines.len(), 2);
    assert!(text.ends_with('\n'));
    let v: serde_json::Value = serde_json::from_str(lines[1]).unwrap();
    assert_eq!(v["kind"], "edit2");
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        assert_eq!(fs::metadata(&p).unwrap().permissions().mode() & 0o777, 0o600);
    }
}

#[test]
fn auto_lock_defaults_and_accepts_only_known_values() {
    let t = Tmp::new();
    let s = t.store();
    assert_eq!(s.auto_lock_minutes(), 10);
    assert!(s.set_auto_lock_minutes(7).is_err());
    assert_eq!(s.auto_lock_minutes(), 10);
    s.set_auto_lock_minutes(30).unwrap();
    assert_eq!(s.auto_lock_minutes(), 30);
    assert_eq!(fs::read_to_string(t.0.join("data/settings.json")).unwrap().replace(' ', ""), "{\"auto_lock_minutes\":30}");
}

#[test]
fn history_reads_the_newest_lines_first_and_skips_junk() {
    let t = Tmp::new();
    let s = t.store();
    assert!(s.history(20).is_empty(), "no log yet");
    for i in 0..25 {
        s.log(serde_json::json!({"n": i}));
    }
    let p = t.0.join("data/settings-history.log");
    let mut text = fs::read_to_string(&p).unwrap();
    text.push_str("not json\n");
    fs::write(&p, text).unwrap();
    let h = s.history(20);
    assert_eq!(h.len(), 20);
    assert_eq!((h[0]["n"].as_u64(), h[19]["n"].as_u64()), (Some(24), Some(5)));
}

// ---------- I3: no write follows a planted link ----------

#[cfg(unix)]
fn mode_of(p: &Path) -> u32 {
    use std::os::unix::fs::PermissionsExt;
    fs::metadata(p).unwrap().permissions().mode() & 0o777
}

#[cfg(unix)]
#[test]
fn planted_links_at_temp_like_names_are_never_followed() {
    use std::os::unix::fs::symlink;
    let t = Tmp::new();
    proj(&t);
    let s = t.store();
    let victim = t.0.join("victim");
    fs::write(&victim, "keep me").unwrap();
    let dir = t.0.join("data/wiki");
    let pid = std::process::id();
    for name in [format!(".zones.{pid}.tmp"), format!(".zones.bak.{pid}.tmp"), "zones.bak".to_string()] {
        symlink(&victim, dir.join(name)).unwrap();
    }
    symlink(&victim, t.0.join(format!("data/.settings.json.{pid}.tmp"))).unwrap();
    let new = "[forbidden]\n.env\nsecrets/**\n\n[review]\n**/auth/**\n".to_string();
    s.write(&FileRef::Zones("wiki".into()), &rev(ZONES), new.clone()).unwrap();
    s.set_auto_lock_minutes(5).unwrap();
    assert_eq!(fs::read_to_string(&victim).unwrap(), "keep me");
    assert_eq!(fs::read_to_string(dir.join("zones")).unwrap(), new);
    let bak = dir.join("zones.bak");
    assert!(!fs::symlink_metadata(&bak).unwrap().file_type().is_symlink(), "the .bak link was replaced, not followed");
    assert_eq!(fs::read_to_string(&bak).unwrap(), ZONES);
    assert_eq!(s.auto_lock_minutes(), 5);
}

#[cfg(unix)]
#[test]
fn a_settings_file_that_is_itself_a_link_is_refused() {
    use std::os::unix::fs::symlink;
    let t = Tmp::new();
    proj(&t);
    let s = t.store();
    // a link that stays inside the data folder is still refused for writing
    let dir = t.0.join("data/wiki");
    fs::rename(dir.join("zones"), dir.join("zones-real")).unwrap();
    symlink(dir.join("zones-real"), dir.join("zones")).unwrap();
    let r = s.write(&FileRef::Zones("wiki".into()), &rev(ZONES), "x".into());
    assert!(matches!(r, Err(WriteError::Refused(_))), "{r:?}");
    assert_eq!(fs::read_to_string(dir.join("zones-real")).unwrap(), ZONES);
    // settings.json as a link
    let other = t.0.join("other.json");
    fs::write(&other, "{}").unwrap();
    symlink(&other, t.0.join("data/settings.json")).unwrap();
    assert!(s.set_auto_lock_minutes(30).is_err());
    assert_eq!(fs::read_to_string(&other).unwrap(), "{}");
}

#[cfg(unix)]
#[test]
fn bak_and_new_file_keep_the_source_mode() {
    use std::os::unix::fs::PermissionsExt;
    let t = Tmp::new();
    proj(&t);
    let s = t.store();
    let f = t.0.join("data/wiki/zones");
    fs::set_permissions(&f, fs::Permissions::from_mode(0o640)).unwrap();
    // an old .bak with a wider mode is replaced, mode included
    fs::write(t.0.join("data/wiki/zones.bak"), "old").unwrap();
    fs::set_permissions(t.0.join("data/wiki/zones.bak"), fs::Permissions::from_mode(0o666)).unwrap();
    s.write(&FileRef::Zones("wiki".into()), &rev(ZONES), "[forbidden]\n.env\n".into()).unwrap();
    assert_eq!(mode_of(&f), 0o640);
    assert_eq!(mode_of(&t.0.join("data/wiki/zones.bak")), 0o640);
}

fn team_change(id: &str, new: &str) -> domain::Change {
    domain::Change { file: domain::SettingFile::Team, project: String::new(), field: id.into(), old: String::new(), new: new.into(), confirm: None }
}

fn apply(s: &FsSettings, changes: &[domain::Change], revs: &BTreeMap<String, String>) -> app::ApplyResult {
    app::apply_changes(s, changes, revs, "JWT", "2026-12-11 09:00")
}

#[test]
fn team_changes_write_one_file_with_bak_and_history() {
    use app::ApplyResult;
    let t = Tmp::new();
    let s = t.store();
    let f = t.0.join("data/team-models.json");
    let first = "{\n  \"members\": {\n    \"developer\": \"sonnet\"\n  },\n  \"version\": 1\n}\n";
    fs::write(&f, first).unwrap();
    let (snap, revs) = s.snapshot();
    assert_eq!(snap.team.get("developer").map(String::as_str), Some("sonnet"));
    assert!(!snap.team_error);
    assert_eq!(revs["team"], rev(first));
    let r = apply(&s, &[team_change("architect", "opus"), team_change("developer", "auto")], &revs);
    assert_eq!(r, ApplyResult::Saved(2));
    assert_eq!(fs::read_to_string(&f).unwrap(), "{\n  \"local_fallback\": \"sonnet\",\n  \"members\": {\n    \"architect\": \"opus\"\n  },\n  \"version\": 2\n}\n");
    assert_eq!(fs::read_to_string(t.0.join("data/team-models.json.bak")).unwrap(), first);
    let h = s.history(10);
    assert_eq!(h.len(), 2);
    assert!(h.iter().all(|l| l["kind"] == "change" && l["file"] == "team"));
}

#[cfg(unix)]
#[test]
fn missing_team_file_is_created_on_first_pin() {
    use app::ApplyResult;
    let t = Tmp::new();
    let s = t.store();
    let f = t.0.join("data/team-models.json");
    let (snap, revs) = s.snapshot();
    assert!(snap.team.is_empty() && !snap.team_error);
    assert_eq!(revs["team"], rev(""));
    let r = apply(&s, &[team_change("test-writer", "haiku")], &revs);
    assert_eq!(r, ApplyResult::Saved(1));
    assert_eq!(fs::read_to_string(&f).unwrap(), "{\n  \"local_fallback\": \"sonnet\",\n  \"members\": {\n    \"test-writer\": \"haiku\"\n  },\n  \"version\": 2\n}\n");
    assert_eq!(mode_of(&f), 0o600);
    assert!(!t.0.join("data/team-models.json.bak").exists(), "nothing to back up");
    // a file that appears after the snapshot makes the save stale
    let t2 = Tmp::new();
    let s2 = t2.store();
    let (_, revs2) = s2.snapshot();
    fs::write(t2.0.join("data/team-models.json"), "{\"members\": {\"developer\": \"opus\"}}").unwrap();
    assert_eq!(apply(&s2, &[team_change("test-writer", "haiku")], &revs2), ApplyResult::Stale("team".into()));
    assert!(fs::read_to_string(t2.0.join("data/team-models.json")).unwrap().contains("developer"));
}

#[cfg(unix)]
#[test]
fn team_symlink_leaf_is_refused() {
    use std::os::unix::fs::symlink;
    let t = Tmp::new();
    let s = t.store();
    let real = t.0.join("data/real.json");
    fs::write(&real, "{\"members\": {}}").unwrap();
    symlink(&real, t.0.join("data/team-models.json")).unwrap();
    let r = s.write(&FileRef::Team, &rev("{\"members\": {}}"), "x".into());
    assert!(matches!(r, Err(WriteError::Refused(_))), "{r:?}");
    // a dangling link is refused too, not created through
    let t = Tmp::new();
    let s = t.store();
    symlink(t.0.join("nowhere"), t.0.join("data/team-models.json")).unwrap();
    let r = s.write(&FileRef::Team, &rev(""), "x".into());
    assert!(matches!(r, Err(WriteError::Refused(_))), "{r:?}");
    assert!(!t.0.join("nowhere").exists());
}

#[test]
fn corrupt_team_file_sets_team_error_and_is_not_overwritten_without_rev() {
    use app::ApplyResult;
    let t = Tmp::new();
    let s = t.store();
    let f = t.0.join("data/team-models.json");
    fs::write(&f, "{ not json").unwrap();
    let (snap, revs) = s.snapshot();
    assert!(snap.team_error && snap.team.is_empty());
    // wrong rev: stale, untouched
    let r = s.write(&FileRef::Team, "deadbeef", "{}".into());
    assert_eq!(r, Err(WriteError::Stale));
    // right rev, but the editor refuses to edit unreadable text: nothing written
    assert!(matches!(apply(&s, &[team_change("developer", "opus")], &revs), ApplyResult::Invalid(_)));
    assert_eq!(fs::read_to_string(&f).unwrap(), "{ not json");
    assert!(!t.0.join("data/team-models.json.bak").exists());
}

#[test]
fn newer_team_file_is_flagged_and_never_rewritten() {
    use app::ApplyResult;
    let t = Tmp::new();
    let s = t.store();
    let f = t.0.join("data/team-models.json");
    let v2 = "{\"version\": 3, \"members\": {\"architect\": \"opus\"}}";
    fs::write(&f, v2).unwrap();
    let (snap, revs) = s.snapshot();
    assert!(snap.team_newer && !snap.team_error, "flagged as newer, not unreadable");
    assert_eq!(snap.team.get("architect").map(String::as_str), Some("opus"));
    assert!(matches!(apply(&s, &[team_change("developer", "opus")], &revs), ApplyResult::Invalid(_)));
    assert_eq!(fs::read_to_string(&f).unwrap(), v2, "file untouched");
    assert!(!t.0.join("data/team-models.json.bak").exists());
}

const STATE: &str = r#"{"version":1,"up":true,"models":[{"name":"Elysium","model":"qwen4:35b-a3b","tools":true}],"context_tokens":65536,"checked":"2026-12-17T03:04:05Z"}"#;

#[test]
fn local_ai_state_file_is_read_into_the_snapshot() {
    let t = Tmp::new();
    let s = t.store();
    assert_eq!(s.snapshot().0.local_ai, None, "no file: not set up");
    let f = t.0.join("data/local-ai-state.json");
    fs::write(&f, STATE).unwrap();
    let (snap, revs) = s.snapshot();
    let st = snap.local_ai.expect("state read");
    assert!(st.up && st.models.len() == 1 && st.models[0].name == "Elysium" && st.checked == "2026-12-17T03:04:05Z");
    assert!(!revs.keys().any(|k| k.contains("local")), "the state is no setting file: it has no rev");
    for bad in ["{ nope", "[]", ""] {
        fs::write(&f, bad).unwrap();
        assert_eq!(s.snapshot().0.local_ai, None, "{bad:?}");
    }
    // a link is not followed (the launcher writes a plain file)
    fs::write(t.0.join("elsewhere.json"), STATE).unwrap();
    fs::remove_file(&f).unwrap();
    std::os::unix::fs::symlink(t.0.join("elsewhere.json"), &f).unwrap();
    assert_eq!(s.snapshot().0.local_ai, None);
    // and an oversized file is ignored
    fs::remove_file(&f).unwrap();
    fs::write(&f, format!("{STATE}{}", " ".repeat(300_000))).unwrap();
    assert_eq!(s.snapshot().0.local_ai, None);
}

#[test]
fn no_network_calls_from_settings() {
    // The state file is the only Local AI input: a listener standing where UNO_LOCAL_AI_URL points
    // never sees a connection while the Settings snapshot is read.
    let listener = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
    listener.set_nonblocking(true).unwrap();
    std::env::set_var("UNO_LOCAL_AI_URL", format!("http://{}", listener.local_addr().unwrap()));
    let t = Tmp::new();
    fs::write(t.0.join("data/local-ai-state.json"), STATE).unwrap();
    let (snap, _) = t.store().snapshot();
    assert!(snap.local_ai.is_some());
    assert!(matches!(listener.accept(), Err(e) if e.kind() == std::io::ErrorKind::WouldBlock), "no connection was made");
    std::env::remove_var("UNO_LOCAL_AI_URL");
    // and the code that serves the page carries no HTTP client or socket
    for src in [include_str!("settings.rs"), include_str!("../../domain/src/settings.rs"), include_str!("../../adapters-web/src/settings_view.rs"), include_str!("../../adapters-web/src/api.rs")] {
        for needle in ["TcpStream", "std::net", "reqwest", "ureq", "UNO_LOCAL_AI_URL", "/health/liveliness", "/model/info"] {
            assert!(!src.contains(needle), "{needle}");
        }
    }
}
