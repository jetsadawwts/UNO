//! Real-filesystem `SettingsStore`: the fixed set of files the Settings page may read and write.
//! Writes re-read the file, compare its sha256 with the caller's rev, keep the old text in
//! `<file>.bak`, and replace the file by renaming a temp file from the same folder.
use app::ports::{FileRef, SettingsStore, WriteError};
use domain::totp::sha256_hex;
use std::collections::BTreeMap;
use std::fs;
use std::io::Write;
use std::path::{Path, PathBuf};

const LOCK_CHOICES: [u32; 3] = [5, 10, 30];
const LOCK_DEFAULT: u32 = 10;

pub struct FsSettings {
    /// `--data`: one folder per project, plus `settings.json` and `settings-history.log`.
    pub data: PathBuf,
    /// `--uno`: holds `registry/projects.yaml`.
    pub uno: PathBuf,
}

fn name_ok(n: &str) -> bool {
    !(n.is_empty() || n == "." || n == ".." || n.contains(['/', '\\']) || n.starts_with(['.', '_']))
}

fn inside(path: &Path, root: &Path) -> bool {
    match (path.canonicalize(), root.canonicalize()) {
        (Ok(p), Ok(r)) => p.starts_with(r),
        _ => false,
    }
}

impl FsSettings {
    /// Where the file lives, or why it may not be touched. Never resolves through a symlink that
    /// leads outside the allowed folder. A symlink that stays inside is resolved to its target.
    fn path_of(&self, file: &FileRef) -> Result<PathBuf, WriteError> {
        let (root, path) = match file {
            FileRef::Registry => {
                let dir = self.uno.join("registry");
                (dir.clone(), dir.join("projects.yaml"))
            }
            FileRef::Profile(n) | FileRef::Zones(n) => {
                if !name_ok(n) {
                    return Err(WriteError::Refused(format!("'{n}' is not a project name")));
                }
                let dir = self.data.join(n);
                if dir.exists() && !inside(&dir, &self.data) {
                    return Err(WriteError::Refused(format!("project folder '{n}' leads outside the data folder")));
                }
                let leaf = if matches!(file, FileRef::Profile(_)) { "project-profile.md" } else { "zones" };
                (self.data.clone(), dir.join(leaf))
            }
        };
        match fs::symlink_metadata(&path) {
            Ok(m) if m.file_type().is_symlink() => {
                if !inside(&path, &root) {
                    return Err(WriteError::Refused(format!("{} is a link that leads outside {}", path.display(), root.display())));
                }
                path.canonicalize().map_err(|e| WriteError::Io(e.to_string()))
            }
            _ => Ok(path),
        }
    }

    fn bytes(&self, file: &FileRef) -> Option<Vec<u8>> {
        fs::read(self.path_of(file).ok()?).ok()
    }

    fn settings_json(&self) -> PathBuf {
        self.data.join("settings.json")
    }
}

/// Temp file in the same folder, then rename. The new file keeps the old file's mode.
fn replace_file(path: &Path, bytes: &[u8]) -> std::io::Result<()> {
    let name = path.file_name().unwrap_or_default().to_string_lossy().to_string();
    let tmp = path.with_file_name(format!(".{name}.{}.tmp", std::process::id()));
    let result = (|| {
        let mut f = fs::File::create(&tmp)?;
        f.write_all(bytes)?;
        f.sync_all()?;
        if let Ok(m) = fs::metadata(path) {
            fs::set_permissions(&tmp, m.permissions())?;
        }
        fs::rename(&tmp, path)
    })();
    if result.is_err() {
        let _ = fs::remove_file(&tmp);
    }
    result
}

impl SettingsStore for FsSettings {
    fn snapshot(&self) -> (domain::Snapshot, BTreeMap<String, String>) {
        let mut snap = domain::Snapshot::default();
        let mut revs = BTreeMap::new();
        let mut note = |file: &FileRef, text: &[u8]| {
            revs.insert(file.label(), sha256_hex(text));
        };
        if let Some(b) = self.bytes(&FileRef::Registry) {
            note(&FileRef::Registry, &b);
            snap.registry = domain::read_registry(&String::from_utf8_lossy(&b));
        }
        let mut names: Vec<String> = fs::read_dir(&self.data)
            .map(|d| d.flatten().filter(|e| e.path().is_dir()).map(|e| e.file_name().to_string_lossy().to_string()).collect())
            .unwrap_or_default();
        names.sort();
        for n in names.into_iter().filter(|n| name_ok(n)) {
            let (p, z) = (FileRef::Profile(n.clone()), FileRef::Zones(n.clone()));
            if let Some(b) = self.bytes(&p) {
                note(&p, &b);
                if let Some(map) = domain::read_preview(&String::from_utf8_lossy(&b)) {
                    snap.preview.insert(n.clone(), map);
                }
            }
            if let Some(b) = self.bytes(&z) {
                note(&z, &b);
                snap.zones.insert(n.clone(), domain::read_zones(&String::from_utf8_lossy(&b)));
            }
        }
        (snap, revs)
    }

    fn write(&self, file: &FileRef, old_rev: &str, text: String) -> Result<(), WriteError> {
        let path = self.path_of(file)?;
        let current = match fs::read(&path) {
            Ok(b) => b,
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Err(WriteError::Stale),
            Err(e) => return Err(WriteError::Io(e.to_string())),
        };
        if sha256_hex(&current) != old_rev {
            return Err(WriteError::Stale);
        }
        let io = |e: std::io::Error| WriteError::Io(format!("{}: {e}", path.display()));
        let name = path.file_name().unwrap_or_default().to_string_lossy().to_string();
        let bak = path.with_file_name(format!("{name}.bak"));
        replace_file(&bak, &current).map_err(|e| WriteError::Io(format!("{}: {e}", bak.display())))?;
        replace_file(&path, text.as_bytes()).map_err(io)
    }

    fn read(&self, file: &FileRef) -> Option<String> {
        self.bytes(file).map(|b| String::from_utf8_lossy(&b).into_owned())
    }

    fn log(&self, line: serde_json::Value) {
        let _ = fs::create_dir_all(&self.data);
        let mut opts = fs::OpenOptions::new();
        opts.create(true).append(true);
        #[cfg(unix)]
        std::os::unix::fs::OpenOptionsExt::mode(&mut opts, 0o600);
        if let Ok(mut f) = opts.open(self.data.join("settings-history.log")) {
            let _ = f.write_all(format!("{line}\n").as_bytes());
        }
    }

    fn history(&self, n: usize) -> Vec<serde_json::Value> {
        let text = fs::read_to_string(self.data.join("settings-history.log")).unwrap_or_default();
        text.lines().rev().filter_map(|l| serde_json::from_str::<serde_json::Value>(l).ok()).take(n).collect()
    }

    fn auto_lock_minutes(&self) -> u32 {
        fs::read_to_string(self.settings_json())
            .ok()
            .and_then(|t| serde_json::from_str::<serde_json::Value>(&t).ok())
            .and_then(|v| v["auto_lock_minutes"].as_u64())
            .map(|m| m as u32)
            .filter(|m| LOCK_CHOICES.contains(m))
            .unwrap_or(LOCK_DEFAULT)
    }

    fn set_auto_lock_minutes(&self, m: u32) -> Result<(), String> {
        if !LOCK_CHOICES.contains(&m) {
            return Err(format!("auto-lock must be one of 5, 10 or 30 minutes, not {m}"));
        }
        let path = self.settings_json();
        let mut obj = fs::read_to_string(&path)
            .ok()
            .and_then(|t| serde_json::from_str::<serde_json::Map<String, serde_json::Value>>(&t).ok())
            .unwrap_or_default();
        obj.insert("auto_lock_minutes".into(), m.into());
        fs::create_dir_all(&self.data).map_err(|e| e.to_string())?;
        replace_file(&path, serde_json::Value::Object(obj).to_string().as_bytes()).map_err(|e| e.to_string())
    }
}

#[cfg(test)]
#[path = "settings_tests.rs"]
mod tests;
