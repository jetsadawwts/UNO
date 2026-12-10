//! `--setup-auth`: pair Google Authenticator. Terminal only, and re-pairing needs the old pairing.
use std::io::{BufRead, Write};

use app::ports::AuthVault;
use domain::totp::{base32, code_at, otpauth_uri, sha256_hex};

use crate::vault::{qr_unicode, random_bytes};
use crate::OsVault;

const RECOVERY_ALPHABET: &[u8] = b"ABCDEFGHJKMNPQRSTUVWXYZ23456789";

fn io(e: std::io::Error) -> String {
    format!("cannot write: {e}")
}

fn matches(secret: &[u8], typed: &str, now: u64) -> bool {
    typed.len() == 6 && [now, now.saturating_sub(30)].iter().any(|t| code_at(secret, *t) == typed)
}

fn ask(input: &mut dyn BufRead, out: &mut dyn Write, prompt: &str) -> Result<String, String> {
    write!(out, "{prompt}").and_then(|_| out.flush()).map_err(io)?;
    let mut line = String::new();
    input.read_line(&mut line).map_err(|e| format!("cannot read the code: {e}"))?;
    Ok(line.trim().to_string())
}

/// The whole flow. `is_tty` must be true for both stdin and stdout; `now` is unix seconds.
pub fn setup_auth(is_tty: bool, input: &mut dyn BufRead, out: &mut dyn Write, vault: &OsVault, now: u64, account: &str) -> Result<(), String> {
    if !is_tty {
        return Err("--setup-auth must be run by you in a Terminal (stdin and stdout must be a terminal); nothing was changed.".into());
    }
    if let Some(old) = vault.secret() {
        let typed = ask(input, out, "Enter a current code from the app, or a recovery code: ")?;
        let hash = sha256_hex(typed.to_uppercase().as_bytes());
        let ok = matches(&old, &typed, now) || (vault.recovery_hashes().contains(&hash) && vault.burn_recovery(&hash).is_ok());
        if !ok {
            return Err("that code does not match the current pairing; nothing was changed.".into());
        }
    }
    let secret = random_bytes(20)?;
    let uri = otpauth_uri(&secret, account);
    writeln!(out, "Scan this QR code with Google Authenticator (or add the key by hand):\n\n{}\n", qr_unicode(&uri)?).map_err(io)?;
    writeln!(out, "{uri}\nSecret: {}\n", base32(&secret)).map_err(io)?;
    let typed = ask(input, out, "Enter the 6-digit code from the app: ")?;
    if !matches(&secret, &typed, now) {
        return Err("that code does not match; nothing was stored. Run --setup-auth again.".into());
    }
    let codes: Vec<String> = (0..10).map(|_| {
        random_bytes(10).map(|b| b.iter().map(|x| RECOVERY_ALPHABET[*x as usize % RECOVERY_ALPHABET.len()] as char).collect())
    }).collect::<Result<_, _>>()?;
    let hashes: Vec<String> = codes.iter().map(|c| sha256_hex(c.as_bytes())).collect();
    vault.store_secret(&secret)?;
    if let Err(e) = vault.store_recovery(&hashes) {
        let _ = vault.store_recovery(&[]);
        return Err(e);
    }
    writeln!(out, "\nRecovery codes (shown once; keep them somewhere safe, each works one time):").map_err(io)?;
    for c in &codes {
        writeln!(out, "  {c}").map_err(io)?;
    }
    writeln!(out, "\nStored: secret in {}, recovery code hashes in {}", vault.secret_location(), vault.data.join(".auth/recovery").display()).map_err(io)?;
    if vault.is_file_backend() {
        writeln!(out, "Warning: the file backend protects the secret less than the macOS Keychain.\nคำเตือน: การเก็บเป็นไฟล์ปกป้องความลับได้น้อยกว่า macOS Keychain").map_err(io)?;
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Cursor;

    fn tmp(n: &str) -> OsVault {
        std::env::set_var("UNO_VAULT", "file");
        let d = std::env::temp_dir().join(format!("uno-setup-{}-{n}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        std::fs::create_dir_all(&d).unwrap();
        OsVault { data: d }
    }
    const NOW: u64 = 1_800_000_000;
    fn run(v: &OsVault, tty: bool, input: &str, now: u64) -> (Result<(), String>, String) {
        let mut out = Vec::new();
        let r = setup_auth(tty, &mut Cursor::new(input.as_bytes().to_vec()), &mut out, v, now, "owner");
        (r, String::from_utf8_lossy(&out).to_string())
    }
    /// Pair with a code computed from the printed secret.
    fn pair(v: &OsVault) -> Vec<u8> {
        // The secret is random: run the flow with a reader that answers after seeing it is impossible,
        // so seed the vault directly instead.
        let s = b"12345678901234567890".to_vec();
        v.store_secret(&s).unwrap();
        v.store_recovery(&[sha256_hex(b"ABCDE23456")]).unwrap();
        s
    }

    #[test]
    fn refuses_when_not_a_terminal() {
        let v = tmp("notty");
        let (r, out) = run(&v, false, "000000\n", NOW);
        assert!(r.is_err() && out.is_empty());
        assert!(v.secret().is_none());
    }

    #[test]
    fn wrong_new_code_stores_nothing() {
        let v = tmp("wrongnew");
        let (r, _) = run(&v, true, "abcdef\n", NOW);
        assert!(r.is_err());
        assert!(v.secret().is_none() && v.recovery_hashes().is_empty());
    }

    #[test]
    fn repair_refused_without_old_code() {
        let v = tmp("norepair");
        let old = pair(&v);
        let (r, out) = run(&v, true, "abcdef\n", NOW);
        assert!(r.is_err());
        assert!(!out.contains("Secret:"), "no new secret may be shown");
        assert_eq!(v.secret().unwrap(), old);
        assert_eq!(v.recovery_hashes().len(), 1);
    }

    #[test]
    fn repair_with_old_code_gets_past_the_gate() {
        let v = tmp("oldcode");
        let old = pair(&v);
        let input = format!("{}\nabcdef\n", code_at(&old, NOW));
        let (r, out) = run(&v, true, &input, NOW);
        assert!(r.unwrap_err().contains("nothing was stored"), "the gate passed; the new code was wrong");
        assert!(out.contains("Secret:"));
        assert_eq!(v.secret().unwrap(), old, "wrong new code leaves the old pairing");
    }

    #[test]
    fn repair_with_recovery_code_burns_it() {
        let v = tmp("recovery");
        pair(&v);
        let (r, out) = run(&v, true, "abcde23456\nabcdef\n", NOW);
        assert!(r.unwrap_err().contains("nothing was stored"));
        assert!(out.contains("Secret:"));
        assert!(v.recovery_hashes().is_empty(), "the used recovery code is burned");
    }
}
