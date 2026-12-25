use adapters_fs::*;
use app::ports::{ManualSource, ProjectStore};
use std::path::{Path, PathBuf};

fn fixture() -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR")).join("../../tests/fixtures/data")
}

fn temp(name: &str) -> PathBuf {
    let d = std::env::temp_dir().join(format!("uno-fs-{name}-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&d);
    std::fs::create_dir_all(&d).unwrap();
    d
}

#[test]
fn parse_audit_skips_garbage_and_non_utf8() {
    let bad = String::from_utf8_lossy(&[0xff, 0xfe]).to_string();
    let text = format!("not json\n{{}}\n{bad}\n{{\"time\":\"t\",\"event\":\"smoke\",\"extra\":1}}\n[1,2]\n");
    let r = parse_audit(&text);
    assert_eq!(r.len(), 3, "{{}}, the smoke line, and [1,2] parse as JSON");
    assert_eq!(r[0], domain::AuditRecord::default());
    assert_eq!((r[1].time.as_str(), r[1].event.as_str()), ("t", "smoke"));
}

#[test]
fn parse_audit_non_string_fields_are_empty() {
    let r = parse_audit("{\"time\":5,\"event\":null,\"task\":[\"T1\"]}");
    assert_eq!(r[0], domain::AuditRecord::default());
}

#[test]
fn parse_tasks_normalises_status_and_dedupes() {
    let text = "| ID | Task | Status |\n|---|---|---|\n| T1 | A | **Done** |\n| T2 | B | `dropped` |\n| T3 | C | In progress |\n| T1 | dup | open |\n| T2a | x | open |\n| X1 | y | open |\n| T | z | open |\nfree text\n";
    let t = parse_tasks(text);
    let got: Vec<_> = t.iter().map(|t| (t.id.as_str(), t.title.as_str(), t.status.as_str())).collect();
    assert_eq!(got, [("T1", "A", "done"), ("T2", "B", "dropped"), ("T3", "C", "in")]);
}

#[test]
fn parse_tasks_without_header_is_empty() {
    assert!(parse_tasks("| T1 | A | open |\n").is_empty());
}

#[test]
fn store_lists_fixture_projects() {
    let p = FsStore { root: fixture(), registry: None }.projects().unwrap();
    let names: Vec<_> = p.iter().map(|p| p.name.as_str()).collect();
    assert_eq!(names, ["alpha", "beta"]);
    assert_eq!(p[0].audit.len(), 15, "13 + two model lines in tokens.log (v0.5.47)");
    assert_eq!(p[0].tasks.len(), 6, "4 + T5, T6 added for the queue (v0.5.48)");
    assert!(p[1].audit.is_empty());
    assert_eq!(p[1].tasks.len(), 1);
}

#[test]
fn store_keeps_folder_with_empty_files() {
    let d = temp("empty");
    std::fs::create_dir_all(d.join("delta")).unwrap();
    std::fs::write(d.join("delta/audit.log"), "").unwrap();
    let p = FsStore { root: d.clone(), registry: None }.projects().unwrap();
    assert_eq!(p.len(), 1);
    assert!(p[0].audit.is_empty() && p[0].tasks.is_empty());
    std::fs::remove_dir_all(d).unwrap();
}

#[test]
fn store_missing_root_errors() {
    let e = FsStore { root: PathBuf::from("/nonexistent-uno"), registry: None }.projects().err().unwrap();
    assert!(e.starts_with("cannot read /nonexistent-uno: "), "{e}");
}

#[test]
fn stamp_changes_when_a_file_grows() {
    let d = temp("stamp");
    std::fs::create_dir_all(d.join("a")).unwrap();
    std::fs::write(d.join("a/audit.log"), "x").unwrap();
    let s = FsStore { root: d.clone(), registry: None };
    let before = s.stamp();
    std::fs::write(d.join("a/audit.log"), "xy").unwrap();
    assert_ne!(before, s.stamp());
    std::fs::remove_dir_all(d).unwrap();
}

#[test]
fn stamp_changes_when_team_models_changes() {
    let d = temp("stampteam");
    std::fs::create_dir_all(d.join("a")).unwrap();
    let s = FsStore { root: d.clone(), registry: None };
    let none = s.stamp();
    std::fs::write(d.join("team-models.json"), "{\"version\":1,\"members\":{}}").unwrap();
    let made = s.stamp();
    assert_ne!(none, made, "a new file");
    std::fs::write(d.join("team-models.json"), "{ not json").unwrap();
    assert_ne!(made, s.stamp(), "a hand edit or corruption");
    std::fs::remove_dir_all(d).unwrap();
}

#[test]
fn manual_reads_both_languages() {
    let m = FsManual { en_path: fixture().join("manual.md") }.manual();
    assert!(m.en.unwrap().starts_with("# Fixture manual"));
    assert!(m.th.unwrap().starts_with("# คู่มือทดสอบ"));
    assert_eq!(m.location, fixture().join("manual.md").display().to_string());
}

#[test]
fn manual_falls_back_when_th_missing() {
    let d = temp("man");
    std::fs::write(d.join("manual.md"), "# EN").unwrap();
    let m = FsManual { en_path: d.join("manual.md") }.manual();
    assert_eq!((m.en.as_deref(), m.th.as_deref()), (Some("# EN"), None));
    assert!(!manual_stamp(&d.join("manual.md")).is_empty());
    std::fs::remove_dir_all(d).unwrap();
}

#[test]
fn parse_audit_reads_session_id() {
    let r = parse_audit("{\"time\":\"t\",\"session\":\"abc\",\"action\":\"session-start\"}\n");
    assert_eq!((r[0].session.as_str(), r[0].action.as_str()), ("abc", "session-start"));
}

#[test]
fn audit_sessions_counts_open_sessions_per_project() {
    let d = temp("sess");
    for p in ["alpha", "beta", "_old"] {
        std::fs::create_dir_all(d.join(p)).unwrap();
    }
    let line = |t: &str, s: &str, a: &str| format!("{{\"time\":\"{t}\",\"session\":\"{s}\",\"action\":\"{a}\"}}\n");
    std::fs::write(d.join("alpha/audit.log"), line("2026-11-27T02:50:00+00:00", "a1", "session-start")
        + &line("2026-11-27T02:55:00+00:00", "a2", "session-start") + &line("2026-11-27T02:56:00+00:00", "a2", "session-end")).unwrap();
    std::fs::write(d.join("beta/audit.log"), line("2026-11-27T01:00:00+00:00", "b1", "session-start")).unwrap();
    std::fs::write(d.join("_old/audit.log"), line("2026-11-27T02:59:00+00:00", "o1", "session-start")).unwrap();
    let now = domain::parse_time("2026-11-27T03:00:00+00:00").unwrap();
    let m = sessions_at(&d, now);
    assert_eq!(m, std::collections::BTreeMap::from([("alpha".to_string(), 1)]));
    std::fs::remove_dir_all(d).unwrap();
}

#[test]
fn audit_sessions_probe_always_knows() {
    use app::ports::SessionProbe;
    let m = AuditSessions { root: PathBuf::from("/nonexistent-uno") }.open_sessions();
    assert_eq!(m, Some(std::collections::BTreeMap::new()));
}

#[test]
fn parse_tasks_reads_priority_and_depends_on_when_present() {
    let t = parse_tasks("| ID | Task | Priority | depends_on | Status |\n|---|---|---|---|---|\n| T3 | a | **p1** | T1 (api), T2 | ready |\n| T4 | b | high | — | ready |\n");
    assert_eq!((t[0].priority.as_str(), t[0].depends_on.clone()), ("P1", vec!["T1".to_string(), "T2".to_string()]));
    assert_eq!((t[1].priority.as_str(), t[1].depends_on.len()), ("", 0));
    let old = parse_tasks("| ID | Task | Status |\n|---|---|---|\n| T1 | a | ready |\n");
    assert_eq!((old[0].priority.as_str(), old[0].depends_on.len()), ("", 0));
}

#[test]
fn parse_tasks_splits_cross_project_ids_from_local_ones() {
    let t = parse_tasks("| ID | Task | Priority | depends_on | Status |\n|---|---|---|---|---|\n| T3 | a | P2 | T2, his-api:T5 (api), his-api:t5, web-portal:T1 | ready |\n| T4 | b | P2 | Foo:T9, -x:T1, a:T1:T2, a.b:T7, BR-API:T5, T8, x_y:T1 | ready |\n");
    assert_eq!(t[0].depends_on, vec!["T2".to_string()]);
    assert_eq!(t[0].cross_deps, vec![("his-api".to_string(), "T5".to_string()), ("web-portal".to_string(), "T1".to_string())]);
    let cross: Vec<(String, String)> = [("Foo", "T9"), ("a", "T1"), ("BR-API", "T5"), ("x_y", "T1")].iter().map(|(p, t)| (p.to_string(), t.to_string())).collect();
    assert_eq!(t[1].cross_deps, cross, "Foo:T9 and BR-API:T5 are project names (case-sensitive); -x:T1 and a.b:T7 are not");
    assert_eq!(t[1].depends_on, vec!["T1".to_string(), "T2".to_string(), "T7".to_string(), "T8".to_string()]);
}

#[test]
fn store_resolves_cross_project_deps_from_the_other_tasks_md() {
    let d = temp("cross");
    let table = |rows: &str| format!("| ID | Task | Priority | depends_on | Status |\n|---|---|---|---|---|\n{rows}");
    std::fs::create_dir_all(d.join("web")).unwrap();
    std::fs::create_dir_all(d.join("api")).unwrap();
    std::fs::write(d.join("web/tasks.md"), table("| T1 | a | P2 | api:T5, api:T6, api:T7, ghost:T1 | ready |\n")).unwrap();
    std::fs::write(d.join("api/tasks.md"), table("| T5 | x | P2 | — | done |\n| T6 | y | P2 | — | in-review |\n")).unwrap();
    let files = FsStore { root: d.clone(), registry: None }.projects().unwrap();
    let web = files.iter().find(|f| f.name == "web").unwrap();
    let get = |p: &str, t: &str| web.cross.get(&(p.to_string(), t.to_string())).copied();
    assert_eq!(get("api", "T5"), Some(domain::Cross::Done));
    assert_eq!(get("api", "T6"), Some(domain::Cross::Open));
    assert_eq!(get("api", "T7"), None, "unknown task: not in the map, which the queue reads as missing");
    assert_eq!(get("ghost", "T1"), None);
    let _ = std::fs::remove_dir_all(&d);
}

#[test]
fn parse_tasks_reads_origin_only_from_the_start_of_notes() {
    let t = parse_tasks("| ID | Task | Status | Notes |\n|---|---|---|---|\n| T1 | a | proposed | from his-api T5; changes: `x` at src/a.py:3 |\n| T2 | b | proposed | see: from his-api T5 |\n| T3 | c | proposed | from a.b T5 |\n| T4 | d | proposed | from web T12: why |\n| T5 | e | proposed | from web T |\n| T6 | f | proposed | from BR-API T5; x |\n| T7 | g | proposed | from -x T5 |\n");
    assert_eq!(t[0].origin, Some(("his-api".to_string(), "T5".to_string())));
    assert_eq!(t[1].origin, None, "not at the start of the cell");
    assert_eq!(t[2].origin, None, "not a project name (dot)");
    assert_eq!(t[3].origin, Some(("web".to_string(), "T12".to_string())));
    assert_eq!(t[4].origin, None);
    assert_eq!(t[5].origin, Some(("BR-API".to_string(), "T5".to_string())), "upper-case project name");
    assert_eq!(t[6].origin, None, "a name does not start with -");
    let old = parse_tasks("| ID | Task | Status |\n|---|---|---|\n| T1 | a | ready |\n");
    assert_eq!(old[0].origin, None, "no Notes column");
}

#[test]
fn store_fills_linked_from_the_registry() {
    let uno = temp("links-uno");
    let d = uno.join("data");
    std::fs::create_dir_all(d.join("web")).unwrap();
    std::fs::create_dir_all(d.join("api")).unwrap();
    std::fs::create_dir_all(uno.join("registry")).unwrap();
    for p in ["web", "api"] {
        std::fs::write(d.join(p).join("tasks.md"), "| ID | Task | Status |\n|---|---|---|\n| T1 | a | ready |\n").unwrap();
    }
    std::fs::write(uno.join("registry/projects.yaml"),
        "projects:\n  - name: web\n    onboarding: done\n    linked: [api, auth]  # both\n  - name: api\n    linked:\n      - web\n").unwrap();
    let files = FsStore { root: d.clone(), registry: Some(uno.join("registry/projects.yaml")) }.projects().unwrap();
    let get = |n: &str| files.iter().find(|f| f.name == n).unwrap().linked.clone();
    assert_eq!(get("web"), vec!["api".to_string(), "auth".to_string()]);
    assert!(get("api").is_empty(), "a block list is not a link");
    let _ = std::fs::remove_dir_all(&uno);
}

#[test]
fn closed_tasks_in_the_archive_still_count() {
    // v0.5.64: archive_tasks.py moves closed rows to tasks-archive.md; a row in tasks.md wins over the same one there.
    let d = temp("archive");
    std::fs::create_dir_all(d.join("web")).unwrap();
    std::fs::create_dir_all(d.join("api")).unwrap();
    let table = |rows: &str| format!("| ID | Task | Priority | depends_on | Status |\n|---|---|---|---|---|\n{rows}");
    std::fs::write(d.join("web/tasks.md"), table("| T3 | c | P2 | api:T1 | ready |\n| T2 | b again | P2 | — | in-progress |\n")).unwrap();
    std::fs::write(d.join("api/tasks.md"), table("")).unwrap();
    std::fs::write(d.join("api/tasks-archive.md"), table("| T1 | x | P2 | — | done |\n")).unwrap();
    let s = FsStore { root: d.clone(), registry: None };
    let before = s.stamp();
    std::fs::write(d.join("web/tasks-archive.md"), table("| T1 | a | P2 | — | done |\n| T2 | b | P2 | — | done |\n")).unwrap();
    assert_ne!(before, s.stamp(), "the open page notices the archive");
    let p = s.projects().unwrap();
    let web = p.iter().find(|p| p.name == "web").unwrap();
    let got: Vec<_> = web.tasks.iter().map(|t| (t.id.as_str(), t.status.as_str())).collect();
    assert_eq!(got, [("T3", "ready"), ("T2", "in-progress"), ("T1", "done")]);
    assert_eq!(web.cross.get(&("api".to_string(), "T1".to_string())), Some(&domain::Cross::Done));
}
