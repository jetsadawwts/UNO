//! Server checks: which hosts a project lists (`project-profile.md`) and the latest results
//! (`server-checks.json` in the project folder, one JSON object per host, written by uno-report).
use std::fs;
use std::path::{Path, PathBuf};

use domain::HostCheck;

/// File with the latest check per host, next to `audit.log`.
pub const CHECKS_FILE: &str = "server-checks.json";

/// Hosts to check, from the `## Preview` section of `project-profile.md`: the `- Health:` line
/// when there is one, else `- Allowed hosts:`. Entries are split on commas; notes in brackets and
/// placeholders (`<…>`, `none`) are left out, and so is this machine (localhost, 127.0.0.1) unless
/// the owner wrote it on the `Health` line.
pub fn profile_targets(profile: &str) -> Vec<String> {
    let Some(start) = profile.find("## Preview") else { return Vec::new() };
    let rest = &profile[start + 10..];
    let section = &rest[..rest.find("\n## ").unwrap_or(rest.len())];
    let line = |key: &str| section.lines().find_map(|l| l.trim().strip_prefix(key).map(str::trim).map(str::to_string));
    let health = line("- Health:").filter(|v| !v.is_empty());
    let explicit = health.is_some();
    let Some(list) = health.or_else(|| line("- Allowed hosts:")) else { return Vec::new() };
    let mut out = Vec::new();
    let mut depth = 0;
    let mut cleaned = String::new();
    for ch in list.chars() {
        match ch {
            '(' | '<' => depth += 1,
            ')' | '>' => depth = (depth - 1).max(0),
            _ if depth == 0 => cleaned.push(ch),
            _ => {}
        }
    }
    for part in cleaned.split([',', ' ']).map(|p| p.trim().trim_matches('`')).filter(|p| !p.is_empty()) {
        let host = part.split("://").last().unwrap_or(part).split(['/', ':']).next().unwrap_or("").to_lowercase();
        let this_machine = host == "localhost" || host.starts_with("127.") || host == "0.0.0.0";
        let usable = !host.is_empty() && host != "none" && (host.contains('.') || host == "localhost") && (explicit || !this_machine);
        if usable && !out.iter().any(|o| o == part) {
            out.push(part.to_string());
        }
    }
    out
}

/// Project folders with something to check, in name order (same filter as the dashboard).
pub fn check_targets(root: &Path) -> Vec<(PathBuf, Vec<String>)> {
    let Ok(entries) = fs::read_dir(root) else { return Vec::new() };
    let mut dirs: Vec<PathBuf> = entries.flatten().map(|e| e.path()).filter(|p| p.is_dir()).collect();
    dirs.sort();
    dirs.into_iter()
        .filter(|d| !d.file_name().unwrap_or_default().to_string_lossy().starts_with(['_', '.']))
        .filter_map(|d| {
            let t = profile_targets(&fs::read_to_string(d.join("project-profile.md")).unwrap_or_default());
            (!t.is_empty()).then_some((d, t))
        })
        .collect()
}

/// The checks last written for a project folder.
pub fn read_checks(dir: &Path) -> Vec<HostCheck> {
    crate::parse_audit(&fs::read_to_string(dir.join(CHECKS_FILE)).unwrap_or_default()).into_iter()
        .filter(|r| r.action == "server-check" && !r.file.is_empty())
        .map(|r| HostCheck { target: r.file, up: r.state == "up", since: r.since, time: r.time })
        .collect()
}

/// Replace a project's checks (names, states and times only). The file is written whole, then
/// renamed, so the dashboard never reads half of it.
pub fn write_checks(dir: &Path, checks: &[HostCheck]) -> std::io::Result<()> {
    let mut text = String::new();
    for c in checks {
        text += &serde_json::json!({"time": c.time, "action": "server-check", "file": c.target,
                                     "state": if c.up { "up" } else { "down" }, "since": c.since}).to_string();
        text.push('\n');
    }
    let tmp = dir.join(format!(".{CHECKS_FILE}.tmp"));
    fs::write(&tmp, text)?;
    fs::rename(tmp, dir.join(CHECKS_FILE))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn health_line_wins_then_allowed_hosts_without_notes_or_local_hosts() {
        let p = "# P\n## Preview\n- URL: http://localhost:5173/x\n- Allowed hosts: uat.example.org:28080 (UAT, never production), 127.0.0.1:3000, `api.example.org`\n- Data: fake\n## Next\n- Health: x.y\n";
        assert_eq!(profile_targets(p), ["uat.example.org:28080", "api.example.org"]);
        let h = p.replace("- Data: fake", "- Health: https://app.example.org/health");
        assert_eq!(profile_targets(&h), ["https://app.example.org/health"]);
        assert!(profile_targets("## Preview\n- Allowed hosts: <UAT host — owner to fill>\n").is_empty());
        assert!(profile_targets("## Preview\n- Allowed hosts: none\n").is_empty());
        assert!(profile_targets("no preview").is_empty());
        assert_eq!(profile_targets("## Preview\n- Health: http://127.0.0.1:9/health\n"), ["http://127.0.0.1:9/health"]);
    }

    #[test]
    fn checks_round_trip_through_the_file() {
        let d = std::env::temp_dir().join(format!("uno-checks-{}", std::process::id()));
        fs::create_dir_all(&d).unwrap();
        let c = vec![HostCheck { target: "uat.example.org:28080".into(), up: false, since: "2026-01-02T03:00:00+00:00".into(), time: "2026-01-02T03:05:00+00:00".into() }];
        write_checks(&d, &c).unwrap();
        assert_eq!(read_checks(&d), c);
        let _ = fs::remove_dir_all(&d);
    }
}
