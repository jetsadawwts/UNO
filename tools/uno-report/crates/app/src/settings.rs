//! Apply a Settings change set: validate everything, check revs, edit in memory, then write.
use std::collections::BTreeMap;

use domain::totp::sha256_hex;
use domain::{Change, FieldError, SettingFile};

use crate::ports::{FileRef, SettingsStore, WriteError};

#[derive(Debug, PartialEq, Eq)]
pub enum ApplyResult {
    Saved(usize),
    Invalid(Vec<FieldError>),
    /// Label of the file that changed since it was read.
    Stale(String),
    /// A write failed (or was refused). Earlier files were restored unless the message says otherwise.
    Failed(String),
}

/// Apply a change set all-or-nothing.
///
/// Order: validate the whole set; check every touched file's rev against `revs` (keys are
/// `FileRef::label()`); edit each file once in memory; write each file once; log one history
/// line per change. `today` is the local time `YYYY-MM-DD HH:MM`: it is stored as the history
/// `time`, and its first 10 characters are the date of `- Confirmed by: <who>, <date>`.
pub fn apply_changes(
    store: &impl SettingsStore,
    changes: &[Change],
    revs: &BTreeMap<String, String>,
    who: &str,
    today: &str,
) -> ApplyResult {
    let (snapshot, current) = store.snapshot();
    let errors = domain::validate(changes, &snapshot);
    if !errors.is_empty() {
        return ApplyResult::Invalid(errors);
    }

    let file_of = |c: &Change| match c.file {
        SettingFile::Registry => FileRef::Registry,
        SettingFile::Preview => FileRef::Profile(c.project.clone()),
        SettingFile::Zones => FileRef::Zones(c.project.clone()),
        SettingFile::Team => FileRef::Team,
    };
    let mut touched: Vec<FileRef> = changes.iter().map(file_of).collect();
    touched.sort();
    touched.dedup();
    for f in &touched {
        let l = f.label();
        if revs.get(&l).is_none() || revs.get(&l) != current.get(&l) {
            return ApplyResult::Stale(l);
        }
    }

    let invalid = |index: usize, msg: String| {
        ApplyResult::Invalid(vec![FieldError { index, th: format!("แก้ไฟล์ไม่ได้: {msg}"), en: msg }])
    };
    let mut texts: BTreeMap<FileRef, String> = BTreeMap::new();
    for f in &touched {
        match store.read(f) {
            Some(t) => {
                texts.insert(f.clone(), t);
            }
            None => {
                let i = changes.iter().position(|c| file_of(c) == *f).unwrap_or(0);
                return invalid(i, format!("cannot read {}", f.label()));
            }
        }
    }
    let date = today.get(..10).unwrap_or(today);
    for (i, c) in changes.iter().enumerate() {
        let f = file_of(c);
        let text = &texts[&f];
        let edited = match c.file {
            SettingFile::Registry => domain::edit_registry(text, &c.project, &c.field, &c.new),
            SettingFile::Preview => domain::edit_preview(text, &c.field, &c.new).map(|t| {
                if c.field == "Data" && c.new == "fake" {
                    set_confirmed_by(&t, &format!("{who}, {date}"))
                } else {
                    t
                }
            }),
            SettingFile::Team => match c.field.as_str() {
                "local_fallback" => domain::edit_team_fallback(text, &c.new),
                "context_tokens" => domain::edit_team_context_tokens(text, &c.new),
                _ => domain::edit_team(text, &c.field, &c.new),
            },
            SettingFile::Zones => {
                let opt = |s: &str| (!s.is_empty()).then(|| s.to_string());
                domain::edit_zones(text, &c.field, opt(&c.old).as_deref(), opt(&c.new).as_deref())
            }
        };
        match edited {
            Ok(t) => {
                texts.insert(f, t);
            }
            Err(msg) => return invalid(i, msg),
        }
    }

    let originals: BTreeMap<FileRef, String> =
        touched.iter().map(|f| (f.clone(), store.read(f).unwrap_or_default())).collect();
    let mut written: Vec<(FileRef, String)> = Vec::new();
    for (f, text) in texts {
        let l = f.label();
        let failure = match store.write(&f, &revs[&l], text.clone()) {
            Ok(()) => {
                written.push((f, text));
                continue;
            }
            Err(WriteError::Stale) => ApplyResult::Stale(l),
            Err(WriteError::Refused(m)) | Err(WriteError::Io(m)) => ApplyResult::Failed(format!("{l}: {m}")),
        };
        let mut broken = Vec::new();
        for (wf, wtext) in written.iter().rev() {
            let kind = match store.write(wf, &sha256_hex(wtext.as_bytes()), originals[wf].clone()) {
                Ok(()) => "rollback",
                Err(_) => {
                    broken.push(wf.label());
                    "rollback-failed"
                }
            };
            store.log(serde_json::json!({ "time": today, "kind": kind, "file": wf.label() }));
        }
        if !broken.is_empty() {
            return ApplyResult::Failed(format!("rollback failed for {}", broken.join(", ")));
        }
        return failure;
    }

    for c in changes {
        store.log(serde_json::json!({
            "time": today,
            "kind": "change",
            "file": file_of(c).label(),
            "project": c.project,
            "field": c.field,
            "old": c.old,
            "new": c.new,
        }));
    }
    ApplyResult::Saved(changes.len())
}

/// Set `- Confirmed by: <value>` inside `## Preview`: replace the line, or add it after `- Data:`.
fn set_confirmed_by(text: &str, value: &str) -> String {
    let crlf = text.contains("\r\n");
    let mut lines: Vec<String> = text.split('\n').map(String::from).collect();
    let Some(h) = lines.iter().position(|l| l.trim_end() == "## Preview") else { return text.to_string() };
    let end = (h + 1..lines.len()).find(|&i| lines[i].starts_with("## ")).unwrap_or(lines.len());
    let new = format!("- Confirmed by: {value}{}", if crlf { "\r" } else { "" });
    match (h + 1..end).find(|&i| lines[i].starts_with("- Confirmed by:")) {
        Some(i) => lines[i] = new,
        None => {
            let at = (h + 1..end).find(|&i| lines[i].starts_with("- Data:")).map_or(end, |i| i + 1);
            lines.insert(at, new);
        }
    }
    lines.join("\n")
}

#[cfg(test)]
mod tests {
    use super::*;
    use domain::totp::sha256_hex;
    use domain::{read_preview, read_registry, read_zones, Snapshot};
    use std::cell::RefCell;

    const REG: &str = "projects:\n  - name: wiki\n    tier: internal\n    wave: 1\n    autonomy: L1\n    notes: \"\"\n";
    const PROFILE: &str = "# P\n\n## Preview\n- Run: npm run dev\n- Data: none   <!-- none | fake -->\n- Login: x\n\n## Display\n- Run: other\n";
    const ZONES: &str = "[forbidden]\n.env\n\n[review]\n**/auth/**\n";

    #[derive(Default)]
    struct Mem {
        files: RefCell<BTreeMap<String, String>>,
        writes: RefCell<Vec<String>>,
        logs: RefCell<Vec<serde_json::Value>>,
        /// Simulate a concurrent edit: bump this file's content just before the first write.
        race: RefCell<Option<String>>,
        fail: RefCell<Option<String>>,
    }

    impl Mem {
        fn new() -> Self {
            let m = Mem::default();
            m.files.borrow_mut().insert("registry".into(), REG.into());
            m.files.borrow_mut().insert("profile:wiki".into(), PROFILE.into());
            m.files.borrow_mut().insert("zones:wiki".into(), ZONES.into());
            m
        }
        fn text(&self, l: &str) -> String {
            self.files.borrow()[l].clone()
        }
        fn revs(&self) -> BTreeMap<String, String> {
            self.files.borrow().iter().map(|(k, v)| (k.clone(), sha256_hex(v.as_bytes()))).collect()
        }
    }

    impl SettingsStore for Mem {
        fn snapshot(&self) -> (Snapshot, BTreeMap<String, String>) {
            let mut s = Snapshot { registry: read_registry(&self.text("registry")), ..Default::default() };
            s.preview.insert("wiki".into(), read_preview(&self.text("profile:wiki")).unwrap());
            s.zones.insert("wiki".into(), read_zones(&self.text("zones:wiki")));
            (s, self.revs())
        }
        fn write(&self, file: &FileRef, old_rev: &str, text: String) -> Result<(), WriteError> {
            if let Some(l) = self.race.borrow_mut().take() {
                self.files.borrow_mut().insert(l, "changed\n".into());
            }
            let l = file.label();
            if self.fail.borrow().as_deref() == Some(l.as_str()) {
                return Err(WriteError::Io("disk full".into()));
            }
            if self.revs().get(&l).map(String::as_str) != Some(old_rev) {
                return Err(WriteError::Stale);
            }
            self.files.borrow_mut().insert(l.clone(), text);
            self.writes.borrow_mut().push(l);
            Ok(())
        }
        fn read(&self, file: &FileRef) -> Option<String> {
            self.files.borrow().get(&file.label()).cloned()
        }
        fn log(&self, line: serde_json::Value) {
            self.logs.borrow_mut().push(line);
        }
        fn auto_lock_minutes(&self) -> u32 {
            5
        }
        fn set_auto_lock_minutes(&self, _m: u32) -> Result<(), String> {
            Ok(())
        }
    }

    fn ch(file: SettingFile, field: &str, old: &str, new: &str, confirm: Option<&str>) -> Change {
        Change {
            file,
            project: "wiki".into(),
            field: field.into(),
            old: old.into(),
            new: new.into(),
            confirm: confirm.map(String::from),
        }
    }

    #[test]
    fn invalid_set_writes_nothing() {
        let m = Mem::new();
        let changes = vec![
            ch(SettingFile::Registry, "autonomy", "L1", "L2", None),
            ch(SettingFile::Registry, "tier", "internal", "bogus", None),
        ];
        match apply_changes(&m, &changes, &m.revs(), "JWT", "2026-12-10 09:00") {
            ApplyResult::Invalid(e) => assert_eq!(e.iter().map(|e| e.index).collect::<Vec<_>>(), vec![1]),
            r => panic!("{r:?}"),
        }
        assert!(m.writes.borrow().is_empty());
        assert!(m.logs.borrow().is_empty());
        assert_eq!(m.text("registry"), REG);
    }

    #[test]
    fn valid_set_writes_each_file_once_and_logs_each_change() {
        let m = Mem::new();
        let changes = vec![
            ch(SettingFile::Registry, "autonomy", "L1", "L2", None),
            ch(SettingFile::Registry, "wave", "1", "2", None),
            ch(SettingFile::Preview, "Run", "npm run dev", "npm start", None),
            ch(SettingFile::Zones, "forbidden", "", "secrets/**", None),
        ];
        let r = apply_changes(&m, &changes, &m.revs(), "JWT", "2026-12-10 09:00");
        assert_eq!(r, ApplyResult::Saved(4));
        let mut w = m.writes.borrow().clone();
        w.sort();
        assert_eq!(w, vec!["profile:wiki", "registry", "zones:wiki"]);
        assert!(m.text("registry").contains("autonomy: L2") && m.text("registry").contains("wave: 2"));
        assert!(m.text("profile:wiki").contains("- Run: npm start\n"));
        assert!(m.text("zones:wiki").contains("secrets/**"));
        let logs = m.logs.borrow();
        assert_eq!(logs.len(), 4);
        assert_eq!(logs[0]["kind"], "change");
        assert_eq!(logs[0]["file"], "registry");
        assert_eq!(logs[0]["project"], "wiki");
        assert_eq!(logs[0]["field"], "autonomy");
        assert_eq!(logs[0]["old"], "L1");
        assert_eq!(logs[0]["new"], "L2");
        assert_eq!(logs[0]["time"], "2026-12-10 09:00");
    }

    #[test]
    fn stale_rev_is_reported_and_nothing_written() {
        let m = Mem::new();
        let mut revs = m.revs();
        revs.insert("profile:wiki".into(), "deadbeef".into());
        let changes = vec![
            ch(SettingFile::Registry, "wave", "1", "2", None),
            ch(SettingFile::Preview, "Run", "npm run dev", "npm start", None),
        ];
        let r = apply_changes(&m, &changes, &revs, "JWT", "2026-12-10 09:00");
        assert_eq!(r, ApplyResult::Stale("profile:wiki".into()));
        assert!(m.writes.borrow().is_empty());
        assert!(m.logs.borrow().is_empty());
        // a file that changes between the check and the write is stale too
        *m.race.borrow_mut() = Some("registry".into());
        let r = apply_changes(&m, &changes[..1], &m.revs(), "JWT", "2026-12-10 09:00");
        assert_eq!(r, ApplyResult::Stale("registry".into()));
        assert!(m.logs.borrow().is_empty());
    }

    #[test]
    fn fake_data_adds_confirmed_by_line() {
        let m = Mem::new();
        let changes = vec![ch(SettingFile::Preview, "Data", "none", "fake", Some("wiki"))];
        let r = apply_changes(&m, &changes, &m.revs(), "JWT", "2026-12-10 09:00");
        assert_eq!(r, ApplyResult::Saved(1));
        let t = m.text("profile:wiki");
        assert!(t.contains("- Data: fake   <!-- none | fake -->\n- Confirmed by: JWT, 2026-12-10\n- Login: x\n"), "{t}");
        // a second confirmation updates the line instead of adding another
        let again = vec![
            ch(SettingFile::Preview, "Data", "fake", "none", None),
            ch(SettingFile::Preview, "Data", "none", "fake", Some("wiki")),
        ];
        let r = apply_changes(&m, &again, &m.revs(), "Ann", "2026-12-11 10:00");
        assert_eq!(r, ApplyResult::Saved(2));
        let t = m.text("profile:wiki");
        assert_eq!(t.matches("Confirmed by").count(), 1, "{t}");
        assert!(t.contains("- Confirmed by: Ann, 2026-12-11\n"));
        assert!(!t.contains("JWT"));
    }

    #[test]
    fn failed_second_write_restores_the_first_file() {
        let m = Mem::new();
        *m.fail.borrow_mut() = Some("profile:wiki".into());
        let changes = vec![
            ch(SettingFile::Registry, "wave", "1", "2", None),
            ch(SettingFile::Preview, "Run", "npm run dev", "npm start", None),
        ];
        let r = apply_changes(&m, &changes, &m.revs(), "JWT", "2026-12-10 09:00");
        assert!(matches!(r, ApplyResult::Failed(_)), "{r:?}");
        assert_eq!(m.text("registry"), REG);
        assert_eq!(m.text("profile:wiki"), PROFILE);
        let logs = m.logs.borrow();
        assert_eq!(logs.len(), 1);
        assert_eq!(logs[0]["kind"], "rollback");
        assert_eq!(logs[0]["file"], "registry");
    }
}
