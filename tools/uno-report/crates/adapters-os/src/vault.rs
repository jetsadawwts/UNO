//! Secret vault: the TOTP secret and recovery-code hashes, kept where agents cannot simply read them.
//! The folder is fixed: `<home>/UNO/data/.auth`, where home comes from the passwd entry of the
//! user running uno-report (never `$HOME`, never `--data`), so nobody can point uno-report at a
//! vault they planted.
use std::fs;
use std::io::Write;
use std::os::unix::fs::{OpenOptionsExt, PermissionsExt};
use std::path::{Path, PathBuf};

use app::ports::AuthVault;

/// macOS: the secret and the recovery hashes live in the Keychain (service `uno-report`, accounts
/// `totp` and `recovery`). Elsewhere: files in the vault folder (`totp`, `recovery`). The pause
/// state (`state.json`) is always a file in the vault folder.
pub struct OsVault {
    dir: PathBuf,
    /// Keychain backend (production on macOS only).
    keychain: bool,
}

/// `<home>/UNO/data/.auth`.
pub fn vault_dir(home: &Path) -> PathBuf {
    home.join("UNO").join("data").join(".auth")
}

/// The home folder of the user running this process, from the passwd database (`$HOME` is ignored).
pub fn passwd_home() -> Option<PathBuf> {
    use std::ffi::{CStr, OsStr};
    use std::os::unix::ffi::OsStrExt;
    let mut buf = vec![0 as libc::c_char; 16 * 1024];
    // SAFETY: getpwuid_r fills `pw` with pointers into `buf`, which outlives every use below.
    let mut pw: libc::passwd = unsafe { std::mem::zeroed() };
    let mut out: *mut libc::passwd = std::ptr::null_mut();
    let rc = unsafe { libc::getpwuid_r(libc::getuid(), &mut pw, buf.as_mut_ptr(), buf.len(), &mut out) };
    if rc != 0 || out.is_null() || pw.pw_dir.is_null() {
        return None;
    }
    let dir = unsafe { CStr::from_ptr(pw.pw_dir) };
    let p = PathBuf::from(OsStr::from_bytes(dir.to_bytes()));
    p.is_absolute().then_some(p)
}

impl OsVault {
    /// The owner's vault: `<passwd home>/UNO/data/.auth`, Keychain on macOS.
    pub fn owner() -> Result<OsVault, String> {
        let home = passwd_home().ok_or("cannot find your home folder in the user database")?;
        Ok(OsVault { dir: vault_dir(&home), keychain: cfg!(target_os = "macos") })
    }

    /// A file-backed vault in `dir`. Tests only: production always uses `owner()`.
    pub fn at(dir: PathBuf) -> OsVault {
        OsVault { dir, keychain: false }
    }

    /// The vault folder.
    pub fn dir(&self) -> &Path {
        &self.dir
    }

    /// The shared pause state (failures, pause, newest TOTP step), see `FileAuthState`.
    pub fn state_path(&self) -> PathBuf {
        self.dir.join("state.json")
    }

    /// Write `bytes` to `<dir>/<name>` with mode 0600 (dir 0700), atomically.
    fn write_private(&self, name: &str, bytes: &[u8]) -> Result<(), String> {
        let dir = &self.dir;
        private_dir(dir)?;
        let tmp = dir.join(format!(".{name}.tmp"));
        let _ = fs::remove_file(&tmp);
        let mut f = fs::OpenOptions::new().write(true).create_new(true).mode(0o600).custom_flags(libc::O_NOFOLLOW).open(&tmp)
            .map_err(|e| format!("cannot write {}: {e}", tmp.display()))?;
        let done = f.write_all(bytes).and_then(|_| f.sync_all()).map_err(|e| format!("cannot write {}: {e}", tmp.display()))
            .and_then(|_| fs::rename(&tmp, dir.join(name)).map_err(|e| format!("cannot write {}: {e}", dir.join(name).display())));
        if done.is_err() {
            // never leave the secret or the hashes in a stray temp file
            let _ = fs::remove_file(&tmp);
        }
        done
    }

    /// Store the TOTP secret (Keychain on macOS, else `<dir>/totp`).
    pub fn store_secret(&self, s: &[u8]) -> Result<(), String> {
        #[cfg(target_os = "macos")]
        if self.keychain {
            return keychain::set(keychain::TOTP, &domain::totp::base32(s));
        }
        self.write_private("totp", domain::totp::base32(s).as_bytes())
    }

    /// Where the secret lives, for messages: the Keychain or the file path.
    pub fn secret_location(&self) -> String {
        if self.keychain {
            return "the macOS Keychain (uno-report / totp)".into();
        }
        self.dir.join("totp").display().to_string()
    }

    /// Where the recovery hashes live, for messages.
    pub fn recovery_location(&self) -> String {
        if self.keychain {
            return "the macOS Keychain (uno-report / recovery)".into();
        }
        self.dir.join("recovery").display().to_string()
    }

    /// True when the secret is a plain file (less protected than the Keychain).
    pub fn is_file_backend(&self) -> bool {
        !self.keychain
    }

    /// Replace the recovery hashes (one per line).
    pub fn store_recovery(&self, hashes: &[String]) -> Result<(), String> {
        #[cfg(target_os = "macos")]
        if self.keychain {
            return keychain::set(keychain::RECOVERY, &encode_recovery(hashes));
        }
        let mut text = hashes.join("\n");
        if !text.is_empty() {
            text.push('\n');
        }
        self.write_private("recovery", text.as_bytes())
    }

    /// Remove everything a pairing leaves (secret, recovery hashes, state). Only for a first
    /// pairing that failed half-way; errors are ignored (the parts may not exist).
    pub fn forget_pairing(&self) {
        #[cfg(target_os = "macos")]
        if self.keychain {
            keychain::delete(keychain::TOTP);
            keychain::delete(keychain::RECOVERY);
        }
        for name in ["totp", "recovery", "state.json", ".totp.tmp", ".recovery.tmp"] {
            let _ = fs::remove_file(self.dir.join(name));
        }
    }

    /// True when something of an earlier pairing is still here (recovery hashes or the pause
    /// state), whether or not the secret itself is.
    pub fn has_pairing_marker(&self) -> bool {
        !self.recovery_hashes().is_empty() || fs::symlink_metadata(self.state_path()).is_ok()
    }
}

/// Create `dir` (and parents) and make it 0700.
pub(crate) fn private_dir(dir: &Path) -> Result<(), String> {
    fs::create_dir_all(dir).map_err(|e| format!("cannot create {}: {e}", dir.display()))?;
    fs::set_permissions(dir, fs::Permissions::from_mode(0o700)).map_err(|e| format!("cannot protect {}: {e}", dir.display()))
}

/// True when `data` and `uno` are the owner's default folders, `<home>/UNO/data` and
/// `<home>/UNO/uno`, compared after resolving links and `..`. Only then may the Settings page
/// write: a server started on other folders shows the settings read-only.
pub fn settings_writable(home: &Path, data: &Path, uno: &Path) -> bool {
    let same = |a: &Path, b: &Path| matches!((a.canonicalize(), b.canonicalize()), (Ok(x), Ok(y)) if x == y);
    same(data, &home.join("UNO").join("data")) && same(uno, &home.join("UNO").join("uno"))
}

impl AuthVault for OsVault {
    fn secret(&self) -> Option<Vec<u8>> {
        #[cfg(target_os = "macos")]
        if self.keychain {
            return keychain::get(keychain::TOTP).and_then(|t| unbase32(&t));
        }
        unbase32(fs::read_to_string(self.dir.join("totp")).ok()?.trim())
    }

    fn recovery_hashes(&self) -> Vec<String> {
        #[cfg(target_os = "macos")]
        if self.keychain {
            return keychain::get(keychain::RECOVERY).map(|t| decode_recovery(&t)).unwrap_or_default();
        }
        fs::read_to_string(self.dir.join("recovery")).map(|t| decode_recovery(&t)).unwrap_or_default()
    }

    fn burn_recovery(&self, hash: &str) -> Result<(), String> {
        let mut all = self.recovery_hashes();
        let before = all.len();
        all.retain(|h| h != hash);
        if all.len() == before {
            return Err("not found".into());
        }
        self.store_recovery(&all)
    }
}

/// Keychain text for the recovery hashes: newline-joined, or `-` for none (an empty Keychain
/// password may be refused).
#[cfg_attr(not(target_os = "macos"), allow(dead_code))] // used by the macOS Keychain backend and tests
pub(crate) fn encode_recovery(hashes: &[String]) -> String {
    if hashes.is_empty() { "-".into() } else { hashes.join("\n") }
}

/// Recovery hashes from stored text; blank lines and the `-` sentinel are not hashes.
pub(crate) fn decode_recovery(t: &str) -> Vec<String> {
    t.lines().map(str::trim).filter(|l| !l.is_empty() && *l != "-").map(String::from).collect()
}

/// RFC 4648 base32 text (no padding needed) → bytes.
fn unbase32(t: &str) -> Option<Vec<u8>> {
    let (mut acc, mut bits, mut out) = (0u32, 0u32, Vec::new());
    for c in t.trim_end_matches('=').bytes() {
        let v = match c.to_ascii_uppercase() {
            c @ b'A'..=b'Z' => c - b'A',
            c @ b'2'..=b'7' => c - b'2' + 26,
            _ => return None,
        } as u32;
        acc = (acc << 5) | v;
        bits += 5;
        if bits >= 8 {
            bits -= 8;
            out.push((acc >> bits) as u8);
            acc &= (1 << bits) - 1;
        }
    }
    (!out.is_empty()).then_some(out)
}

#[cfg(target_os = "macos")]
mod keychain {
    const SERVICE: &str = "uno-report";
    pub const TOTP: &str = "totp";
    pub const RECOVERY: &str = "recovery";

    pub fn set(account: &str, text: &str) -> Result<(), String> {
        keyring::Entry::new(SERVICE, account)
            .and_then(|e| e.set_password(text))
            .map_err(|e| format!("cannot store {account} in the Keychain: {e}"))
    }
    pub fn get(account: &str) -> Option<String> {
        keyring::Entry::new(SERVICE, account).ok()?.get_password().ok()
    }
    pub fn delete(account: &str) {
        if let Ok(e) = keyring::Entry::new(SERVICE, account) {
            let _ = e.delete_credential();
        }
    }
}

/// `n` random bytes from the operating system.
pub fn random_bytes(n: usize) -> Result<Vec<u8>, String> {
    let mut b = vec![0u8; n];
    getrandom::getrandom(&mut b).map_err(|e| format!("no random source: {e}"))?;
    Ok(b)
}

/// QR code for `text`, drawn with Unicode half blocks (for the Terminal).
pub fn qr_unicode(text: &str) -> Result<String, String> {
    let code = qrcode::QrCode::new(text.as_bytes()).map_err(|e| format!("cannot make the QR code: {e}"))?;
    Ok(code.render::<qrcode::render::unicode::Dense1x2>().build())
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::os::unix::fs::PermissionsExt;
    use std::sync::atomic::{AtomicUsize, Ordering};

    static N: AtomicUsize = AtomicUsize::new(0);

    struct Tmp(PathBuf);
    impl Tmp {
        fn new() -> Self {
            let d = std::env::temp_dir().join(format!("uno-vault-{}-{}", std::process::id(), N.fetch_add(1, Ordering::SeqCst)));
            let _ = std::fs::remove_dir_all(&d);
            std::fs::create_dir_all(&d).unwrap();
            Tmp(d)
        }
    }
    impl Drop for Tmp {
        fn drop(&mut self) {
            let _ = std::fs::remove_dir_all(&self.0);
        }
    }
    fn mode(p: &std::path::Path) -> u32 {
        std::fs::metadata(p).unwrap().permissions().mode() & 0o777
    }

    #[test]
    fn file_vault_round_trip_and_modes() {
        let t = Tmp::new();
        let v = OsVault::at(t.0.join(".auth"));
        assert_eq!(v.secret(), None);
        v.store_secret(b"12345678901234567890").unwrap();
        v.store_recovery(&["aa".into(), "bb".into()]).unwrap();
        assert_eq!(v.secret().unwrap(), b"12345678901234567890");
        assert_eq!(v.recovery_hashes(), vec!["aa".to_string(), "bb".to_string()]);
        assert_eq!(mode(&t.0.join(".auth")), 0o700);
        assert_eq!(mode(&t.0.join(".auth/totp")), 0o600);
        assert_eq!(mode(&t.0.join(".auth/recovery")), 0o600);
    }

    #[test]
    fn recovery_text_is_never_empty_and_the_sentinel_reads_as_no_codes() {
        assert_eq!(encode_recovery(&[]), "-");
        assert_eq!(encode_recovery(&["aa".into(), "bb".into()]), "aa\nbb");
        assert!(decode_recovery("-").is_empty());
        assert!(decode_recovery("").is_empty());
        assert_eq!(decode_recovery("aa\n-\n bb \n"), vec!["aa".to_string(), "bb".to_string()]);
        assert_eq!(decode_recovery(&encode_recovery(&["cc".into()])), vec!["cc".to_string()]);
    }

    #[test]
    fn a_failed_rename_leaves_no_plaintext_tmp() {
        let t = Tmp::new();
        let v = OsVault::at(t.0.join(".auth"));
        // `totp` is a non-empty folder, so renaming the temp file over it fails
        std::fs::create_dir_all(t.0.join(".auth/totp/x")).unwrap();
        assert!(v.store_secret(b"12345678901234567890").is_err());
        assert!(!t.0.join(".auth/.totp.tmp").exists(), "the secret is not left in a temp file");
        // forget_pairing also clears temp names left by an older build
        std::fs::write(t.0.join(".auth/.recovery.tmp"), "x").unwrap();
        std::fs::write(t.0.join(".auth/.totp.tmp"), "x").unwrap();
        v.forget_pairing();
        assert!(!t.0.join(".auth/.recovery.tmp").exists() && !t.0.join(".auth/.totp.tmp").exists());
    }

    #[test]
    fn base32_round_trips() {
        let b = [0u8, 1, 2, 250, 251, 252, 253, 254, 255, 9, 8, 7, 6, 5, 4, 3, 2, 1, 0, 77];
        assert_eq!(unbase32(&domain::totp::base32(&b)).unwrap(), b);
    }

    #[test]
    fn burn_recovery_removes_one() {
        let t = Tmp::new();
        let v = OsVault::at(t.0.join(".auth"));
        v.store_recovery(&["aa".into(), "bb".into(), "cc".into()]).unwrap();
        assert_eq!(v.burn_recovery("zz"), Err("not found".to_string()));
        v.burn_recovery("bb").unwrap();
        assert_eq!(v.burn_recovery("bb"), Err("not found".to_string()));
        assert_eq!(v.recovery_hashes(), vec!["aa".to_string(), "cc".to_string()]);
        assert_eq!(mode(&t.0.join(".auth/recovery")), 0o600);
    }
}
