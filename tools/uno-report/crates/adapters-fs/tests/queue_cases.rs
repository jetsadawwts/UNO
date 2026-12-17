//! The task queue must give exactly what `task_queue.py` gives: both run the shared cases (v0.5.48).
use adapters_fs::parse_tasks;
use domain::{queue, Cross, Group, Why};
use serde_json::{json, Value};

fn group(g: Group) -> &'static str {
    match g { Group::Ready => "ready", Group::Proposed => "proposed", Group::Waiting => "waiting" }
}

fn why(w: Why) -> &'static str {
    match w { Why::Open => "open", Why::Dropped => "dropped", Why::Missing => "missing", Why::Cycle => "cycle" }
}

#[test]
fn shared_cases_match_the_python_script() {
    let path = concat!(env!("CARGO_MANIFEST_DIR"), "/../../../../tests/fixtures/task_queue_cases.json");
    let cases: Vec<Value> = serde_json::from_str(&std::fs::read_to_string(path).unwrap()).unwrap();
    assert!(cases.len() >= 18);
    for case in cases {
        let status = &case["cross_status"];
        let cross = |p: &str, t: &str| match status[format!("{p}:{t}")].as_str() {
            Some("done") => Cross::Done,
            Some("open") => Cross::Open,
            _ => Cross::Missing,
        };
        let got: Vec<Value> = queue(&parse_tasks(case["tasks_md"].as_str().unwrap()), cross).into_iter().map(|i| json!({
            "id": i.id, "group": group(i.group), "own": i.own, "effective": i.effective, "raised_by": i.raised_by,
            "waits": i.waits.into_iter().map(|(id, w)| json!({"id": id, "why": why(w)})).collect::<Vec<_>>(),
        })).collect();
        assert_eq!(Value::Array(got), case["queue"], "case: {}", case["name"]);
    }
}
