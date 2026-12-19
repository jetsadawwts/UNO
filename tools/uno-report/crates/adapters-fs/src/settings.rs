//! Real-filesystem `SettingsStore`: the fixed set of files the Settings page may read and write.
//! Writes re-read the file, compare its sha256 with the caller's rev, keep the old text in
//! `<file>.bak`, and replace the file by renaming a temp file from the same folder. No write
//! follows a link: a target that is itself a link is refused, and temp files get an unpredictable
//! name, `O_CREAT|O_EXCL|O_NOFOLLOW` and the source file's mode.
use app::ports::{FileRef, SettingsStore, WriteError};
use domain::totp::sha256_hex;
use std::collections::BTreeMap;
use std::fs;
use std::io::Write;
use std::os::unix::fs::{OpenOptionsExt, PermissionsExt};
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
    /// leads outside the allowed folder. A symlink that stays inside is resolved to its target
    /// for reading; `write` refuses it.
    fn path_of(&self, file: &FileRef) -> Result<PathBuf, WriteError> {
        let (root, path) = self.raw_path(file)?;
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

    /// The allowed folder and the file's own path, links not resolved.
    fn raw_path(&self, file: &FileRef) -> Result<(PathBuf, PathBuf), WriteError> {
        let (root, path) = match file {
            FileRef::Registry => {
                let dir = self.uno.join("registry");
                (dir.clone(), dir.join("projects.yaml"))
            }
            FileRef::Team => (self.data.clone(), self.data.join("team-models.json")),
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
        Ok((root, path))
    }

    /// The file's bytes. A missing `team-models.json` is the normal starting state, not an error:
    /// it reads as empty bytes, so its rev is the sha256 of nothing and the first pin can create it.
    fn bytes(&self, file: &FileRef) -> Option<Vec<u8>> {
        match fs::read(self.path_of(file).ok()?) {
            Ok(b) => Some(b),
            Err(e) if e.kind() == std::io::ErrorKind::NotFound && *file == FileRef::Team => Some(Vec::new()),
            Err(_) => None,
        }
    }

    /// The launcher's `local-ai-state.json`, read-only and local: a plain file (never a link) of at most
    /// 256 KB. Nothing else about Local AI is read here, and nothing is sent anywhere.
    fn local_ai_state(&self) -> Option<domain::LocalAiState> {
        let path = self.data.join("local-ai-state.json");
        fs::symlink_metadata(&path).ok().filter(|m| m.file_type().is_file() && m.len() <= 256 * 1024)?;
        domain::read_local_ai(&fs::read_to_string(&path).ok()?)
    }

    fn settings_json(&self) -> PathBuf {
        self.data.join("settings.json")
    }
}

fn is_link(path: &Path) -> bool {
    fs::symlink_metadata(path).is_ok_and(|m| m.file_type().is_symlink())
}

fn random_hex() -> std::io::Result<String> {
    let mut b = [0u8; 12];
    getrandom::getrandom(&mut b).map_err(|e| std::io::Error::other(format!("no random source: {e}")))?;
    Ok(b.iter().map(|x| format!("{x:02x}")).collect())
}

/// The mode of the file at `path` (not followed through a link), or `default` when it is missing.
fn mode_or(path: &Path, default: u32) -> u32 {
    fs::symlink_metadata(path).ok().filter(|m| m.file_type().is_file()).map_or(default, |m| m.permissions().mode() & 0o7777)
}

/// Write `bytes` to a new temp file in `path`'s folder (unpredictable name, created with
/// `O_EXCL|O_NOFOLLOW`, then given `mode` exactly), then rename it over `path`. The rename
/// replaces `path` itself: if `path` is a link, the link is replaced, its target is untouched.
fn replace_file(path: &Path, bytes: &[u8], mode: u32) -> std::io::Result<()> {
    let name = path.file_name().unwrap_or_default().to_string_lossy().to_string();
    let tmp = path.with_file_name(format!(".{name}.{}.tmp", random_hex()?));
    let mut f = fs::OpenOptions::new().write(true).create_new(true).mode(mode).custom_flags(libc::O_NOFOLLOW).open(&tmp)?;
    let result = (|| {
        f.write_all(bytes)?;
        // the umask may have narrowed the mode at creation
        f.set_permissions(fs::Permissions::from_mode(mode))?;
        f.sync_all()?;
        fs::rename(&tmp, path)
    })();
    if result.is_err() {
        let _ = fs::remove_file(&tmp);
    }
    result
}

fn refuse_link(path: &Path) -> Result<(), WriteError> {
    if is_link(path) {
        return Err(WriteError::Refused(format!("{} is a link; uno-report does not write through links", path.display())));
    }
    Ok(())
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
        snap.team_fallback = domain::read_team("").1;
        snap.team_context_tokens = domain::read_team_context_tokens("");
        if let Some(b) = self.bytes(&FileRef::Team) {
            note(&FileRef::Team, &b);
            let text = String::from_utf8_lossy(&b);
            if !text.trim().is_empty() {
                (snap.team, snap.team_fallback, snap.team_error) = domain::read_team(&text);
                snap.team_context_tokens = domain::read_team_context_tokens(&text);
                snap.team_newer = domain::team_is_newer(&text);
            }
        }
        snap.local_ai = self.local_ai_state();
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
        refuse_link(&self.raw_path(file)?.1)?;
        let path = self.path_of(file)?;
        refuse_link(&path)?;
        let io = |e: std::io::Error| WriteError::Io(format!("{}: {e}", path.display()));
        let current = match fs::read(&path) {
            Ok(b) => b,
            Err(e) if e.kind() == std::io::ErrorKind::NotFound && *file == FileRef::Team => {
                // First pin: the rev of "no file" is the sha256 of empty bytes (see `bytes`). Nothing to
                // back up; the new file is private (0600).
                if sha256_hex(&[]) != old_rev {
                    return Err(WriteError::Stale);
                }
                fs::create_dir_all(&self.data).map_err(io)?;
                return replace_file(&path, text.as_bytes(), 0o600).map_err(io);
            }
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Err(WriteError::Stale),
            Err(e) => return Err(WriteError::Io(e.to_string())),
        };
        if sha256_hex(&current) != old_rev {
            return Err(WriteError::Stale);
        }
        let name = path.file_name().unwrap_or_default().to_string_lossy().to_string();
        let bak = path.with_file_name(format!("{name}.bak"));
        let mode = mode_or(&path, 0o644);
        replace_file(&bak, &current, mode).map_err(|e| WriteError::Io(format!("{}: {e}", bak.display())))?;
        replace_file(&path, text.as_bytes(), mode).map_err(io)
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
        if is_link(&path) {
            return Err(format!("{} is a link; uno-report does not write through links", path.display()));
        }
        let mut obj = fs::read_to_string(&path)
            .ok()
            .and_then(|t| serde_json::from_str::<serde_json::Map<String, serde_json::Value>>(&t).ok())
            .unwrap_or_default();
        obj.insert("auto_lock_minutes".into(), m.into());
        fs::create_dir_all(&self.data).map_err(|e| e.to_string())?;
        replace_file(&path, serde_json::Value::Object(obj).to_string().as_bytes(), mode_or(&path, 0o600)).map_err(|e| e.to_string())
    }
}

#[cfg(test)]
#[path = "settings_tests.rs"]
mod tests;
