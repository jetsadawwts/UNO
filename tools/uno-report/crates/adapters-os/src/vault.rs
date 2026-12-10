//! Secret vault: the TOTP secret and recovery-code hashes, kept where agents cannot simply read them.
use std::fs;
use std::io::Write;
use std::os::unix::fs::{OpenOptionsExt, PermissionsExt};
use std::path::PathBuf;

use app::ports::AuthVault;

/// macOS: the secret lives in the Keychain (service `uno-report`, account `totp`, base32 text).
/// Elsewhere, or with `UNO_VAULT=file`: `<data>/.auth/totp`. Recovery hashes: `<data>/.auth/recovery`.
pub struct OsVault {
    pub data: PathBuf,
}

#[cfg(target_os = "macos")]
fn use_keychain() -> bool {
    std::env::var("UNO_VAULT").map(|v| v != "file").unwrap_or(true)
}

impl OsVault {
    fn dir(&self) -> PathBuf {
        self.data.join(".auth")
    }

    /// Write `bytes` to `<data>/.auth/<name>` with mode 0600 (dir 0700), atomically.
    fn write_private(&self, name: &str, bytes: &[u8]) -> Result<(), String> {
        let dir = self.dir();
        fs::create_dir_all(&dir).map_err(|e| format!("cannot create {}: {e}", dir.display()))?;
        fs::set_permissions(&dir, fs::Permissions::from_mode(0o700)).map_err(|e| format!("cannot protect {}: {e}", dir.display()))?;
        let tmp = dir.join(format!(".{name}.tmp"));
        let _ = fs::remove_file(&tmp);
        let mut f = fs::OpenOptions::new().write(true).create_new(true).mode(0o600).open(&tmp)
            .map_err(|e| format!("cannot write {}: {e}", tmp.display()))?;
        f.write_all(bytes).and_then(|_| f.sync_all()).map_err(|e| format!("cannot write {}: {e}", tmp.display()))?;
        fs::rename(&tmp, dir.join(name)).map_err(|e| format!("cannot write {}: {e}", dir.join(name).display()))
    }

    /// Store the TOTP secret (Keychain on macOS, else `.auth/totp`).
    pub fn store_secret(&self, s: &[u8]) -> Result<(), String> {
        #[cfg(target_os = "macos")]
        if use_keychain() {
            return keychain::set(&domain::totp::base32(s));
        }
        self.write_private("totp", domain::totp::base32(s).as_bytes())
    }

    /// Where the secret lives, for messages: the Keychain or the file path.
    pub fn secret_location(&self) -> String {
        #[cfg(target_os = "macos")]
        if use_keychain() {
            return "macOS Keychain".into();
        }
        self.dir().join("totp").display().to_string()
    }

    /// True when the secret is a plain file (less protected than the Keychain).
    pub fn is_file_backend(&self) -> bool {
        #[cfg(target_os = "macos")]
        if use_keychain() {
            return false;
        }
        true
    }

    /// Replace the recovery hashes (one per line).
    pub fn store_recovery(&self, hashes: &[String]) -> Result<(), String> {
        let mut text = hashes.join("\n");
        if !text.is_empty() {
            text.push('\n');
        }
        self.write_private("recovery", text.as_bytes())
    }
}

impl AuthVault for OsVault {
    fn secret(&self) -> Option<Vec<u8>> {
        #[cfg(target_os = "macos")]
        if use_keychain() {
            return keychain::get().and_then(|t| unbase32(&t));
        }
        unbase32(fs::read_to_string(self.dir().join("totp")).ok()?.trim())
    }

    fn recovery_hashes(&self) -> Vec<String> {
        fs::read_to_string(self.dir().join("recovery")).map(|t| t.lines().map(str::trim).filter(|l| !l.is_empty()).map(String::from).collect()).unwrap_or_default()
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
    const ACCOUNT: &str = "totp";

    pub fn set(text: &str) -> Result<(), String> {
        keyring::Entry::new(SERVICE, ACCOUNT).and_then(|e| e.set_password(text)).map_err(|e| format!("cannot store the secret in the Keychain: {e}"))
    }
    pub fn get() -> Option<String> {
        keyring::Entry::new(SERVICE, ACCOUNT).ok()?.get_password().ok()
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
            std::env::set_var("UNO_VAULT", "file");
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
        let v = OsVault { data: t.0.clone() };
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
    fn base32_round_trips() {
        let b = [0u8, 1, 2, 250, 251, 252, 253, 254, 255, 9, 8, 7, 6, 5, 4, 3, 2, 1, 0, 77];
        assert_eq!(unbase32(&domain::totp::base32(&b)).unwrap(), b);
    }

    #[test]
    fn burn_recovery_removes_one() {
        let t = Tmp::new();
        let v = OsVault { data: t.0.clone() };
        v.store_recovery(&["aa".into(), "bb".into(), "cc".into()]).unwrap();
        assert_eq!(v.burn_recovery("zz"), Err("not found".to_string()));
        v.burn_recovery("bb").unwrap();
        assert_eq!(v.burn_recovery("bb"), Err("not found".to_string()));
        assert_eq!(v.recovery_hashes(), vec!["aa".to_string(), "cc".to_string()]);
        assert_eq!(mode(&t.0.join(".auth/recovery")), 0o600);
    }
}
