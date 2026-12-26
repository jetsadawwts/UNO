//! Settings page rules (v0.5.x): line-based editors for `registry/projects.yaml`, the `## Preview`
//! section of a project profile and `.uno/zones`, plus the rules a change must pass. No I/O.
//! Editors touch only the line they change, so comments and layout survive.
use std::collections::BTreeMap;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum SettingFile {
    Registry,
    Preview,
    Zones,
    Team,
}

/// One edit. Zones: `field` is `forbidden` or `review`; empty `old` adds `new`, empty `new` removes `old`.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Change {
    pub file: SettingFile,
    pub project: String,
    pub field: String,
    pub old: String,
    pub new: String,
    pub confirm: Option<String>,
}

/// Why a change was refused, in English and Thai. `index` is the change's place in the slice.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct FieldError {
    pub index: usize,
    pub en: String,
    pub th: String,
}

#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct RegistryEntry {
    pub name: String,
    pub tier: String,
    pub wave: String,
    pub owner: String,
    pub autonomy: String,
    pub onboarding: String,
    pub notes: String,
    /// `linked: [a, b]` (v0.5.54), written by `/core:link`; read-only here. Anything but a flow list is no links.
    pub linked: Vec<String>,
}

/// Current values of every file, keyed by project name. A project missing from a map = file missing.
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct Snapshot {
    pub registry: Vec<RegistryEntry>,
    pub preview: BTreeMap<String, BTreeMap<String, String>>,
    pub zones: BTreeMap<String, (Vec<String>, Vec<String>)>,
    /// `team-models.json`: pinned members only (`id` → `inherit|opus|sonnet|haiku|local:<Name>`).
    pub team: BTreeMap<String, String>,
    /// `local_fallback` (`sonnet` when absent or bad; empty only in a `Default` snapshot that never read the file).
    pub team_fallback: String,
    /// `context_tokens` for Local AI sessions (65536 when absent or bad; 0 only in a `Default` snapshot).
    pub team_context_tokens: u32,
    /// The file exists but cannot be read as `{"members": {...}}`: everyone is auto.
    pub team_error: bool,
    /// The file is readable but written by a newer uno-report (`version` is not 1 or 2): shown read-only.
    pub team_newer: bool,
    /// `local-ai-state.json` written by the launcher (read-only here): None when it is missing or unreadable.
    pub local_ai: Option<LocalAiState>,
}

/// One model LiteLLM listed: `name` is what `local:<Name>` pins, `model` the Ollama model behind it.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct LocalModel {
    pub name: String,
    pub model: String,
    pub tools: bool,
}

/// `local-ai-state.json` (version 1): what the launcher found the last time `uno` started.
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct LocalAiState {
    pub up: bool,
    /// Sorted by name, at most 50.
    pub models: Vec<LocalModel>,
    pub context_tokens: u32,
    /// UTC ISO seconds, e.g. `2026-12-17T03:04:05Z`.
    pub checked: String,
}

/// The agent ids of the 12 members and of `/core:go` (worker, advisor), in alphabetical order.
pub const MEMBER_IDS: [&str; 14] = [
    "advisor",
    "architect",
    "codebase-explorer",
    "data-engineer",
    "developer",
    "devops-engineer",
    "doc-writer",
    "incident-scribe",
    "intake-triager",
    "release-manager",
    "security-reviewer",
    "test-writer",
    "ui-designer",
    "worker",
];
const TEAM_PINS: [&str; 4] = ["inherit", "opus", "sonnet", "haiku"];

const PROTECTED: [&str; 2] = [".uno/zones", ".uno/audit.log"];
const PREVIEW_FIELDS: [&str; 6] = ["Run", "URL", "Main pages", "Allowed hosts", "Health", "Data"];
const STAGE_LABELS: [&str; 8] = ["staging", "stage", "dev", "test", "qa", "uat", "sandbox", "preview"];
const MAX_TEXT: usize = 200;

// ---------- shared line helpers ----------

fn split_lines(text: &str) -> (Vec<String>, &'static str) {
    let eol = if text.contains("\r\n") { "\r\n" } else { "\n" };
    (text.split(eol).map(String::from).collect(), eol)
}

fn indent_of(line: &str) -> usize {
    line.len() - line.trim_start_matches([' ', '\t']).len()
}

fn is_blank(line: &str) -> bool {
    line.trim().is_empty()
}

fn one_line(v: &str) -> Result<(), String> {
    if v.contains('\n') || v.contains('\r') {
        Err("value must be one line".into())
    } else {
        Ok(())
    }
}

/// Splits what follows `key:` into the value and the tail that starts a `# comment` (with the
/// whitespace before it). Handles "double" and 'single' quotes.
fn split_value(rest: &str) -> (String, &str) {
    let t = rest.trim_start();
    if let Some(body) = t.strip_prefix('"') {
        let (mut val, mut esc) = (String::new(), false);
        for (i, ch) in body.char_indices() {
            if esc {
                val.push(ch);
                esc = false;
            } else if ch == '\\' {
                esc = true;
            } else if ch == '"' {
                return (val, comment_tail(&body[i + 1..]));
            } else {
                val.push(ch);
            }
        }
        return (t.trim_end().to_string(), "");
    }
    if let Some(body) = t.strip_prefix('\'') {
        let (mut val, mut it) = (String::new(), body.char_indices().peekable());
        while let Some((i, ch)) = it.next() {
            if ch == '\'' {
                if matches!(it.peek(), Some((_, '\''))) {
                    val.push('\'');
                    it.next();
                } else {
                    return (val, comment_tail(&body[i + 1..]));
                }
            } else {
                val.push(ch);
            }
        }
        return (t.trim_end().to_string(), "");
    }
    let pos = if t.starts_with('#') {
        Some(0)
    } else {
        t.find(" #").or_else(|| t.find("\t#"))
    };
    match pos {
        Some(p) => (t[..p].trim_end().to_string(), comment_tail_from(rest, &t[p..])),
        None => (t.trim_end().to_string(), ""),
    }
}

/// `after` is the text following a closing quote: it is a tail only if it starts a comment.
fn comment_tail(after: &str) -> &str {
    if after.trim_start().starts_with('#') {
        after
    } else {
        ""
    }
}

/// The comment tail inside `rest` that begins at `c` (a suffix of `rest`), widened to include the
/// whitespace just before it.
fn comment_tail_from<'a>(rest: &'a str, c: &str) -> &'a str {
    let start = rest.len() - c.len();
    let ws = rest[..start].len() - rest[..start].trim_end().len();
    &rest[start - ws..]
}

fn yaml_value(v: &str) -> Result<String, String> {
    one_line(v)?;
    let first = v.chars().next();
    let needs = v.is_empty()
        || v.contains(':')
        || v.contains('#')
        || v != v.trim()
        || matches!(first, Some('"' | '\'' | '[' | '{' | '&' | '*' | '!' | '|' | '>' | '%' | '@' | '`'))
        || v.starts_with("- ");
    if needs {
        Ok(format!("\"{}\"", v.replace('\\', "\\\\").replace('"', "\\\"")))
    } else {
        Ok(v.to_string())
    }
}

// ---------- registry ----------

/// `(dash indent, column of the key after the dash, name)` when `line` is `- name: x`.
fn name_line(line: &str) -> Option<(usize, usize, String)> {
    let ind = indent_of(line);
    let after_dash = line[ind..].strip_prefix('-')?;
    let gap = after_dash.len() - after_dash.trim_start().len();
    let key = after_dash.trim_start().strip_prefix("name:")?;
    Some((ind, ind + 1 + gap, split_value(key).0))
}

/// `(first line, last non-blank line, key column)` of each registry block.
fn blocks(lines: &[String]) -> Vec<(usize, usize, usize, String)> {
    let mut out = Vec::new();
    for (i, l) in lines.iter().enumerate() {
        let Some((dash, col, name)) = name_line(l) else { continue };
        let mut last = i;
        for (j, m) in lines.iter().enumerate().skip(i + 1) {
            if is_blank(m) {
                continue;
            }
            if indent_of(m) <= dash || name_line(m).is_some() {
                break;
            }
            last = j;
        }
        out.push((i, last, col, name));
    }
    out
}

pub fn edit_registry(text: &str, project: &str, key: &str, value: &str) -> Result<String, String> {
    if key.is_empty() || key == "name" || !key.chars().all(|c| c.is_ascii_alphanumeric() || c == '_') {
        return Err(format!("cannot edit registry key '{key}'"));
    }
    let quoted = yaml_value(value)?;
    let (mut lines, eol) = split_lines(text);
    let (start, last, col, _) = blocks(&lines)
        .into_iter()
        .find(|b| b.3 == project)
        .ok_or_else(|| format!("project '{project}' not found in registry"))?;
    let prefix = format!("{key}:");
    let found = (start + 1..=last).find(|&i| {
        let l = &lines[i];
        indent_of(l) == col && l[col..].starts_with(&prefix)
    });
    match found {
        Some(i) => {
            let old = lines[i].clone();
            let rest = &old[col + prefix.len()..];
            let (_, tail) = split_value(rest);
            let head = format!("{}{} {}", " ".repeat(col), prefix, quoted);
            lines[i] = if tail.is_empty() {
                head
            } else {
                let comment = tail.trim_start();
                let orig_col = old[..old.len() - comment.len()].chars().count();
                let pad = orig_col.saturating_sub(head.chars().count()).max(1);
                format!("{head}{}{comment}", " ".repeat(pad))
            };
        }
        None => lines.insert(last + 1, format!("{}{} {}", " ".repeat(col), prefix, quoted)),
    }
    Ok(lines.join(eol))
}

/// `[a, b]` as names; a block list, a scalar or anything else is no links (as `links.py` reads it, it is invalid there).
fn flow_list(v: &str) -> Vec<String> {
    let Some(body) = v.trim().strip_prefix('[').and_then(|b| b.strip_suffix(']')) else { return Vec::new() };
    let mut out: Vec<String> = Vec::new();
    for n in body.split(',').map(|n| n.trim().trim_matches(|c| c == '"' || c == '\'')) {
        if crate::task::valid_project_name(n) && !out.iter().any(|o| o == n) {
            out.push(n.to_string());
        }
    }
    out.sort();
    out
}

pub fn read_registry(text: &str) -> Vec<RegistryEntry> {
    let (lines, _) = split_lines(text);
    blocks(&lines)
        .into_iter()
        .map(|(start, last, col, name)| {
            let get = |key: &str| -> String {
                let prefix = format!("{key}:");
                (start + 1..=last)
                    .find(|&i| indent_of(&lines[i]) == col && lines[i][col..].starts_with(&prefix))
                    .map(|i| split_value(&lines[i][col + prefix.len()..]).0)
                    .unwrap_or_default()
            };
            RegistryEntry {
                name,
                tier: get("tier"),
                wave: get("wave"),
                owner: get("owner"),
                autonomy: get("autonomy"),
                onboarding: get("onboarding"),
                notes: get("notes"),
                linked: flow_list(&get("linked")),
            }
        })
        .collect()
}

// ---------- preview ----------

/// `(first line after the heading, one past the last line)` of the `## Preview` section.
fn preview_range(lines: &[String]) -> Option<(usize, usize)> {
    let head = lines.iter().position(|l| l.trim_end() == "## Preview")?;
    let end = lines
        .iter()
        .enumerate()
        .skip(head + 1)
        .find(|(_, l)| l.starts_with("## ") || l.starts_with("# "))
        .map_or(lines.len(), |(i, _)| i);
    Some((head + 1, end))
}

/// Value, the gap before a trailing `<!-- ... -->`, and that comment.
fn split_preview(rest: &str) -> (String, &str, &str) {
    if let Some(p) = rest.find("<!--") {
        if rest.trim_end().ends_with("-->") {
            let before = &rest[..p];
            let value = before.trim_end();
            return (value.trim_start().to_string(), &before[value.len()..], rest[p..].trim_end());
        }
    }
    (rest.trim().to_string(), "", "")
}

pub fn edit_preview(text: &str, field: &str, value: &str) -> Result<String, String> {
    if !PREVIEW_FIELDS.contains(&field) {
        return Err(format!("cannot edit preview field '{field}'"));
    }
    one_line(value)?;
    let (mut lines, eol) = split_lines(text);
    let (from, to) = preview_range(&lines).ok_or("no '## Preview' section in the profile")?;
    let prefix = format!("- {field}:");
    match (from..to).find(|&i| lines[i].starts_with(&prefix)) {
        Some(i) => {
            let old = lines[i].clone();
            let (_, gap, comment) = split_preview(&old[prefix.len()..]);
            lines[i] = match (value.is_empty(), comment.is_empty()) {
                (_, true) if value.is_empty() => prefix,
                (_, true) => format!("{prefix} {value}"),
                (true, false) => format!("{prefix}{}{comment}", if gap.is_empty() { " " } else { gap }),
                (false, false) => format!("{prefix} {value}{}{comment}", if gap.is_empty() { " " } else { gap }),
            };
        }
        None => {
            let last = (from..to).rev().find(|&i| !is_blank(&lines[i])).unwrap_or(from - 1);
            let line = if value.is_empty() { prefix } else { format!("{prefix} {value}") };
            lines.insert(last + 1, line);
        }
    }
    Ok(lines.join(eol))
}

pub fn read_preview(text: &str) -> Option<BTreeMap<String, String>> {
    let (lines, _) = split_lines(text);
    let (from, to) = preview_range(&lines)?;
    let mut map = BTreeMap::new();
    for l in &lines[from..to] {
        if let Some((k, rest)) = l.strip_prefix("- ").and_then(|r| r.split_once(':')) {
            map.insert(k.to_string(), split_preview(rest).0);
        }
    }
    Some(map)
}

// ---------- zones ----------

/// The section name of a header line, read like `guard_zones.load_zones`: the stripped line starts
/// with `[` and ends with `]`; the name inside is trimmed and lowercased (`[ Forbidden ]` is `forbidden`).
fn zone_header(line: &str) -> Option<String> {
    let t = line.trim();
    (t.len() >= 2 && t.starts_with('[') && t.ends_with(']')).then(|| t[1..t.len() - 1].trim().to_lowercase())
}

/// `(header line, one past the last line)` of every copy of `[section]`, in file order (the hook
/// merges repeated sections, so edits look at all of them).
fn zone_ranges(lines: &[String], section: &str) -> Result<Vec<(usize, usize)>, String> {
    if section != "forbidden" && section != "review" {
        return Err(format!("unknown zone section '{section}'"));
    }
    let mut out = Vec::new();
    let mut open: Option<usize> = None;
    for (i, l) in lines.iter().enumerate() {
        if let Some(name) = zone_header(l) {
            if let Some(h) = open.take() {
                out.push((h, i));
            }
            if name == section {
                open = Some(i);
            }
        }
    }
    if let Some(h) = open {
        out.push((h, lines.len()));
    }
    if out.is_empty() {
        return Err(format!("no [{section}] section in zones"));
    }
    Ok(out)
}

/// A path line: not blank and not a `#` comment once stripped.
fn is_path(l: &str) -> bool {
    let t = l.trim();
    !t.is_empty() && !t.starts_with('#')
}

fn path_problem(p: &str) -> Option<(&'static str, &'static str)> {
    if p.is_empty() {
        Some(("Path is empty.", "ต้องระบุพาธ"))
    } else if p != p.trim() {
        Some(("Path must not start or end with a space.", "พาธต้องไม่มีช่องว่างหน้าหรือหลัง"))
    } else if p.contains('\n') || p.contains('\r') {
        Some(("Path must be one line.", "พาธต้องมีบรรทัดเดียว"))
    } else if p.starts_with('/') {
        Some(("Path must be relative: no leading '/'.", "พาธต้องเป็นพาธสัมพัทธ์ ห้ามขึ้นต้นด้วย '/'"))
    } else if p.contains("..") {
        Some(("Path must not contain '..'.", "พาธต้องไม่มี '..'"))
    } else if p.starts_with('#') || p.starts_with('[') {
        Some(("Path must not start with '#' or '['.", "พาธต้องไม่ขึ้นต้นด้วย '#' หรือ '['"))
    } else {
        None
    }
}

pub fn edit_zones(text: &str, section: &str, remove: Option<&str>, add: Option<&str>) -> Result<String, String> {
    let (mut lines, eol) = split_lines(text);
    let ranges = zone_ranges(&lines, section)?;
    let paths_in = |ranges: &[(usize, usize)]| -> Vec<usize> {
        ranges.iter().flat_map(|&(h, e)| h + 1..e).collect()
    };
    if let Some(r) = remove {
        let r = r.trim();
        if section == "forbidden" && PROTECTED.contains(&r) {
            return Err(format!("'{r}' can never leave [forbidden]"));
        }
        let i = paths_in(&ranges)
            .into_iter()
            .find(|&i| is_path(&lines[i]) && lines[i].trim() == r)
            .ok_or_else(|| format!("'{r}' is not in [{section}]"))?;
        lines.remove(i);
    }
    if let Some(a) = add {
        if let Some((en, _)) = path_problem(a) {
            return Err(en.to_string());
        }
        let ranges = zone_ranges(&lines, section)?;
        if paths_in(&ranges).into_iter().any(|i| is_path(&lines[i]) && lines[i].trim() == a) {
            return Err(format!("'{a}' is already in [{section}]"));
        }
        let (h, end) = *ranges.last().expect("zone_ranges is never empty");
        let at = (h + 1..end).rev().find(|&i| is_path(&lines[i])).unwrap_or(h);
        lines.insert(at + 1, a.to_string());
    }
    Ok(lines.join(eol))
}

/// `(forbidden, review)` paths, read like `guard_zones.load_zones`: stripped lines, repeated
/// sections merged, comments and other sections left out.
pub fn read_zones(text: &str) -> (Vec<String>, Vec<String>) {
    let (lines, _) = split_lines(text);
    let paths = |s: &str| -> Vec<String> {
        zone_ranges(&lines, s)
            .map(|rs| rs.iter().flat_map(|&(h, e)| lines[h + 1..e].iter()).filter(|l| is_path(l)).map(|l| l.trim().to_string()).collect())
            .unwrap_or_default()
    };
    (paths("forbidden"), paths("review"))
}

// ---------- rules ----------

/// A staging-like host only: `localhost`, `127.0.0.1`, `*.localhost`, `*.test`, or a label such as
/// `uat`, `dev`, `staging`. Optional `http(s)://`, `:port` and a path after the host; no other scheme.
pub fn host_allowed(h: &str) -> bool {
    let h = h.to_ascii_lowercase();
    let rest = h.strip_prefix("https://").or_else(|| h.strip_prefix("http://")).unwrap_or(&h);
    // Whatever follows the authority (a path, e.g. `/health`) does not change which host is meant.
    let rest = rest.split('/').next().unwrap_or("");
    let host = match rest.rsplit_once(':') {
        Some((host, port)) => {
            let port_ok = !port.is_empty()
                && port.len() <= 5
                && port.chars().all(|c| c.is_ascii_digit())
                && matches!(port.parse::<u32>(), Ok(1..=65535));
            if !port_ok {
                return false;
            }
            host
        }
        None => rest,
    };
    if host.is_empty()
        || !host.chars().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == '.' || c == '-')
        || host.split('.').any(str::is_empty)
    {
        return false;
    }
    host == "localhost"
        || host == "127.0.0.1"
        || host.ends_with(".localhost")
        || host.ends_with(".test")
        || host.split(['.', '-']).any(|l| STAGE_LABELS.contains(&l))
}

/// Entries of an existing Allowed hosts / Health line, read tolerantly for display (`profile_targets`):
/// notes in `(...)` or `<...>` dropped, then split on `,` and spaces, backticks trimmed. New
/// values are checked with the stricter `guard_tokens`.
pub fn host_entries(v: &str) -> Vec<String> {
    let (mut depth, mut cleaned) = (0i32, String::new());
    for ch in v.chars() {
        match ch {
            '(' | '<' => depth += 1,
            ')' | '>' => depth = (depth - 1).max(0),
            _ if depth == 0 => cleaned.push(ch),
            _ => {}
        }
    }
    cleaned
        .split([',', ' '])
        .map(|p| p.trim().trim_matches('`'))
        .filter(|p| !p.is_empty())
        .map(String::from)
        .collect()
}

/// Tokens of a new Allowed hosts / Health value exactly as `guard_browser.py` reads them: split on
/// commas and whitespace (`[,\s]+`), empties dropped, backticks trimmed. Validation checks every
/// one, so what is saved is what the hook allows.
fn guard_tokens(v: &str) -> Vec<String> {
    v.split(|c: char| c == ',' || c.is_whitespace())
        .map(|p| p.trim().trim_matches('`'))
        .filter(|p| !p.is_empty())
        .map(String::from)
        .collect()
}

fn err(index: usize, en: impl Into<String>, th: impl Into<String>) -> FieldError {
    FieldError { index, en: en.into(), th: th.into() }
}

fn check_text(index: usize, what: &str, v: &str) -> Option<FieldError> {
    if v.contains('\n') || v.contains('\r') {
        Some(err(index, format!("{what} must be one line."), format!("{what} ต้องมีบรรทัดเดียว")))
    } else if v.chars().count() > MAX_TEXT {
        Some(err(
            index,
            format!("{what} is longer than {MAX_TEXT} characters."),
            format!("{what} ยาวเกิน {MAX_TEXT} ตัวอักษร"),
        ))
    } else {
        None
    }
}

fn check_registry(i: usize, c: &Change, e: &mut RegistryEntry) -> Option<FieldError> {
    let v = c.new.as_str();
    let one_of = |what: &str, allowed: &[&str]| -> Option<FieldError> {
        (!allowed.contains(&v)).then(|| {
            let list = allowed.join(" | ");
            err(i, format!("{what} must be one of: {list}."), format!("{what} ต้องเป็นหนึ่งใน: {list}"))
        })
    };
    let bad = match c.field.as_str() {
        "tier" => one_of("Tier", &["open", "internal", "sensitive"]),
        "autonomy" => one_of("Autonomy", &["L1", "L2", "L3"]),
        "onboarding" => one_of("Onboarding", &["not-started", "discovery", "review", "setup", "done"]),
        "wave" => (!(v.len() == 1 && matches!(v.as_bytes()[0], b'1'..=b'9'))).then(|| {
            err(i, "Wave must be a whole number from 1 to 9.", "Wave ต้องเป็นจำนวนเต็ม 1 ถึง 9")
        }),
        "owner" => check_text(i, "Owner", v),
        "notes" => check_text(i, "Notes", v),
        "linked" => Some(err(i, "Links are set with /core:link, not here.", "ลิงก์ตั้งด้วย /core:link แก้ที่นี่ไม่ได้")),
        f => Some(err(i, format!("Registry field '{f}' cannot be edited here."), format!("แก้ฟิลด์ '{f}' ที่นี่ไม่ได้"))),
    };
    if bad.is_some() {
        return bad;
    }
    let slot = match c.field.as_str() {
        "tier" => &mut e.tier,
        "autonomy" => &mut e.autonomy,
        "onboarding" => &mut e.onboarding,
        "wave" => &mut e.wave,
        "owner" => &mut e.owner,
        _ => &mut e.notes,
    };
    *slot = v.to_string();
    None
}

fn check_preview(i: usize, c: &Change, map: &mut BTreeMap<String, String>) -> Option<FieldError> {
    let v = c.new.as_str();
    if !PREVIEW_FIELDS.contains(&c.field.as_str()) {
        let f = &c.field;
        return Some(err(i, format!("Preview field '{f}' cannot be edited here."), format!("แก้ฟิลด์ '{f}' ที่นี่ไม่ได้")));
    }
    if let Some(e) = check_text_line(i, &c.field, v) {
        return Some(e);
    }
    match c.field.as_str() {
        "Allowed hosts" | "Health" => {
            if let Some(bad) = v.chars().find(|c| matches!(c, '(' | ')' | '<' | '>')) {
                return Some(err(
                    i,
                    format!("Hosts must not contain '{bad}': list hosts only, separated by commas or spaces, no notes."),
                    format!("ห้ามมี '{bad}' ในรายการโฮสต์ ใส่เฉพาะโฮสต์ คั่นด้วยจุลภาคหรือช่องว่าง ไม่ต้องมีหมายเหตุ"),
                ));
            }
            // A value of exactly `none` means "no host", as the readers treat it.
            if !v.trim().eq_ignore_ascii_case("none") {
                for h in guard_tokens(v) {
                    if !host_allowed(&h) {
                        return Some(err(
                            i,
                            format!("Host '{h}' is not a staging, test or local host."),
                            format!("โฮสต์ '{h}' ไม่ใช่โฮสต์สำหรับ staging, test หรือ local"),
                        ));
                    }
                }
            }
        }
        "Data" => {
            if v != "none" && v != "fake" {
                return Some(err(i, "Data must be none or fake.", "Data ต้องเป็น none หรือ fake"));
            }
            if v == "fake" && c.confirm.as_deref() != Some(c.project.as_str()) {
                return Some(err(
                    i,
                    format!("Type the project name '{}' to confirm every record is fake.", c.project),
                    format!("พิมพ์ชื่อโปรเจกต์ '{}' เพื่อยืนยันว่าข้อมูลทุกรายการเป็นข้อมูลปลอม", c.project),
                ));
            }
        }
        _ => {}
    }
    map.insert(c.field.clone(), v.to_string());
    None
}

fn check_text_line(i: usize, what: &str, v: &str) -> Option<FieldError> {
    (v.contains('\n') || v.contains('\r'))
        .then(|| err(i, format!("{what} must be one line."), format!("{what} ต้องมีบรรทัดเดียว")))
}

fn check_zone(i: usize, c: &Change, zones: &mut (Vec<String>, Vec<String>)) -> Option<FieldError> {
    let forbidden = match c.field.as_str() {
        "forbidden" => true,
        "review" => false,
        f => {
            return Some(err(i, format!("Unknown zone '{f}'."), format!("ไม่รู้จักโซน '{f}'")));
        }
    };
    let list = if forbidden { &mut zones.0 } else { &mut zones.1 };
    match (c.old.is_empty(), c.new.is_empty()) {
        (true, true) => Some(err(i, "Nothing to add or remove.", "ไม่มีพาธที่จะเพิ่มหรือลบ")),
        (false, false) => Some(err(
            i,
            "Give either a path to add or a path to remove, not both.",
            "ระบุพาธที่จะเพิ่มหรือที่จะลบอย่างใดอย่างหนึ่ง ไม่ใช่ทั้งสอง",
        )),
        (true, false) => {
            if let Some((en, th)) = path_problem(&c.new) {
                return Some(err(i, en, th));
            }
            if list.contains(&c.new) {
                return Some(err(
                    i,
                    format!("'{}' is already in [{}].", c.new, c.field),
                    format!("'{}' อยู่ใน [{}] แล้ว", c.new, c.field),
                ));
            }
            list.push(c.new.clone());
            None
        }
        (false, true) => {
            if forbidden && PROTECTED.contains(&c.old.trim()) {
                return Some(err(
                    i,
                    format!("'{}' can never leave [forbidden].", c.old),
                    format!("'{}' ต้องอยู่ใน [forbidden] เสมอ", c.old),
                ));
            }
            if !list.contains(&c.old) {
                return Some(err(
                    i,
                    format!("'{}' is not in [{}].", c.old, c.field),
                    format!("ไม่พบ '{}' ใน [{}]", c.old, c.field),
                ));
            }
            if forbidden && c.confirm.as_deref() != Some(c.old.as_str()) {
                return Some(err(
                    i,
                    format!("Type the path '{}' to confirm removing it from [forbidden].", c.old),
                    format!("พิมพ์พาธ '{}' เพื่อยืนยันการลบออกจาก [forbidden]", c.old),
                ));
            }
            list.retain(|p| p != &c.old);
            None
        }
    }
}

// ---------- team-models.json ----------

/// Just enough JSON to read `team-models.json` (hand-edited files included).
enum Json {
    Str(String),
    /// A number, as written.
    Num(String),
    Obj(Vec<(String, Json)>),
    Arr(Vec<Json>),
    Bool(bool),
    Other,
}

struct JsonReader<'a> {
    b: &'a [u8],
    i: usize,
}

impl JsonReader<'_> {
    fn ws(&mut self) {
        while self.i < self.b.len() && self.b[self.i].is_ascii_whitespace() {
            self.i += 1;
        }
    }
    fn eat(&mut self, c: u8) -> Option<()> {
        self.ws();
        (self.b.get(self.i) == Some(&c)).then(|| self.i += 1)
    }
    fn string(&mut self) -> Option<String> {
        self.eat(b'"')?;
        let mut out: Vec<u8> = Vec::new();
        loop {
            let c = *self.b.get(self.i)?;
            self.i += 1;
            match c {
                b'"' => return String::from_utf8(out).ok(),
                b'\\' => {
                    let e = *self.b.get(self.i)?;
                    self.i += 1;
                    match e {
                        b'n' => out.push(b'\n'),
                        b't' => out.push(b'\t'),
                        b'r' => out.push(b'\r'),
                        b'b' => out.push(8),
                        b'f' => out.push(12),
                        b'"' | b'\\' | b'/' => out.push(e),
                        b'u' => {
                            let hex = std::str::from_utf8(self.b.get(self.i..self.i + 4)?).ok()?;
                            self.i += 4;
                            let ch = char::from_u32(u32::from_str_radix(hex, 16).ok()?).unwrap_or('\u{fffd}');
                            out.extend_from_slice(ch.to_string().as_bytes());
                        }
                        _ => return None,
                    }
                }
                _ => out.push(c),
            }
        }
    }
    fn value(&mut self, depth: usize) -> Option<Json> {
        if depth > 16 {
            return None;
        }
        self.ws();
        match *self.b.get(self.i)? {
            b'"' => self.string().map(Json::Str),
            b'{' => {
                self.i += 1;
                let mut items = Vec::new();
                if self.eat(b'}').is_some() {
                    return Some(Json::Obj(items));
                }
                loop {
                    let k = self.string()?;
                    self.eat(b':')?;
                    items.push((k, self.value(depth + 1)?));
                    if self.eat(b',').is_none() {
                        self.eat(b'}')?;
                        return Some(Json::Obj(items));
                    }
                }
            }
            b'[' => {
                self.i += 1;
                let mut items = Vec::new();
                if self.eat(b']').is_some() {
                    return Some(Json::Arr(items));
                }
                loop {
                    items.push(self.value(depth + 1)?);
                    if self.eat(b',').is_none() {
                        self.eat(b']')?;
                        return Some(Json::Arr(items));
                    }
                }
            }
            _ => {
                let start = self.i;
                while self.i < self.b.len() && !matches!(self.b[self.i], b',' | b'}' | b']') && !self.b[self.i].is_ascii_whitespace() {
                    self.i += 1;
                }
                let word = std::str::from_utf8(&self.b[start..self.i]).ok()?;
                match word {
                    "true" => return Some(Json::Bool(true)),
                    "false" => return Some(Json::Bool(false)),
                    "null" => return Some(Json::Other),
                    _ => {}
                }
                json_number(word).then(|| Json::Num(word.to_string()))
            }
        }
    }
}

/// A number as Python's `json` module reads it: the JSON grammar `-?(0|[1-9][0-9]*)(\.[0-9]+)?([eE][+-]?[0-9]+)?`,
/// plus Python's `NaN`, `Infinity` and `-Infinity`. So `+32768` or `032768` make the file unreadable in both readers.
fn json_number(w: &str) -> bool {
    if matches!(w, "NaN" | "Infinity" | "-Infinity") {
        return true;
    }
    let b = w.strip_prefix('-').unwrap_or(w).as_bytes();
    let digits = |s: &[u8], i: usize| s[i..].iter().take_while(|c| c.is_ascii_digit()).count();
    let int = digits(b, 0);
    if int == 0 || (int > 1 && b[0] == b'0') {
        return false;
    }
    let mut i = int;
    if b.get(i) == Some(&b'.') {
        let frac = digits(b, i + 1);
        if frac == 0 {
            return false;
        }
        i += 1 + frac;
    }
    if matches!(b.get(i), Some(b'e' | b'E')) {
        i += 1;
        if matches!(b.get(i), Some(b'+' | b'-')) {
            i += 1;
        }
        let exp = digits(b, i);
        if exp == 0 {
            return false;
        }
        i += exp;
    }
    i == b.len()
}

fn parse_json(text: &str) -> Option<Json> {
    let mut r = JsonReader { b: text.as_bytes(), i: 0 };
    let v = r.value(0)?;
    r.ws();
    (r.i == r.b.len()).then_some(v)
}

/// The default Local AI fallback alias, and the values it may take.
const TEAM_FALLBACK_DEFAULT: &str = "sonnet";
const TEAM_FALLBACKS: [&str; 4] = ["sonnet", "opus", "haiku", "inherit"];
const CONTEXT_TOKENS_DEFAULT: u32 = 65536;
const CONTEXT_TOKENS_RANGE: std::ops::RangeInclusive<u32> = 16384..=262144;

/// A member value: an alias, or `local:<Name>` (`<Name>` is 1..=100 of `[A-Za-z0-9._:/-]`, does not
/// start with `claude` and is not `opus`, `sonnet` or `haiku`, in any case).
fn valid_team_value(v: &str) -> bool {
    if TEAM_PINS.contains(&v) {
        return true;
    }
    let Some(name) = v.strip_prefix("local:") else { return false };
    (1..=100).contains(&name.len())
        && name.bytes().all(|b| b.is_ascii_alphanumeric() || matches!(b, b'.' | b'_' | b':' | b'/' | b'-'))
        && !name.get(..6).is_some_and(|p| p.eq_ignore_ascii_case("claude"))
        && !["opus", "sonnet", "haiku"].iter().any(|a| name.eq_ignore_ascii_case(a))
}

fn top_field(top: Vec<(String, Json)>, key: &str) -> Option<Json> {
    top.into_iter().rev().find(|(k, _)| k == key).map(|(_, v)| v)
}

fn fallback_of(top: &[(String, Json)]) -> String {
    match top.iter().rev().find(|(k, _)| k == "local_fallback") {
        Some((_, Json::Str(v))) if TEAM_FALLBACKS.contains(&v.as_str()) => v.clone(),
        _ => TEAM_FALLBACK_DEFAULT.to_string(),
    }
}

fn context_tokens_of(top: &[(String, Json)]) -> Option<u32> {
    match top.iter().rev().find(|(k, _)| k == "context_tokens") {
        Some((_, Json::Num(n))) => n.parse::<u32>().ok().filter(|n| CONTEXT_TOKENS_RANGE.contains(n)),
        _ => None,
    }
}

/// Pinned members and the Local AI fallback from `team-models.json` (version 1 or 2). Entries with an
/// unknown id or a bad value are dropped; a bad `local_fallback` reads as `sonnet`. A file that is not
/// `{"members": {...}}` gives `(empty, "sonnet", true)`.
pub fn read_team(text: &str) -> (BTreeMap<String, String>, String, bool) {
    let wrong = || (BTreeMap::new(), TEAM_FALLBACK_DEFAULT.to_string(), true);
    let Some(Json::Obj(top)) = parse_json(text) else { return wrong() };
    let fallback = fallback_of(&top);
    let Some(Json::Obj(members)) = top_field(top, "members") else { return wrong() };
    let mut out = BTreeMap::new();
    for (k, v) in members {
        if let Json::Str(v) = v {
            if MEMBER_IDS.contains(&k.as_str()) && valid_team_value(&v) {
                out.insert(k, v);
            }
        }
    }
    (out, fallback, false)
}

/// The Local AI context window from `team-models.json`: `context_tokens` when it is an integer in
/// 16384..=262144, else 65536 (a bad value never makes the rest of the file unreadable).
pub fn read_team_context_tokens(text: &str) -> u32 {
    match parse_json(text) {
        Some(Json::Obj(top)) => context_tokens_of(&top).unwrap_or(CONTEXT_TOKENS_DEFAULT),
        _ => CONTEXT_TOKENS_DEFAULT,
    }
}

/// A readable `team-models.json` whose top-level `version` is present and is not the number 1 or 2:
/// written by a newer uno-report. It is read as is, never edited (an older binary must not downgrade it).
pub fn team_is_newer(text: &str) -> bool {
    let Some(Json::Obj(top)) = parse_json(text) else { return false };
    match top_field(top, "version") {
        None => false,
        Some(Json::Num(n)) => n != "1" && n != "2",
        Some(_) => true,
    }
}

const MAX_LOCAL_MODELS: usize = 50;

/// The launcher's `local-ai-state.json`. Anything but a version 1 object with a boolean `up` reads as
/// None ("not set up"); a model entry that is malformed, or whose name `local:<Name>` could not carry,
/// is dropped; at most 50 models are kept.
pub fn read_local_ai(text: &str) -> Option<LocalAiState> {
    let Some(Json::Obj(top)) = parse_json(text) else { return None };
    let get = |k: &str| top.iter().rev().find(|(n, _)| n == k).map(|(_, v)| v);
    if !matches!(get("version"), Some(Json::Num(n)) if n == "1") {
        return None;
    }
    let Some(Json::Bool(up)) = get("up") else { return None };
    let mut models = Vec::new();
    if let Some(Json::Arr(items)) = get("models") {
        for it in items {
            let Json::Obj(o) = it else { continue };
            let f = |k: &str| o.iter().rev().find(|(n, _)| n == k).map(|(_, v)| v);
            if let (Some(Json::Str(name)), Some(Json::Str(model)), Some(Json::Bool(tools))) = (f("name"), f("model"), f("tools")) {
                if valid_team_value(&format!("local:{name}")) && !model.is_empty() {
                    models.push(LocalModel { name: name.clone(), model: model.clone(), tools: *tools });
                }
            }
        }
    }
    models.sort_by(|a, b| a.name.cmp(&b.name));
    models.dedup_by(|a, b| a.name == b.name);
    models.truncate(MAX_LOCAL_MODELS);
    let context_tokens = match get("context_tokens") {
        Some(Json::Num(n)) => n.parse::<u32>().ok().filter(|n| CONTEXT_TOKENS_RANGE.contains(n)).unwrap_or(CONTEXT_TOKENS_DEFAULT),
        _ => CONTEXT_TOKENS_DEFAULT,
    };
    let checked = match get("checked") {
        Some(Json::Str(c)) => c.clone(),
        _ => String::new(),
    };
    Some(LocalAiState { up: *up, models, context_tokens, checked })
}

const NEWER_MSG: &str = "team-models.json is a newer version; update uno-report / team-models.json เป็นเวอร์ชันใหม่กว่า อัปเดต uno-report ก่อนแก้";

/// The parts of an existing file an edit keeps: members, fallback, and `context_tokens` when it is set and valid.
struct TeamDoc {
    members: BTreeMap<String, String>,
    fallback: String,
    context_tokens: Option<u32>,
}

/// Empty text starts from an empty file; unreadable text and newer versions are refused.
fn load_team_for_edit(text: &str) -> Result<TeamDoc, String> {
    if team_is_newer(text) {
        return Err(NEWER_MSG.into());
    }
    if text.trim().is_empty() {
        return Ok(TeamDoc { members: BTreeMap::new(), fallback: TEAM_FALLBACK_DEFAULT.into(), context_tokens: None });
    }
    match read_team(text) {
        (_, _, true) => Err("team-models.json is not readable as {\"members\": {...}}".into()),
        (members, fallback, false) => {
            let context_tokens = match parse_json(text) {
                Some(Json::Obj(top)) => context_tokens_of(&top),
                _ => None,
            };
            Ok(TeamDoc { members, fallback, context_tokens })
        }
    }
}

/// Canonical output, always version 2: sorted keys, 2-space indent, trailing newline.
fn render_team(d: &TeamDoc) -> String {
    let mut out = String::from("{\n");
    if let Some(n) = d.context_tokens {
        out.push_str(&format!("  \"context_tokens\": {n},\n"));
    }
    out.push_str(&format!("  \"local_fallback\": \"{}\",\n", d.fallback));
    if d.members.is_empty() {
        out.push_str("  \"members\": {},\n");
    } else {
        let body: Vec<String> = d.members.iter().map(|(k, v)| format!("    \"{k}\": \"{v}\"")).collect();
        out.push_str(&format!("  \"members\": {{\n{}\n  }},\n", body.join(",\n")));
    }
    out.push_str("  \"version\": 2\n}\n");
    out
}

/// Sets (or, for `auto`, removes) one member's pin. Output is canonical (see `render_team`); a version 1
/// file is rewritten as version 2.
pub fn edit_team(text: &str, id: &str, value: &str) -> Result<String, String> {
    if !MEMBER_IDS.contains(&id) {
        return Err(format!("unknown team member '{id}'"));
    }
    if value != "auto" && !valid_team_value(value) {
        return Err(format!("model must be auto, inherit, opus, sonnet, haiku or local:<Name> (not claude…), not '{value}'"));
    }
    let mut d = load_team_for_edit(text)?;
    if value == "auto" {
        d.members.remove(id);
    } else {
        d.members.insert(id.to_string(), value.to_string());
    }
    Ok(render_team(&d))
}

/// Sets `local_fallback` (`sonnet|opus|haiku|inherit`), keeping everything else.
pub fn edit_team_fallback(text: &str, value: &str) -> Result<String, String> {
    if !TEAM_FALLBACKS.contains(&value) {
        return Err(format!("local_fallback must be sonnet, opus, haiku or inherit, not '{value}'"));
    }
    let mut d = load_team_for_edit(text)?;
    d.fallback = value.to_string();
    Ok(render_team(&d))
}

fn parse_context_tokens(value: &str) -> Result<u32, String> {
    value
        .parse::<u32>()
        .ok()
        .filter(|n| CONTEXT_TOKENS_RANGE.contains(n) && n.to_string() == value)
        .ok_or_else(|| format!("context_tokens must be a whole number from 16384 to 262144, not '{value}'"))
}

/// Sets `context_tokens` (16384..=262144), keeping everything else.
pub fn edit_team_context_tokens(text: &str, value: &str) -> Result<String, String> {
    let n = parse_context_tokens(value)?;
    let mut d = load_team_for_edit(text)?;
    d.context_tokens = Some(n);
    Ok(render_team(&d))
}

fn check_team(i: usize, c: &Change, current: &Snapshot) -> Option<FieldError> {
    if !c.project.is_empty() {
        return Some(err(
            i,
            "Team models are not tied to a project.",
            "โมเดลของทีมไม่ผูกกับโปรเจกต์",
        ));
    }
    if c.field == "local_fallback" {
        return (!TEAM_FALLBACKS.contains(&c.new.as_str())).then(|| {
            err(
                i,
                format!("Local AI fallback must be sonnet, opus, haiku or inherit, not '{}'.", c.new),
                format!("โมเดลสำรองของ Local AI ต้องเป็น sonnet, opus, haiku หรือ inherit ไม่ใช่ '{}'", c.new),
            )
        });
    }
    if c.field == "context_tokens" {
        return parse_context_tokens(&c.new).err().map(|_| {
            err(
                i,
                format!("Context tokens must be a whole number from 16384 to 262144, not '{}'.", c.new),
                format!("context tokens ต้องเป็นจำนวนเต็มตั้งแต่ 16384 ถึง 262144 ไม่ใช่ '{}'", c.new),
            )
        });
    }
    if !MEMBER_IDS.contains(&c.field.as_str()) {
        return Some(err(
            i,
            format!("'{}' is not a UNO team member.", c.field),
            format!("'{}' ไม่ใช่สมาชิกทีม UNO", c.field),
        ));
    }
    if c.new != "auto" && !valid_team_value(&c.new) {
        return Some(err(
            i,
            format!("Model must be auto, inherit, opus, sonnet, haiku or local:<Name> (not claude…), not '{}'.", c.new),
            format!("โมเดลต้องเป็น auto, inherit, opus, sonnet, haiku หรือ local:<ชื่อ> (ห้ามขึ้นต้นด้วย claude) ไม่ใช่ '{}'", c.new),
        ));
    }
    // A model the launcher saw without tool calling cannot run a member: refused here, not only greyed out
    // in the page. A name the state does not list stays allowed (LiteLLM's own fallback answers for it).
    let tool_less = c.new.strip_prefix("local:").and_then(|n| current.local_ai.as_ref()?.models.iter().find(|m| m.name == n && !m.tools));
    if let Some(m) = tool_less {
        return Some(err(
            i,
            format!("Local AI model '{}' cannot use tools, so a team member cannot run on it.", m.name),
            format!("โมเดล Local AI '{}' เรียกเครื่องมือไม่ได้ สมาชิกทีมจึงใช้ไม่ได้", m.name),
        ));
    }
    None
}

/// Applies the whole set in memory on top of `current`, then checks the rules that span fields
/// (sensitive tier caps at L2) on the result. Each refusal names the change that caused it.
pub fn validate(changes: &[Change], current: &Snapshot) -> Vec<FieldError> {
    let mut reg: BTreeMap<String, RegistryEntry> =
        current.registry.iter().map(|e| (e.name.clone(), e.clone())).collect();
    let mut preview = current.preview.clone();
    let mut zones = current.zones.clone();
    let mut touched: BTreeMap<String, usize> = BTreeMap::new();
    let mut errors = Vec::new();

    for (i, c) in changes.iter().enumerate() {
        let missing = |what: &str| {
            err(
                i,
                format!("Project '{}' has no {what}.", c.project),
                format!("โปรเจกต์ '{}' ไม่มี {what}", c.project),
            )
        };
        let found = match c.file {
            SettingFile::Registry => match reg.get_mut(&c.project) {
                None => Some(missing("registry entry")),
                Some(e) => {
                    let bad = check_registry(i, c, e);
                    if bad.is_none() && (c.field == "tier" || c.field == "autonomy") {
                        touched.insert(c.project.clone(), i);
                    }
                    bad
                }
            },
            SettingFile::Preview => match preview.get_mut(&c.project) {
                None => Some(missing("## Preview section")),
                Some(m) => check_preview(i, c, m),
            },
            SettingFile::Zones => match zones.get_mut(&c.project) {
                None => Some(missing(".uno/zones file")),
                Some(z) => check_zone(i, c, z),
            },
            SettingFile::Team => check_team(i, c, current),
        };
        errors.extend(found);
    }
    for (project, i) in touched {
        let e = &reg[&project];
        if e.tier == "sensitive" && e.autonomy == "L3" {
            errors.push(err(
                i,
                format!("'{project}' is sensitive: autonomy can be L1 or L2, not L3."),
                format!("'{project}' เป็นระดับ sensitive: autonomy ได้แค่ L1 หรือ L2 ไม่ใช่ L3"),
            ));
        }
    }
    errors.sort_by_key(|e| e.index);
    errors
}

#[cfg(test)]
mod tests {
    use super::*;

    const REG: &str = "# UNO project registry.\n\nprojects:\n  - name: internal-wiki\n    repo: your-org/internal-wiki\n    owner: <name>\n    tier: internal          # open | internal | sensitive\n    wave: 1\n    autonomy: L1\n    plugins: [core]\n    onboarding: not-started # not-started | discovery\n    notes: \"\"\n\n  - name: patient-journey\n    repo: your-org/patient-journey\n    owner: <name>\n    tier: sensitive\n    wave: 2\n    autonomy: L1            # sensitive tier caps at L2\n    plugins: [core]          # tier rules live in core\n    notes: \"patient data in src/patients, HIS integration\"\n";

    const REAL_REG: &str = include_str!("../../../../../registry/projects.example.yaml");
    const REAL_PROFILE: &str =
        include_str!("../../../../../plugins/core/skills/onboard/templates/project-profile.md");
    const REAL_ZONES: &str = include_str!("../../../../../plugins/core/skills/onboard/templates/zones");

    fn diff_lines(a: &str, b: &str) -> Vec<(String, String)> {
        let (a, b): (Vec<_>, Vec<_>) = (a.split('\n').collect(), b.split('\n').collect());
        assert_eq!(a.len(), b.len(), "line count changed");
        a.iter().zip(b.iter()).filter(|(x, y)| x != y).map(|(x, y)| (x.to_string(), y.to_string())).collect()
    }

    #[test]
    fn registry_edit_changes_one_line_and_keeps_comments() {
        let out = edit_registry(REG, "internal-wiki", "autonomy", "L2").unwrap();
        assert_eq!(diff_lines(REG, &out), vec![("    autonomy: L1".into(), "    autonomy: L2".into())]);
        let out = edit_registry(REG, "patient-journey", "autonomy", "L2").unwrap();
        let d = diff_lines(REG, &out);
        assert_eq!(d.len(), 1);
        assert_eq!(d[0].1, "    autonomy: L2            # sensitive tier caps at L2");
        let out = edit_registry(REG, "internal-wiki", "tier", "sensitive").unwrap();
        let d = diff_lines(REG, &out);
        assert_eq!(d.len(), 1);
        assert!(d[0].1.starts_with("    tier: sensitive"), "{:?}", d);
        assert!(d[0].1.ends_with("# open | internal | sensitive"));
        assert_eq!(d[0].1.find('#'), d[0].0.find('#'), "comment column kept");
    }

    #[test]
    fn registry_edit_picks_the_exact_name() {
        let t = "projects:\n  - name: alpha-2\n    wave: 5\n  - name: \"alpha\" # first\n    wave: 1\n  - name: alpha-3\n    wave: 7\n";
        let out = edit_registry(t, "alpha", "wave", "2").unwrap();
        assert_eq!(diff_lines(t, &out), vec![("    wave: 1".into(), "    wave: 2".into())]);
    }

    #[test]
    fn registry_missing_key_is_added_at_block_end() {
        let t = "projects:\n  - name: a\n    wave: 1\n\n  - name: b\n    wave: 3\n";
        let out = edit_registry(t, "a", "notes", "hello").unwrap();
        assert_eq!(out, "projects:\n  - name: a\n    wave: 1\n    notes: hello\n\n  - name: b\n    wave: 3\n");
        let out = edit_registry(t, "b", "notes", "x").unwrap();
        assert_eq!(out, "projects:\n  - name: a\n    wave: 1\n\n  - name: b\n    wave: 3\n    notes: x\n");
    }

    #[test]
    fn registry_unknown_project_is_an_error() {
        assert!(edit_registry(REG, "nope", "wave", "1").is_err());
        assert!(edit_registry(REG, "internal", "wave", "1").is_err());
    }

    #[test]
    fn registry_values_with_colon_or_hash_are_quoted() {
        let out = edit_registry(REG, "internal-wiki", "notes", "a: b # c").unwrap();
        assert!(out.contains("    notes: \"a: b # c\"\n"), "{out}");
        let out = edit_registry(REG, "internal-wiki", "notes", "say \"hi\" \\ : x").unwrap();
        assert!(out.contains("    notes: \"say \\\"hi\\\" \\\\ : x\"\n"), "{out}");
        let out = edit_registry(REG, "internal-wiki", "owner", " Somchai ").unwrap();
        assert!(out.contains("    owner: \" Somchai \"\n"));
        assert!(edit_registry(REG, "internal-wiki", "notes", "a\nb").is_err());
        // round trip through read_registry
        let out = edit_registry(REG, "internal-wiki", "notes", "a: b # c").unwrap();
        let e = read_registry(&out);
        assert_eq!(e[0].notes, "a: b # c");
    }

    const PROFILE: &str = "# Profile\n\n## 3. Build\n- Run: not here\n\n## Preview\n<!-- c -->\n- Run: npm run dev\n- Allowed hosts: a.test, b.test\n- Data: none   <!-- none | fake. -->\n- Login: x\n\n## Display\n- Run: also not here\n";

    #[test]
    fn preview_edit_touches_only_the_preview_section() {
        let out = edit_preview(PROFILE, "Run", "npm run dev:uat").unwrap();
        assert_eq!(diff_lines(PROFILE, &out), vec![("- Run: npm run dev".into(), "- Run: npm run dev:uat".into())]);
        let out = edit_preview(PROFILE, "Data", "fake").unwrap();
        assert_eq!(
            diff_lines(PROFILE, &out),
            vec![("- Data: none   <!-- none | fake. -->".into(), "- Data: fake   <!-- none | fake. -->".into())]
        );
        let out = edit_preview(PROFILE, "Health", "localhost:3000").unwrap();
        assert!(out.contains("- Login: x\n- Health: localhost:3000\n\n## Display"), "{out}");
        assert!(edit_preview("# no preview\n- Run: x\n", "Run", "y").is_err());
        assert!(edit_preview(PROFILE, "Login", "y").is_err());
        assert!(edit_preview(PROFILE, "Run", "a\nb").is_err());
    }

    #[test]
    fn zones_add_and_remove_keep_comments() {
        let t = "# head\n\n[forbidden]\n.env\nsecrets/**\n# example:\n# src/x/**\n\n[review]\n**/auth/**\n";
        let out = edit_zones(t, "forbidden", None, Some("src/patients/**")).unwrap();
        assert_eq!(
            out,
            "# head\n\n[forbidden]\n.env\nsecrets/**\nsrc/patients/**\n# example:\n# src/x/**\n\n[review]\n**/auth/**\n"
        );
        let out = edit_zones(t, "forbidden", Some("secrets/**"), None).unwrap();
        assert_eq!(out, "# head\n\n[forbidden]\n.env\n# example:\n# src/x/**\n\n[review]\n**/auth/**\n");
        let out = edit_zones(t, "review", None, Some("a/**")).unwrap();
        assert!(out.ends_with("[review]\n**/auth/**\na/**\n"), "{out}");
        assert!(edit_zones(t, "forbidden", Some("nope"), None).is_err());
        assert!(edit_zones(t, "forbidden", None, Some(".env")).is_err());
        assert!(edit_zones(t, "other", None, Some("x")).is_err());
        let real = edit_zones(REAL_ZONES, "forbidden", Some(".uno/zones"), None);
        assert!(real.is_err());
    }

    /// Read like guard_zones.load_zones: lines stripped, headers trimmed and lowercased,
    /// repeated sections merged, unknown sections skipped (M3).
    const MESSY_ZONES: &str = "# top\n  [ Forbidden ]  \n  .env  \n\t.uno/zones\n\n[review]\n**/auth/**\n[other]\nnot-a-zone\n[FORBIDDEN]\nsecrets/**\n[x\n  # note\n";

    #[test]
    fn zones_are_read_like_the_hook() {
        let (f, r) = read_zones(MESSY_ZONES);
        assert_eq!(f, [".env", ".uno/zones", "secrets/**", "[x"]);
        assert_eq!(r, ["**/auth/**"]);
    }

    #[test]
    fn zones_edits_find_lines_in_any_copy_of_the_section() {
        let out = edit_zones(MESSY_ZONES, "forbidden", Some("secrets/**"), None).unwrap();
        assert_eq!(read_zones(&out).0, [".env", ".uno/zones", "[x"]);
        let out = edit_zones(MESSY_ZONES, "forbidden", Some(".env"), None).unwrap();
        assert!(!out.contains(".env"), "the indented line is removed: {out}");
        assert!(edit_zones(MESSY_ZONES, "forbidden", None, Some("secrets/**")).is_err(), "already in the second copy");
        assert!(edit_zones(MESSY_ZONES, "forbidden", Some(".uno/zones"), None).is_err(), "protected, even indented");
        assert!(edit_zones(MESSY_ZONES, "forbidden", Some(" .uno/zones "), None).is_err());
        let out = edit_zones(MESSY_ZONES, "review", None, Some("a/**")).unwrap();
        assert_eq!(read_zones(&out).1, ["**/auth/**", "a/**"]);
        let out = edit_zones(MESSY_ZONES, "forbidden", None, Some("b/**")).unwrap();
        assert!(read_zones(&out).0.contains(&"b/**".to_string()), "{out}");
    }

    #[test]
    fn protected_lines_compare_trimmed_text() {
        let mut s = snap();
        s.zones.insert("internal-wiki".into(), read_zones(MESSY_ZONES));
        let z = |old: &str| ch(SettingFile::Zones, "internal-wiki", "forbidden", old, "", Some(old));
        assert!(!validate(&[z(" .uno/zones ")], &s).is_empty());
        assert!(!validate(&[z(".uno/zones\t")], &s).is_empty());
        assert!(validate(&[z("secrets/**")], &s).is_empty());
        // even a list that kept the spaces never lets a protected line go
        s.zones.insert("internal-wiki".into(), (vec![" .uno/zones".into(), ".uno/audit.log\t".into()], vec![]));
        assert!(!validate(&[z(" .uno/zones")], &s).is_empty());
        assert!(!validate(&[z(".uno/audit.log\t")], &s).is_empty());
    }

    fn snap() -> Snapshot {
        let mut s = Snapshot { registry: read_registry(REG), ..Default::default() };
        s.preview.insert("internal-wiki".into(), read_preview(PROFILE).unwrap());
        s.zones.insert("internal-wiki".into(), read_zones(REAL_ZONES));
        s
    }

    fn ch(file: SettingFile, project: &str, field: &str, old: &str, new: &str, confirm: Option<&str>) -> Change {
        Change {
            file,
            project: project.into(),
            field: field.into(),
            old: old.into(),
            new: new.into(),
            confirm: confirm.map(String::from),
        }
    }
    fn reg(project: &str, field: &str, new: &str) -> Change {
        ch(SettingFile::Registry, project, field, "", new, None)
    }
    fn ok(c: Vec<Change>) -> bool {
        validate(&c, &snap()).is_empty()
    }

    #[test]
    fn rules_refuse_bad_values() {
        assert!(ok(vec![reg("internal-wiki", "tier", "open")]));
        assert!(!ok(vec![reg("internal-wiki", "tier", "secret")]));
        assert!(ok(vec![reg("internal-wiki", "autonomy", "L3")]));
        assert!(!ok(vec![reg("internal-wiki", "autonomy", "L4")]));
        assert!(ok(vec![reg("internal-wiki", "wave", "9")]));
        assert!(!ok(vec![reg("internal-wiki", "wave", "0")]));
        assert!(!ok(vec![reg("internal-wiki", "wave", "10")]));
        assert!(!ok(vec![reg("internal-wiki", "wave", "x")]));
        assert!(ok(vec![reg("internal-wiki", "onboarding", "review")]));
        assert!(!ok(vec![reg("internal-wiki", "onboarding", "finished")]));
        assert!(ok(vec![reg("internal-wiki", "owner", &"a".repeat(200))]));
        assert!(!ok(vec![reg("internal-wiki", "owner", &"a".repeat(201))]));
        assert!(!ok(vec![reg("internal-wiki", "notes", "a\nb")]));
        assert!(!ok(vec![reg("internal-wiki", "repo", "x")]));
        assert!(!ok(vec![reg("ghost", "wave", "1")]));
        // sensitive caps at L2
        assert!(!ok(vec![reg("patient-journey", "autonomy", "L3")]));
        assert!(ok(vec![reg("patient-journey", "autonomy", "L2")]));
        // tier -> sensitive with autonomy L3 needs autonomy lowered in the same set
        let mut s = snap();
        s.registry[0].autonomy = "L3".into();
        assert!(!validate(&[reg("internal-wiki", "tier", "sensitive")], &s).is_empty());
        let set = [reg("internal-wiki", "tier", "sensitive"), reg("internal-wiki", "autonomy", "L2")];
        assert!(validate(&set, &s).is_empty());
        // error index points at the offending change; every error is bilingual
        let errs = validate(&[reg("internal-wiki", "wave", "2"), reg("internal-wiki", "wave", "0")], &s);
        assert_eq!(errs.len(), 1);
        assert_eq!(errs[0].index, 1);
        assert!(!errs[0].en.is_empty() && !errs[0].th.is_empty());
        assert!(errs[0].th.chars().any(|c| ('\u{0E00}'..='\u{0E7F}').contains(&c)));
    }

    #[test]
    fn preview_rules() {
        let p = |f: &str, v: &str| ch(SettingFile::Preview, "internal-wiki", f, "", v, None);
        assert!(ok(vec![p("Allowed hosts", "localhost:5173, his-uat.example.org")]));
        assert!(!ok(vec![p("Allowed hosts", "localhost, example.com")]));
        assert!(ok(vec![p("Health", "http://localhost:3000")]));
        assert!(!ok(vec![p("Health", "prod.example.org")]));
        assert!(ok(vec![p("Health", "http://127.0.0.1:9/health")]));
        assert!(ok(vec![p("Health", "https://uat.example.org/healthz")]));
        assert!(!ok(vec![p("Health", "http://prod.example.org/health")]));
        assert!(!ok(vec![p("Health", "ftp://dev.example.org/x")]));
        assert!(ok(vec![p("Allowed hosts", "a.test, b.test")]));
        assert!(ok(vec![p("Allowed hosts", "none")]));
        assert!(ok(vec![p("Health", "None")]));
        assert!(!ok(vec![p("Allowed hosts", "none, localhost")]));
        assert!(!ok(vec![p("Health", "localhost none")]));
        // notes in brackets are refused in a new value (I1): the browser guard does not drop them
        assert!(!ok(vec![p("Allowed hosts", "`a.test` (the UAT api) b.test")]));
        assert!(ok(vec![p("Allowed hosts", "`a.test`, b.test")]));
        assert!(!ok(vec![p("Health", "localhost:3000 prod.example.org")]));
        assert!(ok(vec![p("Run", "npm run dev")]));
        assert!(!ok(vec![p("Run", "a\nb")]));
        assert!(!ok(vec![p("Login", "x")]));
        assert!(!ok(vec![p("Data", "real")]));
        assert!(!ok(vec![ch(SettingFile::Preview, "ghost", "Run", "", "x", None)]));
    }

    #[test]
    fn host_values_are_split_like_the_browser_guard() {
        let p = |f: &str, v: &str| ch(SettingFile::Preview, "internal-wiki", f, "", v, None);
        // guard_browser reads every token of this line, prod.example.com included
        assert!(!ok(vec![p("Allowed hosts", "dev.test ( prod.example.com")]));
        assert!(!ok(vec![p("Allowed hosts", "dev.test <prod.example.com>")]));
        assert!(!ok(vec![p("Allowed hosts", "dev.test ) prod.example.com")]));
        assert!(!ok(vec![p("Health", "http://localhost:3000 (prod.example.com)")]));
        assert!(!ok(vec![p("Allowed hosts", "dev.test\tprod.example.com")]), "tabs split too");
        assert!(ok(vec![p("Allowed hosts", "dev.test\tlocalhost:5173,,uat.example.org")]));
        assert!(ok(vec![p("Allowed hosts", " NONE ")]));
        assert!(!ok(vec![p("Allowed hosts", "none none")]));
    }

    #[test]
    fn hosts() {
        for h in ["localhost:5173", "http://127.0.0.1:9", "app.test", "his-uat.example.org", "staging.alpha.example.com", "http://127.0.0.1:9/health", "https://uat.example.org/healthz", "localhost", "https://x.localhost"] {
            assert!(host_allowed(h), "{h}");
        }
        for h in ["example.com", "prod.example.org", "10.0.0.5", "ftp://dev.example.org", "uatx.example.org", "", "dev.example.org:99999", "dev.example.org:", "dev..org", "ftp://dev.example.org/x", "http://prod.example.org/health"] {
            assert!(!host_allowed(h), "{h}");
        }
    }

    #[test]
    fn zones_protected_lines_never_leave_forbidden() {
        let z = |f: &str, old: &str, new: &str, c: Option<&str>| ch(SettingFile::Zones, "internal-wiki", f, old, new, c);
        assert!(!ok(vec![z("forbidden", ".uno/zones", "", Some(".uno/zones"))]));
        assert!(!ok(vec![z("forbidden", ".uno/audit.log", "", Some(".uno/audit.log"))]));
        assert!(ok(vec![z("review", "**/auth/**", "", None)]));
        assert!(ok(vec![z("forbidden", "", "src/patients/**", None)]));
        assert!(!ok(vec![z("forbidden", "", "/abs", None)]));
        assert!(!ok(vec![z("forbidden", "", "a/../b", None)]));
        assert!(!ok(vec![z("forbidden", "", " pad", None)]));
        assert!(!ok(vec![z("forbidden", "", "pad ", None)]));
        assert!(!ok(vec![z("forbidden", "", ".env", None)]), "duplicate");
        assert!(!ok(vec![z("other", "", "x", None)]));
        assert!(!ok(vec![z("forbidden", "", "", None)]));
    }

    #[test]
    fn forbidden_removal_needs_confirm() {
        let z = |c: Option<&str>| ch(SettingFile::Zones, "internal-wiki", "forbidden", ".env", "", c);
        assert!(!ok(vec![z(None)]));
        assert!(!ok(vec![z(Some("nope"))]));
        assert!(ok(vec![z(Some(".env"))]));
    }

    #[test]
    fn fake_data_needs_project_name() {
        let d = |c: Option<&str>| ch(SettingFile::Preview, "internal-wiki", "Data", "none", "fake", c);
        assert!(!ok(vec![d(None)]));
        assert!(!ok(vec![d(Some("other"))]));
        assert!(ok(vec![d(Some("internal-wiki"))]));
        assert!(ok(vec![ch(SettingFile::Preview, "internal-wiki", "Data", "fake", "none", None)]));
    }

    #[test]
    fn real_files() {
        let e = read_registry(REAL_REG);
        assert_eq!(e.len(), 2);
        assert_eq!((e[1].name.as_str(), e[1].tier.as_str(), e[1].wave.as_str(), e[1].autonomy.as_str()), ("patient-journey", "sensitive", "2", "L1"));
        assert_eq!(e[0].notes, "");
        assert_eq!(e[1].onboarding, "not-started");
        let out = edit_registry(REAL_REG, "internal-wiki", "autonomy", "L2").unwrap();
        assert_eq!(diff_lines(REAL_REG, &out).len(), 1);

        let p = read_preview(REAL_PROFILE).unwrap();
        assert_eq!(p.get("Data").map(String::as_str), Some("none"));
        assert!(p.contains_key("Allowed hosts") && p.contains_key("Run") && p.contains_key("Health"));
        let out = edit_preview(REAL_PROFILE, "Data", "fake").unwrap();
        let d = diff_lines(REAL_PROFILE, &out);
        assert_eq!(d.len(), 1);
        assert!(d[0].1.starts_with("- Data: fake   <!-- none | fake."), "{:?}", d);
        assert!(read_preview("# x\n").is_none());

        let (f, r) = read_zones(REAL_ZONES);
        assert!(f.contains(&".uno/zones".to_string()) && f.contains(&".env".to_string()));
        assert!(!f.iter().any(|l| l.starts_with('#')));
        assert!(r.contains(&"**/migrations/**".to_string()));
        let out = edit_zones(REAL_ZONES, "forbidden", None, Some("src/patients/**")).unwrap();
        assert_eq!(out.lines().count(), REAL_ZONES.lines().count() + 1);
        assert!(out.contains("**/*.tfvars\nsrc/patients/**\n# vendor-maintained"), "{out}");
    }

    const TEAM_CANON: &str = "{\n  \"local_fallback\": \"sonnet\",\n  \"members\": {\n    \"security-reviewer\": \"opus\",\n    \"test-writer\": \"sonnet\"\n  },\n  \"version\": 2\n}\n";

    fn m(pairs: &[(&str, &str)]) -> BTreeMap<String, String> {
        pairs.iter().map(|(k, v)| (k.to_string(), v.to_string())).collect()
    }

    #[test]
    fn team_edit_is_canonical_and_sorted() {
        let a = edit_team("", "test-writer", "sonnet").unwrap();
        let b = edit_team(&a, "security-reviewer", "opus").unwrap();
        assert_eq!(b, TEAM_CANON);
        assert_eq!(edit_team(&b, "test-writer", "sonnet").unwrap(), TEAM_CANON);
        let messy = "{ \"version\":1, \"members\":{\"test-writer\":\"haiku\",\"security-reviewer\":\"opus\"} }";
        assert_eq!(edit_team(messy, "test-writer", "sonnet").unwrap(), TEAM_CANON);
        assert_eq!(read_team(&b), (m(&[("security-reviewer", "opus"), ("test-writer", "sonnet")]), "sonnet".to_string(), false));
    }

    #[test]
    fn team_fixture_is_what_the_editor_writes() {
        let path = concat!(env!("CARGO_MANIFEST_DIR"), "/../../tests/fixtures/team-models.json");
        assert_eq!(std::fs::read_to_string(path).unwrap(), TEAM_CANON);
    }

    #[test]
    fn auto_removes_a_member() {
        let t = edit_team(TEAM_CANON, "test-writer", "auto").unwrap();
        assert_eq!(read_team(&t).0.keys().collect::<Vec<_>>(), ["security-reviewer"]);
        assert!(!t.contains("test-writer"));
    }

    #[test]
    fn last_auto_keeps_an_empty_members_map() {
        let t = edit_team("", "developer", "inherit").unwrap();
        let t = edit_team(&t, "developer", "auto").unwrap();
        assert_eq!(t, "{\n  \"local_fallback\": \"sonnet\",\n  \"members\": {},\n  \"version\": 2\n}\n");
        assert_eq!(read_team(&t), (BTreeMap::new(), "sonnet".to_string(), false));
        assert_eq!(edit_team("", "developer", "auto").unwrap(), t);
    }

    #[test]
    fn read_team_drops_bad_entries() {
        let text = r#"{"version":1,"members":{"architect":"opus","ghost":"opus","developer":"gpt","doc-writer":7,"test-writer":"auto","ui-designer":"inherit","note":{"x":[1,2]}}}"#;
        let (members, _, bad) = read_team(text);
        assert!(!bad);
        assert_eq!(members.into_iter().collect::<Vec<_>>(), [("architect".into(), "opus".into()), ("ui-designer".into(), "inherit".into())]);
    }

    #[test]
    fn read_team_flags_a_wrong_shape() {
        for text in ["", "not json", "[]", r#"{"version":1}"#, r#"{"members":[]}"#, r#"{"members":"opus"}"#, r#"{"members":{}} trailing"#, r#"{"members":{"a":"#] {
            assert_eq!(read_team(text), (BTreeMap::new(), "sonnet".to_string(), true), "{text:?}");
        }
        assert!(edit_team("not json", "developer", "opus").is_err());
    }

    #[test]
    fn v1_file_reads_and_writes_back_as_v2() {
        let v1 = r#"{"version":1,"members":{"architect":"opus","developer":"inherit"}}"#;
        assert!(!team_is_newer(v1));
        assert_eq!(read_team(v1), (m(&[("architect", "opus"), ("developer", "inherit")]), "sonnet".to_string(), false));
        let out = edit_team(v1, "test-writer", "haiku").unwrap();
        assert_eq!(
            out,
            "{\n  \"local_fallback\": \"sonnet\",\n  \"members\": {\n    \"architect\": \"opus\",\n    \"developer\": \"inherit\",\n    \"test-writer\": \"haiku\"\n  },\n  \"version\": 2\n}\n"
        );
        assert!(!team_is_newer(&out), "v2 is current");
        assert_eq!(edit_team("", "developer", "opus").unwrap().matches("\"version\": 2").count(), 1);
    }

    #[test]
    fn local_ai_value_is_accepted_and_canonical() {
        let t = edit_team("", "developer", "local:Elysium").unwrap();
        assert_eq!(
            t,
            "{\n  \"local_fallback\": \"sonnet\",\n  \"members\": {\n    \"developer\": \"local:Elysium\"\n  },\n  \"version\": 2\n}\n"
        );
        assert_eq!(read_team(&t).0, m(&[("developer", "local:Elysium")]));
        assert_eq!(edit_team(&t, "developer", "local:Elysium").unwrap(), t);
        for name in ["Transcendence", "Genesis", "Aether", "qwen3.5:35b-a3b", "a/b_c-d.e:f", "claud", "notclaude"] {
            let v = format!("local:{name}");
            assert!(edit_team("", "architect", &v).is_ok(), "{v}");
        }
        assert!(edit_team(&t, "developer", "auto").unwrap().contains("\"members\": {}"));
        let t = |new: &str| ch(SettingFile::Team, "", "developer", "", new, None);
        assert!(ok(vec![t("local:Genesis")]));
    }

    #[test]
    fn local_ai_claude_prefix_and_bad_chars_refused() {
        let long = format!("local:{}", "a".repeat(101));
        let bad = ["local:", "local:claude", "local:Claude-opus", "local:CLAUDE", "local:a b", "local:a\"b", "local:a\\b", "local:é", "local:a;b", "Local:Genesis", "local:local:\n", long.as_str()];
        for v in bad {
            assert!(edit_team("", "developer", v).is_err(), "{v:?}");
            assert!(!ok(vec![ch(SettingFile::Team, "", "developer", "", v, None)]), "{v:?}");
        }
        assert!(edit_team("", "developer", &format!("local:{}", "a".repeat(100))).is_ok());
        // a hand-edited file with a bad Local AI value drops just that entry
        let text = r#"{"version":2,"members":{"architect":"local:claude-x","developer":"local:Aether","doc-writer":"local:a b"}}"#;
        assert_eq!(read_team(text), (m(&[("developer", "local:Aether")]), "sonnet".to_string(), false));
    }

    #[test]
    fn claude_alias_is_not_a_local_ai_name() {
        for v in ["local:opus", "local:sonnet", "local:haiku", "local:Opus", "local:SONNET", "local:Haiku"] {
            assert!(edit_team("", "developer", v).is_err(), "{v}");
            assert!(!ok(vec![ch(SettingFile::Team, "", "developer", "", v, None)]), "{v}");
        }
        for v in ["local:opus2", "local:sonnet-local", "local:haiku.x", "local:my-opus"] {
            assert!(edit_team("", "developer", v).is_ok(), "{v}");
        }
        let text = r#"{"version":2,"members":{"architect":"local:Opus","developer":"local:Aether"}}"#;
        assert_eq!(read_team(text), (m(&[("developer", "local:Aether")]), "sonnet".to_string(), false));
        let state = r#"{"version":1,"up":true,"models":[{"name":"haiku","model":"m","tools":true},{"name":"Genesis","model":"m","tools":true}]}"#;
        let names: Vec<String> = read_local_ai(state).unwrap().models.into_iter().map(|x| x.name).collect();
        assert_eq!(names, vec!["Genesis".to_string()]);
    }

    #[test]
    fn non_canonical_numbers_make_the_file_unreadable_like_python() {
        // Python's json module refuses `+32768` and `032768`, so the whole file reads as wrong-shape there;
        // the Rust reader must agree instead of reading 32768.
        for n in ["+32768", "032768", "00", "1.", ".5", "0x10", "1e", "--1", "inf"] {
            let text = format!(r#"{{"version":2,"context_tokens":{n},"members":{{"architect":"opus"}}}}"#);
            assert_eq!(read_team(&text), (BTreeMap::new(), "sonnet".to_string(), true), "{n}");
            assert_eq!(read_team_context_tokens(&text), 65536, "{n}");
            assert!(edit_team(&text, "developer", "opus").is_err(), "{n}");
        }
        for (n, want) in [("32768", 32768), ("-0", 65536), ("32768.0", 65536), ("3.2768e4", 65536), ("1E5", 65536)] {
            let text = format!(r#"{{"version":2,"context_tokens":{n},"members":{{"architect":"opus"}}}}"#);
            assert_eq!(read_team(&text).0, m(&[("architect", "opus")]), "{n}");
            assert_eq!(read_team_context_tokens(&text), want, "{n}");
        }
    }

    #[test]
    fn fallback_defaults_to_sonnet_and_edits() {
        assert_eq!(read_team(r#"{"version":2,"members":{}}"#).1, "sonnet");
        for v in ["sonnet", "opus", "haiku", "inherit"] {
            let t = edit_team_fallback("", v).unwrap();
            assert!(t.contains(&format!("\"local_fallback\": \"{v}\"")), "{t}");
            assert_eq!(read_team(&t), (BTreeMap::new(), v.to_string(), false));
        }
        let with_pin = edit_team("", "developer", "local:Elysium").unwrap();
        let t = edit_team_fallback(&with_pin, "haiku").unwrap();
        assert_eq!(read_team(&t), (m(&[("developer", "local:Elysium")]), "haiku".to_string(), false));
        // editing a member keeps the fallback
        assert_eq!(read_team(&edit_team(&t, "architect", "opus").unwrap()).1, "haiku");
        for bad in ["", "auto", "gpt-4", "local:Genesis", "Sonnet"] {
            assert!(edit_team_fallback("", bad).is_err(), "{bad:?}");
            assert!(!ok(vec![ch(SettingFile::Team, "", "local_fallback", "", bad, None)]), "{bad:?}");
        }
        for v in ["sonnet", "opus", "haiku", "inherit"] {
            assert!(ok(vec![ch(SettingFile::Team, "", "local_fallback", "", v, None)]), "{v}");
        }
        assert!(!ok(vec![ch(SettingFile::Team, "internal-wiki", "local_fallback", "", "opus", None)]));
        assert!(edit_team_fallback("not json", "opus").is_err());
        // a bad fallback in the file is ignored, the rest is kept
        assert_eq!(read_team(r#"{"version":2,"local_fallback":"gpt","members":{"architect":"opus"}}"#), (m(&[("architect", "opus")]), "sonnet".to_string(), false));
        assert_eq!(read_team(r#"{"version":2,"local_fallback":7,"members":{}}"#).1, "sonnet");
    }

    #[test]
    fn context_tokens_defaults_edits_and_ignores_bad_values() {
        assert_eq!(read_team_context_tokens(r#"{"version":2,"members":{}}"#), 65536);
        assert_eq!(read_team_context_tokens(""), 65536);
        assert_eq!(read_team_context_tokens(r#"{"version":2,"context_tokens":32768,"members":{}}"#), 32768);
        for (text, want) in [
            (r#"{"version":2,"context_tokens":16383,"members":{"architect":"opus"}}"#, 65536),
            (r#"{"version":2,"context_tokens":262145,"members":{"architect":"opus"}}"#, 65536),
            (r#"{"version":2,"context_tokens":"32768","members":{"architect":"opus"}}"#, 65536),
            (r#"{"version":2,"context_tokens":1.5,"members":{"architect":"opus"}}"#, 65536),
            (r#"{"version":2,"context_tokens":16384,"members":{"architect":"opus"}}"#, 16384),
            (r#"{"version":2,"context_tokens":262144,"members":{"architect":"opus"}}"#, 262144),
        ] {
            assert_eq!(read_team_context_tokens(text), want, "{text}");
            let (members, _, bad) = read_team(text);
            assert!(!bad && members.len() == 1, "{text}: the rest is kept");
        }
        let t = edit_team_context_tokens("", "131072").unwrap();
        assert!(t.contains("\"context_tokens\": 131072"), "{t}");
        assert_eq!(read_team_context_tokens(&t), 131072);
        // every other edit keeps it, keys stay sorted
        let t2 = edit_team(&t, "developer", "local:Elysium").unwrap();
        assert_eq!(read_team_context_tokens(&t2), 131072);
        assert!(t2.find("context_tokens").unwrap() < t2.find("local_fallback").unwrap());
        assert_eq!(read_team_context_tokens(&edit_team_fallback(&t2, "opus").unwrap()), 131072);
        for bad in ["16383", "262145", "abc", "", "1.5", "-1", "65536 "] {
            assert!(edit_team_context_tokens("", bad).is_err(), "{bad:?}");
            assert!(!ok(vec![ch(SettingFile::Team, "", "context_tokens", "", bad, None)]), "{bad:?}");
        }
        assert!(ok(vec![ch(SettingFile::Team, "", "context_tokens", "", "65536", None)]));
        assert!(!ok(vec![ch(SettingFile::Team, "x", "context_tokens", "", "65536", None)]));
    }

    #[test]
    fn newer_version_is_read_only() {
        let v3 = r#"{"version":3,"members":{"architect":"opus"}}"#;
        assert!(team_is_newer(v3));
        assert!(team_is_newer(r#"{"version":"1","members":{}}"#));
        assert!(team_is_newer(r#"{"members":{},"version":1.5}"#));
        assert!(!team_is_newer(r#"{"version":1,"members":{}}"#));
        assert!(!team_is_newer(r#"{"version":2,"members":{}}"#));
        assert!(!team_is_newer(r#"{"members":{}}"#), "no version = v1");
        assert!(!team_is_newer("not json") && !team_is_newer(""));
        // still readable, flagged apart from "unreadable"
        assert_eq!(read_team(v3), (m(&[("architect", "opus")]), "sonnet".to_string(), false));
        let e = edit_team(v3, "developer", "opus").unwrap_err();
        assert!(e.contains("newer version") && e.contains("update uno-report") && e.contains("เวอร์ชันใหม่กว่า"), "{e}");
        assert!(edit_team(v3, "architect", "auto").is_err(), "never downgrade");
        assert!(edit_team_fallback(v3, "opus").is_err());
        assert!(edit_team_context_tokens(v3, "32768").is_err());
        assert!(edit_team(r#"{"version":1,"members":{}}"#, "developer", "opus").is_ok());
        assert!(edit_team(r#"{"version":2,"members":{}}"#, "developer", "opus").is_ok());
    }

    #[test]
    fn team_rules_refuse_unknown_ids_and_values() {
        let t = |project: &str, field: &str, new: &str| ch(SettingFile::Team, project, field, "", new, None);
        for v in ["auto", "inherit", "opus", "sonnet", "haiku"] {
            assert!(ok(vec![t("", "developer", v)]), "{v}");
        }
        for id in MEMBER_IDS {
            assert!(ok(vec![t("", id, "opus")]), "{id}");
        }
        assert!(!ok(vec![t("", "uno", "opus")]));
        assert!(!ok(vec![t("", "developer", "gpt-4")]));
        assert!(!ok(vec![t("", "developer", "")]));
        assert!(!ok(vec![t("internal-wiki", "developer", "opus")]));
        assert!(edit_team("", "uno", "opus").is_err());
        assert!(edit_team("", "developer", "gpt-4").is_err());
    }

    #[test]
    fn linked_is_read_as_a_flow_list_and_cannot_be_edited() {
        let reg = "projects:\n  - name: a\n    onboarding: done\n    linked: [b, c-d]  # x\n    notes: \"\"\n  - name: b\n    linked: []\n  - name: c\n    linked:\n      - a\n  - name: d\n    linked: [zed, ok, Bad, a b, a.b, ../x, ok]\n  - name: e\n";
        let got: Vec<Vec<String>> = read_registry(reg).into_iter().map(|e| e.linked).collect();
        assert_eq!(got, vec![vec!["b".to_string(), "c-d".to_string()], vec![], vec![], vec!["Bad".to_string(), "ok".to_string(), "zed".to_string()], vec![]]);
        let snap = Snapshot { registry: read_registry(reg), ..Default::default() };
        let ch = Change { file: SettingFile::Registry, project: "a".into(), field: "linked".into(), old: "[b, c-d]".into(), new: "[]".into(), confirm: None };
        let e = validate(&[ch], &snap);
        assert_eq!(e.len(), 1);
        assert!(e[0].en.contains("/core:link") && e[0].th.contains("/core:link"), "{e:?}");
    }
    const STATE: &str = r#"{"version":1,"up":true,"models":[{"name":"Genesis","model":"qwen4:35b-a3b","tools":true},{"name":"Elysium","model":"gemma:9b","tools":false},{"name":"claude-x","model":"m","tools":true},{"name":"bad name","model":"m","tools":true},{"name":"NoTools"}],"context_tokens":65536,"checked":"2026-12-17T03:04:05Z"}"#;

    #[test]
    fn local_ai_state_reads_sorted_and_drops_bad_entries() {
        let s = read_local_ai(STATE).unwrap();
        assert!(s.up);
        assert_eq!(s.checked, "2026-12-17T03:04:05Z");
        assert_eq!(s.context_tokens, 65536);
        assert_eq!(
            s.models,
            vec![
                LocalModel { name: "Elysium".into(), model: "gemma:9b".into(), tools: false },
                LocalModel { name: "Genesis".into(), model: "qwen4:35b-a3b".into(), tools: true },
            ]
        );
        assert_eq!(read_local_ai(r#"{"version":1,"up":false,"models":[]}"#).unwrap(), LocalAiState { up: false, models: vec![], context_tokens: 65536, checked: String::new() });
        for bad in ["", "{nope", "[]", r#"{"version":2,"up":true}"#, r#"{"up":true}"#, r#"{"version":1,"up":"yes"}"#, r#"{"version":1}"#] {
            assert_eq!(read_local_ai(bad), None, "{bad:?}");
        }
    }

    #[test]
    fn tool_less_local_model_is_refused_by_validate() {
        let snap = Snapshot { local_ai: read_local_ai(STATE), ..Default::default() };
        let t = |new: &str| ch(SettingFile::Team, "", "developer", "", new, None);
        let e = validate(&[t("local:Elysium")], &snap);
        assert_eq!(e.len(), 1, "{e:?}");
        assert!(e[0].en.contains("cannot use tools") && e[0].th.contains("เรียกเครื่องมือไม่ได้"), "{e:?}");
        assert!(validate(&[t("local:Genesis")], &snap).is_empty(), "a model with tools");
        assert!(validate(&[t("local:Gone")], &snap).is_empty(), "absent from the state stays saveable");
        assert!(validate(&[t("local:Elysium")], &Snapshot::default()).is_empty(), "no state file: nothing to check against");
        assert!(validate(&[t("auto"), t("opus")], &snap).is_empty());
    }
}
