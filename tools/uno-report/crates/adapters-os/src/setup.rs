//! `--setup-auth`: pair Google Authenticator. Terminal only, and re-pairing needs the old pairing.
//! The Terminal check is a speed bump (a program can fake a terminal); the real gate is the old
//! pairing, and a vault that lost only its secret is refused until the owner clears it by hand.
use std::io::{BufRead, Write};

use app::ports::{AuthStateStore, AuthVault, PauseState};
use domain::totp::{base32, code_at, otpauth_uri, sha256_hex};

use crate::vault::qr_unicode;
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

/// The whole flow. `random` is the byte source (the OS in production). `is_tty` must be true for both stdin and stdout; `now` gives unix seconds and is read when each code is checked (scanning and typing take time).
pub fn setup_auth(is_tty: bool, input: &mut dyn BufRead, out: &mut dyn Write, vault: &OsVault, now: &dyn Fn() -> u64, account: &str, random: &dyn Fn(usize) -> Result<Vec<u8>, String>) -> Result<(), String> {
    if !is_tty {
        return Err("--setup-auth must be run by you in a Terminal (stdin and stdout must be a terminal); nothing was changed.".into());
    }
    let old = vault.secret();
    if old.is_none() && vault.has_pairing_marker() {
        // The secret is gone but the rest of a pairing is still here: someone removed only the
        // secret. Re-pairing would skip the old-pairing gate, so the owner clears it by hand.
        return Err("an earlier pairing is still here (recovery codes or the unlock state) but its secret is missing, so a new pairing cannot be checked against it; nothing was changed. \
                    If you removed it on purpose, delete by hand the Keychain items \"uno-report\" and the folder ~/UNO/data/.auth (macOS; elsewhere only the folder), then run --setup-auth again.".into());
    }
    let first = old.is_none();
    if let Some(old) = old {
        let typed = ask(input, out, "Enter a current code from the app, or a recovery code: ")?;
        let hash = sha256_hex(typed.to_uppercase().as_bytes());
        let ok = matches(&old, &typed, now()) || (vault.recovery_hashes().contains(&hash) && vault.burn_recovery(&hash).is_ok());
        if !ok {
            return Err("that code does not match the current pairing; nothing was changed.".into());
        }
    }
    let secret = random(20)?;
    let uri = otpauth_uri(&secret, account);
    writeln!(out, "Scan this QR code with Google Authenticator (or add the key by hand):\n\n{}\n", qr_unicode(&uri)?).map_err(io)?;
    writeln!(out, "{uri}\nSecret: {}\n", base32(&secret)).map_err(io)?;
    let typed = ask(input, out, "Enter the 6-digit code from the app: ")?;
    if !matches(&secret, &typed, now()) {
        return Err("that code does not match; nothing was stored. Run --setup-auth again.".into());
    }
    let codes: Vec<String> = (0..10).map(|_| {
        random(10).map(|b| b.iter().map(|x| RECOVERY_ALPHABET[*x as usize % RECOVERY_ALPHABET.len()] as char).collect())
    }).collect::<Result<_, _>>()?;
    let hashes: Vec<String> = codes.iter().map(|c| sha256_hex(c.as_bytes())).collect();
    // 1. the secret: if it cannot be stored, nothing has changed and the old pairing is intact
    if let Err(e) = vault.store_secret(&secret) {
        if first {
            vault.forget_pairing();
        }
        return Err(e);
    }
    // 2. a zero state signed with the new secret, so the first unlock is not paused
    if let Err(e) = (crate::FileAuthState { path: vault.state_path() }).update(&mut |st| *st = PauseState::fresh(&secret)) {
        if first {
            vault.forget_pairing();
            return Err(e);
        }
        return Err(format!("{e}. The new phone is paired, but the unlock state could not be reset: unlocking stays paused until you use one of your old recovery codes; after that the new app code works."));
    }
    // 3. the recovery hashes
    if let Err(e) = vault.store_recovery(&hashes) {
        if first {
            // leave nothing that looks like a pairing, so --setup-auth can simply run again
            vault.forget_pairing();
        } else {
            // the old codes belong to the old secret: do not leave them working
            let _ = vault.store_recovery(&[]);
        }
        return Err(e);
    }
    writeln!(out, "\nRecovery codes (shown once; keep them somewhere safe, each works one time):").map_err(io)?;
    for c in &codes {
        writeln!(out, "  {c}").map_err(io)?;
    }
    writeln!(out, "\nStored: secret in {}, recovery code hashes in {}", vault.secret_location(), vault.recovery_location()).map_err(io)?;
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
        let d = std::env::temp_dir().join(format!("uno-setup-{}-{n}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        std::fs::create_dir_all(&d).unwrap();
        OsVault::at(d.join(".auth"))
    }
    const NOW: u64 = 1_800_000_000;
    /// Deterministic byte source: every call returns different bytes; call 1 is the secret.
    fn fixed() -> impl Fn(usize) -> Result<Vec<u8>, String> {
        seeded(0)
    }
    fn seeded(seed: usize) -> impl Fn(usize) -> Result<Vec<u8>, String> {
        let c = std::cell::Cell::new(0usize);
        move |n| {
            let k = c.get();
            c.set(k + 1);
            Ok((0..n).map(|i| ((k + 1) * (i + 3) * 41 + (k + seed * 977) * (k + 7) * 53 + i * i * 29 + seed * 211 + 5) as u8).collect())
        }
    }
    fn run(v: &OsVault, tty: bool, input: &str, now: u64) -> (Result<(), String>, String) {
        run_with(v, tty, input, now, &fixed())
    }
    fn run_with(v: &OsVault, tty: bool, input: &str, now: u64, random: &dyn Fn(usize) -> Result<Vec<u8>, String>) -> (Result<(), String>, String) {
        let mut out = Vec::new();
        let r = setup_auth(tty, &mut Cursor::new(input.as_bytes().to_vec()), &mut out, v, &|| now, "owner", random);
        (r, String::from_utf8_lossy(&out).to_string())
    }
    /// Seed the vault with a known pairing and one recovery code (`ABCDE23456`).
    fn pair(v: &OsVault) -> Vec<u8> {
        let s = b"12345678901234567890".to_vec();
        v.store_secret(&s).unwrap();
        v.store_recovery(&[sha256_hex(b"ABCDE23456")]).unwrap();
        s
    }

    #[test]
    fn the_code_is_checked_against_the_time_it_is_typed_not_when_setup_started() {
        // Scanning the QR and typing the code takes a minute or more; the check must use the
        // clock at that moment, otherwise every honest pairing fails.
        let v = tmp("slow-typing");
        let secret = fixed()(20).unwrap();
        let typed_at = NOW + 150;
        // the clock moves on while the owner reads the screen: reading the typed line advances it
        struct Slow<'a> { line: Cursor<Vec<u8>>, clock: &'a std::cell::Cell<u64>, at: u64 }
        impl std::io::Read for Slow<'_> {
            fn read(&mut self, b: &mut [u8]) -> std::io::Result<usize> { self.clock.set(self.at); self.line.read(b) }
        }
        impl BufRead for Slow<'_> {
            fn fill_buf(&mut self) -> std::io::Result<&[u8]> { self.clock.set(self.at); self.line.fill_buf() }
            fn consume(&mut self, n: usize) { self.line.consume(n) }
        }
        let time = std::cell::Cell::new(NOW);
        let mut input = Slow { line: Cursor::new(format!("{}\n", code_at(&secret, typed_at)).into_bytes()), clock: &time, at: typed_at };
        let mut out = Vec::new();
        let r = setup_auth(true, &mut input, &mut out, &v, &|| time.get(), "owner", &fixed());
        assert!(r.is_ok(), "{r:?}");
        assert_eq!(v.secret(), Some(secret));
    }

    #[test]
    fn refuses_when_not_a_terminal() {
        let v = tmp("notty");
        let (r, out) = run(&v, false, "000000\n", NOW);
        assert!(r.is_err() && out.is_empty());
        assert!(v.secret().is_none());
    }

    #[test]
    fn leftover_recovery_hashes_without_a_secret_refuse_a_new_pairing() {
        let v = tmp("leftover-recovery");
        v.store_recovery(&[sha256_hex(b"ABCDE23456")]).unwrap();
        let (r, out) = run(&v, true, "000000\n", NOW);
        let e = r.unwrap_err();
        assert!(e.contains("uno-report") && e.contains("~/UNO/data/.auth") && e.contains("by hand"), "{e}");
        assert!(e.contains("\"uno-report\" and the folder ~/UNO/data/.auth"), "on macOS both must go: {e}");
        assert!(!out.contains("Secret:"), "no new secret may be shown: {out}");
        assert!(v.secret().is_none());
        assert_eq!(v.recovery_hashes().len(), 1, "nothing was changed");
    }

    #[test]
    fn a_leftover_state_file_without_a_secret_refuses_a_new_pairing() {
        let v = tmp("leftover-state");
        std::fs::create_dir_all(v.dir()).unwrap();
        std::fs::write(v.state_path(), "{}").unwrap();
        let (r, out) = run(&v, true, "000000\n", NOW);
        assert!(r.unwrap_err().contains("by hand"));
        assert!(!out.contains("Secret:"));
        assert!(v.secret().is_none());
    }

    #[test]
    fn a_failed_first_pairing_leaves_no_marker_and_can_be_retried() {
        let v = tmp("failed-first");
        // `totp` is a folder, so storing the secret fails after the state was written
        std::fs::create_dir_all(v.dir().join("totp")).unwrap();
        let secret = fixed()(20).unwrap();
        let (r, _) = run(&v, true, &format!("{}\n", code_at(&secret, NOW)), NOW);
        assert!(r.is_err());
        assert!(!v.has_pairing_marker(), "no state or recovery file is left behind");
        std::fs::remove_dir(v.dir().join("totp")).unwrap();
        let (r, _) = run(&v, true, &format!("{}\n", code_at(&secret, NOW)), NOW);
        r.unwrap();
        assert_eq!(v.secret().unwrap(), secret);
    }

    #[test]
    fn a_failed_recovery_store_on_first_pairing_removes_the_secret_too() {
        let v = tmp("failed-recovery");
        std::fs::create_dir_all(v.dir().join("recovery")).unwrap();
        let secret = fixed()(20).unwrap();
        let (r, _) = run(&v, true, &format!("{}\n", code_at(&secret, NOW)), NOW);
        assert!(r.is_err());
        assert!(v.secret().is_none(), "no secret without recovery codes");
        assert!(!v.state_path().exists());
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

    fn recovery_codes(out: &str) -> Vec<String> {
        out.lines().filter(|l| l.starts_with("  ") && l.trim().len() == 10).map(|l| l.trim().to_string()).collect()
    }

    #[test]
    fn first_pairing_stores_secret_and_ten_hashes() {
        let v = tmp("success");
        let secret = fixed()(20).unwrap();
        let (r, out) = run(&v, true, &format!("{}\n", code_at(&secret, NOW)), NOW);
        r.unwrap();
        assert_eq!(v.secret().unwrap(), secret);
        let codes = recovery_codes(&out);
        assert_eq!(codes.len(), 10, "{out}");
        let mut hashes: Vec<String> = codes.iter().map(|c| sha256_hex(c.as_bytes())).collect();
        assert_eq!(v.recovery_hashes(), hashes);
        hashes.sort();
        hashes.dedup();
        assert_eq!(hashes.len(), 10, "codes are distinct");
        assert!(codes.iter().all(|c| c.bytes().all(|b| RECOVERY_ALPHABET.contains(&b))));
    }

    #[test]
    fn printed_recovery_code_passes_the_gate_and_repair_replaces_everything() {
        let v = tmp("rotate");
        let secret = fixed()(20).unwrap();
        let (r, out) = run(&v, true, &format!("{}\n", code_at(&secret, NOW)), NOW);
        r.unwrap();
        let old_hashes = v.recovery_hashes();
        let used = recovery_codes(&out)[3].clone();
        // New pairing from a different random source (different seed).
        let probe = seeded(1);
        let new_secret = probe(20).unwrap();
        let r2 = seeded(1);
        assert_ne!(new_secret, secret);
        // Typed in lowercase: the gate uppercases before hashing.
        let input = format!("{}\n{}\n", used.to_lowercase(), code_at(&new_secret, NOW));
        let (r, out2) = run_with(&v, true, &input, NOW, &r2);
        r.unwrap();
        assert_eq!(v.secret().unwrap(), new_secret);
        let new_hashes = v.recovery_hashes();
        assert_eq!(new_hashes.len(), 10);
        assert!(new_hashes.iter().all(|h| !old_hashes.contains(h)), "no old hash survives a re-pair");
        assert!(!new_hashes.contains(&sha256_hex(used.as_bytes())));
        assert_eq!(recovery_codes(&out2).len(), 10);
    }
}
