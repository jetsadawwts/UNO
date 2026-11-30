//! `tasks/<task>/ledger.json` (UNO's `ledger.py`, v0.5.26 on): one item per deliverable.
//! Only id, rule, status and reason are read; evidence names and anything else are ignored.
use std::fs;
use std::path::{Path, PathBuf};

use domain::Deliverable;

/// Items of one ledger file. A file that does not parse, or has no `items` list, gives none.
pub fn parse_ledger(text: &str, task: &str) -> Vec<Deliverable> {
    let Ok(v) = serde_json::from_str::<serde_json::Value>(text) else { return Vec::new() };
    let Some(items) = v.get("items").and_then(|i| i.as_array()) else { return Vec::new() };
    let s = |item: &serde_json::Value, k: &str| item.get(k).and_then(|x| x.as_str()).unwrap_or("").to_string();
    items.iter()
        .filter(|i| i.is_object())
        .map(|i| Deliverable { task: task.to_string(), id: s(i, "id"), rule: s(i, "rule"), status: s(i, "status"), reason: s(i, "reason") })
        .filter(|d| !d.id.is_empty() && !d.status.is_empty())
        .collect()
}

/// `tasks/<task>/ledger.json` files of one project folder, sorted, with their task id.
/// Only folders named like a task id (`T` + digits) are read.
pub fn ledger_files(project: &Path) -> Vec<(String, PathBuf)> {
    let Ok(entries) = fs::read_dir(project.join("tasks")) else { return Vec::new() };
    let mut out: Vec<(String, PathBuf)> = entries.flatten()
        .filter_map(|e| {
            let name = e.file_name().to_string_lossy().to_string();
            let ok = name.len() > 1 && name.starts_with('T') && name[1..].chars().all(|c| c.is_ascii_digit());
            let file = e.path().join("ledger.json");
            (ok && file.is_file()).then_some((name, file))
        })
        .collect();
    out.sort_by_key(|(t, _)| t[1..].parse::<u64>().unwrap_or(0));
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reads_only_the_four_fields() {
        let text = r#"{"version": 1, "task": "T7", "items": [
            {"id": "L1", "rule": "gamma-ui", "status": "conditionally-complete", "reason": "no-preview",
             "evidence": ["raw/home-after-1280.png"], "member": "Gamma", "source": "c1"},
            {"id": "L2", "rule": "mu-code", "status": "done", "reason": null, "evidence": ["mu-step1.md"]}]}"#;
        let items = parse_ledger(text, "T7");
        assert_eq!(items.len(), 2);
        assert_eq!(items[0], Deliverable { task: "T7".into(), id: "L1".into(), rule: "gamma-ui".into(),
                                           status: "conditionally-complete".into(), reason: "no-preview".into() });
        assert_eq!(items[1].reason, "", "null reason is empty");
    }

    #[test]
    fn broken_or_odd_files_give_nothing() {
        assert!(parse_ledger("not json", "T1").is_empty());
        assert!(parse_ledger(r#"{"items": "x"}"#, "T1").is_empty());
        assert!(parse_ledger(r#"{"items": [1, {"rule": "x"}]}"#, "T1").is_empty());
    }

    #[test]
    fn finds_ledgers_in_task_folders_only() {
        let tmp = std::env::temp_dir().join(format!("uno-ledger-{}", std::process::id()));
        for d in ["T2", "T10", "notes", "T1x"] {
            fs::create_dir_all(tmp.join("tasks").join(d)).unwrap();
            fs::write(tmp.join("tasks").join(d).join("ledger.json"), "{}").unwrap();
        }
        fs::create_dir_all(tmp.join("tasks").join("T3")).unwrap(); // no ledger yet
        let found: Vec<String> = ledger_files(&tmp).into_iter().map(|(t, _)| t).collect();
        assert_eq!(found, vec!["T2", "T10"]);
        let _ = fs::remove_dir_all(&tmp);
    }
}
