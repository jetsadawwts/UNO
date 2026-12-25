use std::collections::BTreeMap;
use std::fs;
use std::path::{Path, PathBuf};

use app::ports::{ManualSource, ManualText, ProjectFiles, ProjectStore};
use domain::{Cross, DONE};

use crate::{parse_audit, parse_tasks};

/// Closed tasks that `archive_tasks.py` moved out of `tasks.md` (v0.5.64). A task in both files counts once, as in `tasks.md`.
const ARCHIVE: &str = "tasks-archive.md";

/// `~/UNO/data`: one folder per project.
pub struct FsStore {
    pub root: PathBuf,
    /// `<uno>/registry/projects.yaml`, for each project's `linked:` (v0.5.54). None or unreadable = no links.
    pub registry: Option<PathBuf>,
}

impl FsStore {
    fn dirs(&self) -> std::io::Result<Vec<PathBuf>> {
        let mut dirs: Vec<PathBuf> = fs::read_dir(&self.root)?.flatten().map(|e| e.path()).filter(|p| p.is_dir()).collect();
        dirs.sort();
        Ok(dirs)
    }
}

impl ProjectStore for FsStore {
    fn projects(&self) -> Result<Vec<ProjectFiles>, String> {
        let dirs = self.dirs().map_err(|e| format!("cannot read {}: {e}", self.root.display()))?;
        let mut out = Vec::new();
        for dir in dirs {
            let name = dir.file_name().unwrap_or_default().to_string_lossy().to_string();
            if name.starts_with('_') || name.starts_with('.') {
                continue;
            }
            let (audit, tasks) = (dir.join("audit.log"), dir.join("tasks.md"));
            if !audit.exists() && !tasks.exists() {
                continue;
            }
            let read = |p: &Path| fs::read_to_string(p).unwrap_or_default();
            let mut records = parse_audit(&read(&audit));
            // One small file per session from trace_heartbeat.py.
            for beat in beat_files(&dir) {
                records.extend(parse_audit(&read(&beat)).into_iter().filter(|r| r.action == "heartbeat"));
            }
            // Work trail of subagents from trace_heartbeat.py, for the Office tab.
            records.extend(parse_audit(&read(&dir.join("office.log"))).into_iter().filter(|r| r.action == "office"));
            // Token counts per stop from trace_tokens.py (numbers only).
            records.extend(parse_audit(&read(&dir.join("tokens.log"))).into_iter().filter(|r| r.action == "tokens"));
            // Latest server checks written by `uno-report --serve`.
            records.extend(parse_audit(&read(&dir.join(crate::CHECKS_FILE))).into_iter().filter(|r| r.action == "server-check"));
            // Ledgers of UNO's tasks (v0.5.39): deliverables and their status.
            let deliverables = crate::ledger_files(&dir).into_iter()
                .flat_map(|(task, f)| crate::parse_ledger(&read(&f), &task))
                .collect();
            out.push(ProjectFiles { name, audit: records, tasks: parse_tasks(&(read(&tasks) + "\n" + &read(&dir.join(ARCHIVE)))), deliverables, cross: Default::default(), linked: Vec::new(), tests: crate::test_results(&dir) });
        }
        resolve_cross(&mut out);
        resolve_links(&mut out, self.registry.as_deref());
        Ok(out)
    }

    fn stamp(&self) -> String {
        // The owner's team pins sit in the data folder itself, not in a project folder.
        let mut sig = file_stamp(&self.root.join("team-models.json"));
        sig += &self.registry.as_deref().map(file_stamp).unwrap_or_default();
        for d in self.dirs().unwrap_or_default() {
            sig += &file_stamp(&d.join("audit.log"));
            sig += &file_stamp(&d.join("tasks.md"));
            sig += &file_stamp(&d.join(ARCHIVE));
            sig += &file_stamp(&d.join("office.log"));
            sig += &file_stamp(&d.join("tokens.log"));
            sig += &file_stamp(&d.join(crate::CHECKS_FILE));
            for beat in beat_files(&d) {
                sig += &file_stamp(&beat);
            }
            for (_, ledger) in crate::ledger_files(&d) {
                sig += &file_stamp(&ledger);
            }
            for f in crate::test_files(&d) {
                sig += &file_stamp(&f);
            }
        }
        sig
    }

    fn shot(&self, project: &str, task: &str, name: &str) -> Option<Vec<u8>> {
        crate::read_shot(&self.root, project, task, name)
    }
}

/// Fill `cross` of every project from the other projects' `tasks.md` (v0.5.54): `done`/`merged` is done, any other status
/// is open, a project or task that is not here is left out (the queue reads that as missing).
fn resolve_cross(files: &mut [ProjectFiles]) {
    let status: BTreeMap<(String, String), Cross> = files.iter()
        .flat_map(|f| f.tasks.iter().map(move |t| ((f.name.clone(), t.id.clone()), if DONE.contains(&t.status.as_str()) { Cross::Done } else { Cross::Open })))
        .collect();
    for f in files.iter_mut() {
        for key in f.tasks.iter().flat_map(|t| t.cross_deps.iter()) {
            if let Some(s) = status.get(key) {
                f.cross.insert(key.clone(), *s);
            }
        }
    }
}

/// Fill `linked` from the registry (v0.5.54). A missing or unreadable registry is no links.
fn resolve_links(files: &mut [ProjectFiles], registry: Option<&Path>) {
    let Some(text) = registry.and_then(|r| fs::read_to_string(r).ok()) else { return };
    for e in domain::read_registry(&text) {
        if let Some(f) = files.iter_mut().find(|f| f.name == e.name) {
            f.linked = e.linked;
        }
    }
}

/// `heartbeat/*.json` in one project folder, sorted by path.
fn beat_files(project: &Path) -> Vec<PathBuf> {
    let Ok(entries) = fs::read_dir(project.join("heartbeat")) else { return Vec::new() };
    let mut files: Vec<PathBuf> = entries.flatten().map(|e| e.path()).filter(|p| p.extension().is_some_and(|x| x == "json")).collect();
    files.sort();
    files
}

/// `manual.md` (English) and `manual.th.md` next to it (Thai).
pub struct FsManual {
    pub en_path: PathBuf,
}

impl ManualSource for FsManual {
    fn manual(&self) -> ManualText {
        ManualText {
            en: fs::read_to_string(&self.en_path).ok(),
            th: fs::read_to_string(self.en_path.with_file_name("manual.th.md")).ok(),
            location: self.en_path.display().to_string(),
        }
    }
}

/// Fingerprint of both manuals, for the live page's change check.
pub fn manual_stamp(en_path: &Path) -> String {
    file_stamp(en_path) + &file_stamp(&en_path.with_file_name("manual.th.md"))
}

fn file_stamp(p: &Path) -> String {
    fs::metadata(p).ok().map(|m| format!("{}:{:?};", m.len(), m.modified().ok())).unwrap_or_default()
}

#[cfg(test)]
mod tests {
    use super::*;

    fn root(tag: &str) -> PathBuf {
        let r = std::env::temp_dir().join(format!("uno-store-{tag}-{}", std::process::id()));
        let _ = fs::remove_dir_all(&r);
        fs::create_dir_all(r.join("p/heartbeat")).unwrap();
        fs::write(r.join("p/audit.log"), "{\"time\":\"2026-01-02T03:00:00+00:00\",\"session\":\"a\",\"action\":\"session-start\"}\n").unwrap();
        r
    }
    const BEAT: &str = "{\"time\":\"2026-01-02T03:50:00+00:00\",\"session\":\"b\",\"action\":\"heartbeat\",\"tool\":\"Read\",\"name\":\"\"}";

    #[test]
    fn heartbeat_files_are_read_with_the_audit_records() {
        let r = root("read");
        fs::write(r.join("p/heartbeat/b.json"), BEAT).unwrap();
        fs::write(r.join("p/heartbeat/b.tmp"), BEAT).unwrap();
        fs::write(r.join("p/heartbeat/broken.json"), "{").unwrap();
        fs::write(r.join("p/heartbeat/other.json"), "{\"action\":\"blocked\",\"time\":\"t\"}").unwrap();
        let files = FsStore { root: r.clone(), registry: None }.projects().unwrap();
        let actions: Vec<_> = files[0].audit.iter().map(|a| a.action.as_str()).collect();
        assert_eq!(actions, ["session-start", "heartbeat"]);
        assert_eq!(crate::sessions_at(&r, domain::parse_time("2026-01-02T04:00:00+00:00").unwrap()).get("p"), Some(&1));
        let _ = fs::remove_dir_all(&r);
    }

    #[test]
    fn ledgers_are_read_and_change_the_stamp() {
        let r = root("ledger");
        let store = FsStore { root: r.clone(), registry: None };
        let before = store.stamp();
        fs::create_dir_all(r.join("p/tasks/T4")).unwrap();
        fs::write(r.join("p/tasks/T4/ledger.json"),
                  r#"{"items":[{"id":"L1","rule":"theta-docs","status":"incomplete","reason":"login-needed"}]}"#).unwrap();
        assert_ne!(store.stamp(), before, "a new ledger changes the signature");
        let files = store.projects().unwrap();
        assert_eq!(files[0].deliverables.len(), 1);
        assert_eq!((files[0].deliverables[0].task.as_str(), files[0].deliverables[0].reason.as_str()), ("T4", "login-needed"));
        let _ = fs::remove_dir_all(&r);
    }

    #[test]
    fn stamp_changes_with_each_test_file() {
        let r = root("tests");
        let store = FsStore { root: r.clone(), registry: None };
        fs::create_dir_all(r.join("p/evidence/T4")).unwrap();
        fs::create_dir_all(r.join("p/plans")).unwrap();
        let mut last = store.stamp();
        for f in ["evidence/T4/screen.json", "evidence/T4/delta-verify.md", "evidence/T4/hand-checks.md", "plans/T4.md"] {
            fs::write(r.join("p").join(f), "x").unwrap();
            assert_ne!(store.stamp(), last, "{f}");
            last = store.stamp();
        }
        assert_eq!(store.projects().unwrap()[0].tests[0].task, "T4");
        let _ = fs::remove_dir_all(&r);
    }

    #[test]
    fn stamp_changes_with_a_heartbeat() {
        let r = root("stamp");
        let store = FsStore { root: r.clone(), registry: None };
        let before = store.stamp();
        fs::write(r.join("p/heartbeat/b.json"), BEAT).unwrap();
        assert_ne!(before, store.stamp());
        let _ = fs::remove_dir_all(&r);
    }
}
