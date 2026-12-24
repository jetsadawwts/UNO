//! `evidence/<task>/` and `plans/<task>.md` of one project folder → [`TestResult`]s (v0.5.60).
use std::fs;
use std::io::Read;
use std::path::{Path, PathBuf};

use domain::{test_result, Flow, Part, Sources, TestResult, Word};

/// A larger `screen.json` is unreadable; of a longer report or plan only this much is read.
const MAX_TEXT: u64 = 256 * 1024;
/// A larger picture is not served.
const MAX_SHOT: u64 = 10 * 1024 * 1024;
const FILES: [&str; 3] = ["screen.json", "delta-verify.md", "hand-checks.md"];

fn task_id(name: &str) -> bool {
    name.len() > 1 && name.len() < 10 && name.starts_with('T') && name[1..].bytes().all(|b| b.is_ascii_digit())
}

/// A picture name the capture scripts write: `<a-z 0-9 ->` and `.png`, nothing that could be a path.
pub fn shot_ok(name: &str) -> bool {
    name.len() <= 120 && name.strip_suffix(".png").is_some_and(|n| !n.is_empty() && n.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'-'))
}

/// The first `MAX_TEXT` bytes; a broken character does not lose the file. None when it is not a file or, with `whole`, when it is longer.
fn text(p: &Path, whole: bool) -> Option<String> {
    let m = fs::metadata(p).ok()?;
    if !m.is_file() || whole && m.len() > MAX_TEXT {
        return None;
    }
    let mut data = Vec::new();
    fs::File::open(p).ok()?.take(MAX_TEXT).read_to_end(&mut data).ok()?;
    Some(String::from_utf8_lossy(&data).into_owned())
}

fn part(doc: &serde_json::Value, name: &str) -> Option<Part> {
    let p = doc.get(name)?.as_object()?;
    let s = |v: Option<&serde_json::Value>| v.and_then(|x| x.as_str()).unwrap_or("").to_string();
    let flows = p.get("flows").and_then(|f| f.as_array()).map(|v| v.as_slice()).unwrap_or(&[]).iter()
        .filter(|f| f.get("name").is_some_and(|n| n.is_string()))
        .map(|f| Flow {
            name: s(f.get("name")),
            scenarios: f.get("scenarios").and_then(|v| v.as_array()).map(|v| v.iter().filter_map(|x| x.as_str()).map(str::to_string).collect()).unwrap_or_default(),
            result: match f.get("result").and_then(|r| r.as_str()) { Some("pass") => Word::Pass, Some("fail") => Word::Fail, _ => Word::NotDone },
            failed_step: f.get("failed_step").and_then(|n| n.as_u64()).and_then(|n| u32::try_from(n).ok()),
            why: domain::clip(&s(f.get("why")), 160),
        })
        .collect();
    Some(Part { commit: s(p.get("commit")), time: s(p.get("time")), result: s(p.get("result")), reason: s(p.get("reason")),
                failed_before: p.get("failed_before").and_then(|b| b.as_bool()).unwrap_or(false), flows })
}

fn shots(raw: &Path) -> Vec<String> {
    let real = |p: &Path| fs::symlink_metadata(p).is_ok_and(|m| !m.file_type().is_symlink());
    if !real(raw) {
        return Vec::new();
    }
    let mut out: Vec<String> = fs::read_dir(raw).into_iter().flatten().flatten()
        .filter(|e| e.file_type().is_ok_and(|t| t.is_file()))
        .map(|e| e.file_name().to_string_lossy().to_string()).filter(|n| shot_ok(n)).collect();
    out.sort();
    out.truncate(200);
    out
}

/// `evidence/T<n>` folders of a project, by task number.
fn task_dirs(project: &Path) -> Vec<(String, PathBuf)> {
    let mut out: Vec<(String, PathBuf)> = fs::read_dir(project.join("evidence")).into_iter().flatten().flatten()
        .map(|e| (e.file_name().to_string_lossy().to_string(), e.path())).filter(|(n, p)| task_id(n) && p.is_dir()).collect();
    out.sort_by_key(|(n, _)| n[1..].parse::<u64>().unwrap_or(0));
    out
}

/// Newest first; tasks of the same time by the higher number.
pub fn test_results(project: &Path) -> Vec<TestResult> {
    let mut out: Vec<TestResult> = task_dirs(project).into_iter().rev().filter_map(|(task, dir)| {
        let json = dir.join("screen.json");
        let doc = text(&json, true).and_then(|t| serde_json::from_str::<serde_json::Value>(&t).ok()).unwrap_or_default();
        let written = fs::metadata(dir.join("delta-verify.md")).or_else(|_| fs::metadata(&json)).ok().and_then(|m| m.modified().ok())
            .and_then(|t| t.duration_since(std::time::UNIX_EPOCH).ok()).map(|d| domain::format_time(d.as_secs() as i64)).unwrap_or_default();
        test_result(Sources {
            plan: text(&project.join("plans").join(format!("{task}.md")), false),
            verify: text(&dir.join("delta-verify.md"), false), hand: text(&dir.join("hand-checks.md"), false), screen_file: json.is_file(),
            steps: part(&doc, "steps"), smoke: part(&doc, "smoke"), written, shots: shots(&dir.join("raw")), task,
        })
    }).collect();
    out.sort_by_key(|r| std::cmp::Reverse(domain::parse_time(&r.time).unwrap_or(0)));
    out
}

/// The files whose change the live page must notice.
pub fn test_files(project: &Path) -> Vec<PathBuf> {
    task_dirs(project).into_iter()
        .flat_map(|(task, dir)| FILES.iter().map(move |f| dir.join(f)).collect::<Vec<_>>().into_iter()
            .chain([project.join("plans").join(format!("{task}.md"))]))
        .collect()
}

/// One picture of `<root>/<project>/evidence/<task>/raw/`, or None. Names are checked before any path is built, and
/// neither the file nor a folder on the way below the data folder may be a link.
pub fn read_shot(root: &Path, project: &str, task: &str, name: &str) -> Option<Vec<u8>> {
    if !domain::valid_project_name(project) || !task_id(task) || !shot_ok(name) {
        return None;
    }
    let mut p = root.to_path_buf();
    for step in [project, "evidence", task, "raw", name] {
        p.push(step);
        if fs::symlink_metadata(&p).ok()?.file_type().is_symlink() {
            return None;
        }
    }
    let f = fs::File::open(&p).ok()?;
    if !f.metadata().ok()?.is_file() {
        return None;
    }
    let mut data = Vec::new();
    f.take(MAX_SHOT + 1).read_to_end(&mut data).ok()?;
    (data.len() as u64 <= MAX_SHOT && data.starts_with(b"\x89PNG\r\n\x1a\n")).then_some(data)
}

#[cfg(test)]
mod tests {
    use super::*;
    use domain::Screen;

    const PNG: &[u8] = b"\x89PNG\r\n\x1a\nrest";
    fn root(tag: &str) -> PathBuf {
        let r = std::env::temp_dir().join(format!("uno-testing-{tag}-{}", std::process::id()));
        let _ = fs::remove_dir_all(&r);
        fs::create_dir_all(r.join("p/evidence/T1/raw")).unwrap();
        r
    }
    fn doc(time: &str) -> String {
        format!(r#"{{"steps":{{"commit":"0123456789","time":"{time}","result":"pass","flows":[{{"name":"a","scenarios":["U1"],"result":"pass"}}]}}}}"#)
    }

    #[test]
    fn broken_or_odd_json_gives_no_screen_result() {
        let r = root("odd");
        let f = r.join("p/evidence/T1/screen.json");
        fs::write(r.join("p/evidence/T1/delta-verify.md"), "CODE: PASS\n").unwrap();
        let big = format!("{}{}", doc("2026-01-02T03:04:05Z"), " ".repeat(2 << 20));
        for bad in ["{\"steps\": {", "[1]", "5", r#"{"steps": 5}"#, "", big.as_str()] {
            fs::write(&f, bad).unwrap();
            assert_eq!(test_results(&r.join("p"))[0].screen, Screen::NoResult, "{:.20}", bad);
        }
        fs::write(&f, r#"{"steps": {"result": "pass", "flows": 5, "time": 7}}"#).unwrap();
        assert_eq!(test_results(&r.join("p"))[0].flows.len(), 0);
        fs::write(&f, [0xff, 0xfe]).unwrap();
        assert_eq!(test_results(&r.join("p")).len(), 1);
        fs::remove_file(r.join("p/evidence/T1/delta-verify.md")).unwrap();
        assert_eq!(test_results(&r.join("p"))[0].screen, Screen::NoResult, "a broken file alone is still a row");
        assert!(!test_results(&r.join("p"))[0].time.is_empty());
        for tail in [vec![0xffu8], vec![b'x'; 300 * 1024]] {
            fs::write(r.join("p/evidence/T1/delta-verify.md"), [b"CODE: FAIL \xe2\x80\x94 3 failed\n".to_vec(), tail].concat()).unwrap();
            assert!(test_results(&r.join("p"))[0].failed(), "a bad byte or a long report does not hide a failure");
        }
        let _ = fs::remove_dir_all(&r);
    }

    #[test]
    fn tasks_sort_newest_first_and_other_folders_are_left_out() {
        let r = root("sort");
        for (t, time) in [("T1", "2026-01-02T03:04:05Z"), ("T2", "2026-01-05T03:04:05Z"), ("T10", "2026-01-03T03:04:05Z"), ("T1x", "2026-01-09T03:04:05Z")] {
            fs::create_dir_all(r.join("p/evidence").join(t)).unwrap();
            fs::write(r.join("p/evidence").join(t).join("screen.json"), doc(time)).unwrap();
        }
        assert_eq!(test_results(&r.join("p")).iter().map(|x| x.task.as_str()).collect::<Vec<_>>(), ["T2", "T10", "T1"]);
        let _ = fs::remove_dir_all(&r);
    }

    #[test]
    fn shot_names() {
        for ok in ["steps-a-1280.png", "smoke-home-375.png"] { assert!(shot_ok(ok), "{ok}"); }
        let long = format!("{}.png", "a".repeat(200));
        for bad in ["../x.png", "a/b.png", "a.svg", ".png", "A.png", "a.b.png", "a%2f.png", "", long.as_str()] { assert!(!shot_ok(bad), "{bad}"); }
    }

    #[test]
    fn a_picture_is_read_only_from_its_own_folder() {
        let r = root("shot");
        let raw = r.join("p/evidence/T1/raw");
        fs::write(raw.join("a-1280.png"), PNG).unwrap();
        fs::write(raw.join("text.png"), "hello").unwrap();
        fs::write(r.join("secret.png"), PNG).unwrap();
        std::os::unix::fs::symlink(r.join("secret.png"), raw.join("link.png")).unwrap();
        fs::create_dir_all(r.join("p/evidence/T2")).unwrap();
        std::os::unix::fs::symlink(&raw, r.join("p/evidence/T2/raw")).unwrap();
        assert_eq!(read_shot(&r, "p", "T1", "a-1280.png").as_deref(), Some(PNG));
        for (p, t, n) in [("p", "T1", "text.png"), ("p", "T1", "link.png"), ("p", "T2", "a-1280.png"), ("p", "T1", "none.png"), ("..", "T1", "a-1280.png"),
                          ("p", "..", "a-1280.png"), ("p", "T1x", "a-1280.png"), ("q", "T1", "a-1280.png"), ("p", "T1", "../raw/a-1280.png")] {
            assert!(read_shot(&r, p, t, n).is_none(), "{p}/{t}/{n}");
        }
        assert_eq!(shots(&raw), ["a-1280.png", "text.png"]);
        assert!(shots(&r.join("p/evidence/T2/raw")).is_empty());
        let _ = fs::remove_dir_all(&r);
    }
}
