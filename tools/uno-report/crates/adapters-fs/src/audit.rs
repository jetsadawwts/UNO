use domain::AuditRecord;
use serde_json::Value;

/// One record per line that parses as JSON. Fields that are missing or not strings are empty.
pub fn parse_audit(text: &str) -> Vec<AuditRecord> {
    text.lines()
        .filter_map(|line| serde_json::from_str::<Value>(line).ok())
        .map(|v| {
            let s = |k: &str| v.get(k).and_then(Value::as_str).unwrap_or("").to_string();
            // Token counts: whole numbers only, capped so a bad line cannot overflow a total.
            let n = |k: &str| v.get(k).and_then(Value::as_u64).unwrap_or(0).min(1_000_000_000_000);
            AuditRecord {
                time: s("time"),
                event: s("event"),
                action: s("action"),
                backend: s("backend"),
                task: s("task"),
                rule: s("rule"),
                zone: s("zone"),
                tool: s("tool"),
                command: s("command"),
                file: s("file"),
                name: s("name"),
                description: s("description"),
                session: s("session"),
                state: s("state"),
                since: s("since"),
                reason: s("reason"),
                version: s("version"),
                agent: s("agent"),
                tokens: [n("input"), n("output"), n("cache_read"), n("cache_write")],
                model: s("model"),
                expected: s("expected"),
            }
        })
        .collect()
}

#[cfg(test)]
mod token_tests {
    use super::*;

    #[test]
    fn token_counts_are_numbers_only_and_bad_values_are_zero() {
        let text = "{\"time\":\"2026-01-02T03:04:05+00:00\",\"action\":\"tokens\",\"name\":\"uno\",\"input\":5,\"output\":7,\"cache_read\":\"x\",\"cache_write\":-1}\n";
        let r = parse_audit(text);
        assert_eq!(r.len(), 1);
        assert_eq!(r[0].tokens, [5, 7, 0, 0]);
        let big = parse_audit("{\"action\":\"tokens\",\"input\":99999999999999999}");
        assert_eq!(big[0].tokens[0], 1_000_000_000_000);
    }

    #[test]
    fn model_and_expected_are_read_and_default_to_empty() {
        let r = parse_audit("{\"action\":\"tokens\",\"model\":\"m1\",\"expected\":\"opus\"}\n{\"action\":\"tokens\",\"model\":\"m2\"}");
        assert_eq!((r[0].model.as_str(), r[0].expected.as_str()), ("m1", "opus"));
        assert_eq!((r[1].model.as_str(), r[1].expected.as_str()), ("m2", ""));
    }
}
