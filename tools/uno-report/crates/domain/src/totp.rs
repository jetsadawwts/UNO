//! TOTP (RFC 6238): SHA1, 6 digits, 30-second step.
use hmac::{Hmac, Mac};
use sha1::Sha1;
use sha2::{Digest, Sha256};

const STEP: u64 = 30;

/// 6-digit TOTP code for `secret` at `unix` seconds (RFC 4226 dynamic truncation).
pub fn code_at(secret: &[u8], unix: u64) -> String {
    let counter = (unix / STEP).to_be_bytes();
    let mut mac = Hmac::<Sha1>::new_from_slice(secret).expect("hmac accepts any key length");
    mac.update(&counter);
    let h = mac.finalize().into_bytes();
    let o = (h[19] & 0x0f) as usize;
    let n = u32::from_be_bytes([h[o] & 0x7f, h[o + 1], h[o + 2], h[o + 3]]);
    format!("{:06}", n % 1_000_000)
}

/// RFC 4648 base32 (A-Z2-7), no padding.
pub fn base32(secret: &[u8]) -> String {
    const A: &[u8; 32] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
    let mut out = String::new();
    let (mut buf, mut bits) = (0u32, 0u32);
    for &b in secret {
        buf = (buf << 8) | b as u32;
        bits += 8;
        while bits >= 5 {
            bits -= 5;
            out.push(A[((buf >> bits) & 31) as usize] as char);
        }
        buf &= (1 << bits) - 1;
    }
    if bits > 0 {
        out.push(A[((buf << (5 - bits)) & 31) as usize] as char);
    }
    out
}

fn pct(s: &str) -> String {
    let mut o = String::new();
    for b in s.bytes() {
        if b.is_ascii_alphanumeric() || matches!(b, b'-' | b'.' | b'_' | b'~') {
            o.push(b as char);
        } else {
            o.push_str(&format!("%{b:02X}"));
        }
    }
    o
}

/// `otpauth://` provisioning URI for Google Authenticator (issuer `UNO`).
pub fn otpauth_uri(secret: &[u8], account: &str) -> String {
    format!(
        "otpauth://totp/UNO:{}?secret={}&issuer=UNO&algorithm=SHA1&digits=6&period=30",
        pct(account),
        base32(secret)
    )
}

/// HMAC-SHA256 of `msg` under `key`.
pub fn hmac_sha256(key: &[u8], msg: &[u8]) -> Vec<u8> {
    let mut mac = Hmac::<Sha256>::new_from_slice(key).expect("hmac accepts any key length");
    mac.update(msg);
    mac.finalize().into_bytes().to_vec()
}

/// Lowercase hex SHA-256.
pub fn sha256_hex(b: &[u8]) -> String {
    Sha256::digest(b).iter().map(|x| format!("{x:02x}")).collect()
}

#[cfg(test)]
mod tests {
    use super::*;
    const S: &[u8] = b"12345678901234567890";

    #[test]
    fn hmac_sha256_rfc4231_case_2() {
        let h: String = hmac_sha256(b"Jefe", b"what do ya want for nothing?").iter().map(|x| format!("{x:02x}")).collect();
        assert_eq!(h, "5bdcc146bf60754e6a042426089575c75a003f089d2739839dec58b964ec3843");
    }

    #[test]
    fn rfc6238_vectors() {
        assert_eq!(code_at(S, 59), "287082");
        assert_eq!(code_at(S, 1111111109), "081804");
        assert_eq!(code_at(S, 1234567890), "005924");
        assert_eq!(code_at(S, 2000000000), "279037");
    }

    #[test]
    fn base32_known() {
        assert_eq!(base32(S), "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ");
    }

    #[test]
    fn uri_shape() {
        let u = otpauth_uri(S, "jane doe");
        assert!(u.starts_with("otpauth://totp/UNO:jane%20doe?"));
        for p in ["secret=GEZDGNBV", "issuer=UNO", "algorithm=SHA1", "digits=6", "period=30"] {
            assert!(u.contains(p), "{u} missing {p}");
        }
    }

    #[test]
    fn sha256_known() {
        assert_eq!(
            sha256_hex(b"abc"),
            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
        );
    }
}
