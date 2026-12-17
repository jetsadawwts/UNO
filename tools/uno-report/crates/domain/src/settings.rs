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
    /// `linked: [a, b]` (v0.5.52), written by `/core:link`; read-only here. Anything but a flow list is no links.
    pub linked: Vec<String>,
}

/// Current values of every file, keyed by project name. A project missing from a map = file missing.
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct Snapshot {
    pub registry: Vec<RegistryEntry>,
    pub preview: BTreeMap<String, BTreeMap<String, String>>,
    pub zones: BTreeMap<String, (Vec<String>, Vec<String>)>,
    /// `team-models.json`: pinned members only (`id` → `inherit|opus|sonnet|haiku`).
    pub team: BTreeMap<String, String>,
    /// The file exists but cannot be read as `{"members": {...}}`: everyone is auto.
    pub team_error: bool,
    /// The file is readable but written by a newer uno-report (`version` is not 1): shown read-only.
    pub team_newer: bool,
}

/// The 12 UNO team agent ids, in alphabetical order.
pub const MEMBER_IDS: [&str; 12] = [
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
        let ok = n.chars().next().is_some_and(|c| c.is_ascii_lowercase() || c.is_ascii_digit())
            && n.chars().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == '-');
        if ok && !out.iter().any(|o| o == n) {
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
                if self.eat(b']').is_some() {
                    return Some(Json::Other);
                }
                loop {
                    self.value(depth + 1)?;
                    if self.eat(b',').is_none() {
                        self.eat(b']')?;
                        return Some(Json::Other);
                    }
                }
            }
            _ => {
                let start = self.i;
                while self.i < self.b.len() && !matches!(self.b[self.i], b',' | b'}' | b']') && !self.b[self.i].is_ascii_whitespace() {
                    self.i += 1;
                }
                let word = std::str::from_utf8(&self.b[start..self.i]).ok()?;
                if matches!(word, "true" | "false" | "null") {
                    return Some(Json::Other);
                }
                word.parse::<f64>().is_ok().then(|| Json::Num(word.to_string()))
            }
        }
    }
}

fn parse_json(text: &str) -> Option<Json> {
    let mut r = JsonReader { b: text.as_bytes(), i: 0 };
    let v = r.value(0)?;
    r.ws();
    (r.i == r.b.len()).then_some(v)
}

/// Pinned members from `team-models.json`. Entries with an unknown id or a value other than
/// `inherit|opus|sonnet|haiku` are dropped; a file that is not `{"members": {...}}` gives `(empty, true)`.
pub fn read_team(text: &str) -> (BTreeMap<String, String>, bool) {
    let Some(Json::Obj(top)) = parse_json(text) else { return (BTreeMap::new(), true) };
    let Some((_, Json::Obj(members))) = top.into_iter().rev().find(|(k, _)| k == "members") else {
        return (BTreeMap::new(), true);
    };
    let mut out = BTreeMap::new();
    for (k, v) in members {
        if let Json::Str(v) = v {
            if MEMBER_IDS.contains(&k.as_str()) && TEAM_PINS.contains(&v.as_str()) {
                out.insert(k, v);
            }
        }
    }
    (out, false)
}

/// A readable `team-models.json` whose top-level `version` is present and not the number 1: written
/// by a newer uno-report. It is read as is, never edited (an older binary must not downgrade it).
pub fn team_is_newer(text: &str) -> bool {
    let Some(Json::Obj(top)) = parse_json(text) else { return false };
    match top.into_iter().rev().find(|(k, _)| k == "version") {
        None => false,
        Some((_, Json::Num(n))) => n != "1",
        Some(_) => true,
    }
}

/// Sets (or, for `auto`, removes) one member's pin. Output is canonical: sorted keys, 2-space
/// indent, trailing newline. Empty text starts from an empty file; unreadable text is refused.
pub fn edit_team(text: &str, id: &str, value: &str) -> Result<String, String> {
    if !MEMBER_IDS.contains(&id) {
        return Err(format!("unknown team member '{id}'"));
    }
    if value != "auto" && !TEAM_PINS.contains(&value) {
        return Err(format!("model must be auto, inherit, opus, sonnet or haiku, not '{value}'"));
    }
    if team_is_newer(text) {
        return Err("team-models.json is a newer version; update uno-report / team-models.json เป็นเวอร์ชันใหม่กว่า อัปเดต uno-report ก่อนแก้".into());
    }
    let mut members = if text.trim().is_empty() {
        BTreeMap::new()
    } else {
        match read_team(text) {
            (_, true) => return Err("team-models.json is not readable as {\"members\": {...}}".into()),
            (m, false) => m,
        }
    };
    if value == "auto" {
        members.remove(id);
    } else {
        members.insert(id.to_string(), value.to_string());
    }
    if members.is_empty() {
        return Ok("{\n  \"members\": {},\n  \"version\": 1\n}\n".into());
    }
    let body: Vec<String> = members.iter().map(|(k, v)| format!("    \"{k}\": \"{v}\"")).collect();
    Ok(format!("{{\n  \"members\": {{\n{}\n  }},\n  \"version\": 1\n}}\n", body.join(",\n")))
}

fn check_team(i: usize, c: &Change) -> Option<FieldError> {
    if !c.project.is_empty() {
        return Some(err(
            i,
            "Team models are not tied to a project.",
            "โมเดลของทีมไม่ผูกกับโปรเจกต์",
        ));
    }
    if !MEMBER_IDS.contains(&c.field.as_str()) {
        return Some(err(
            i,
            format!("'{}' is not a UNO team member.", c.field),
            format!("'{}' ไม่ใช่สมาชิกทีม UNO", c.field),
        ));
    }
    if c.new != "auto" && !TEAM_PINS.contains(&c.new.as_str()) {
        return Some(err(
            i,
            format!("Model must be auto, inherit, opus, sonnet or haiku, not '{}'.", c.new),
            format!("โมเดลต้องเป็น auto, inherit, opus, sonnet หรือ haiku ไม่ใช่ '{}'", c.new),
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
            SettingFile::Team => check_team(i, c),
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

    const TEAM_CANON: &str = "{\n  \"members\": {\n    \"security-reviewer\": \"opus\",\n    \"test-writer\": \"sonnet\"\n  },\n  \"version\": 1\n}\n";

    #[test]
    fn team_edit_is_canonical_and_sorted() {
        let a = edit_team("", "test-writer", "sonnet").unwrap();
        let b = edit_team(&a, "security-reviewer", "opus").unwrap();
        assert_eq!(b, TEAM_CANON);
        assert_eq!(edit_team(&b, "test-writer", "sonnet").unwrap(), TEAM_CANON);
        let messy = "{ \"version\":1, \"members\":{\"test-writer\":\"haiku\",\"security-reviewer\":\"opus\"} }";
        assert_eq!(edit_team(messy, "test-writer", "sonnet").unwrap(), TEAM_CANON);
        assert_eq!(read_team(&b), (BTreeMap::from([("security-reviewer".into(), "opus".into()), ("test-writer".into(), "sonnet".into())]), false));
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
        assert_eq!(t, "{\n  \"members\": {},\n  \"version\": 1\n}\n");
        assert_eq!(read_team(&t), (BTreeMap::new(), false));
        assert_eq!(edit_team("", "developer", "auto").unwrap(), t);
    }

    #[test]
    fn read_team_drops_bad_entries() {
        let text = r#"{"version":1,"members":{"architect":"opus","ghost":"opus","developer":"gpt","doc-writer":7,"test-writer":"auto","ui-designer":"inherit","note":{"x":[1,2]}}}"#;
        let (m, bad) = read_team(text);
        assert!(!bad);
        assert_eq!(m.into_iter().collect::<Vec<_>>(), [("architect".into(), "opus".into()), ("ui-designer".into(), "inherit".into())]);
    }

    #[test]
    fn read_team_flags_a_wrong_shape() {
        for text in ["", "not json", "[]", r#"{"version":1}"#, r#"{"members":[]}"#, r#"{"members":"opus"}"#, r#"{"members":{}} trailing"#, r#"{"members":{"a":"#] {
            assert_eq!(read_team(text), (BTreeMap::new(), true), "{text:?}");
        }
        assert!(edit_team("not json", "developer", "opus").is_err());
    }

    #[test]
    fn newer_version_is_read_only() {
        let v2 = r#"{"version":2,"members":{"architect":"opus"}}"#;
        assert!(team_is_newer(v2));
        assert!(team_is_newer(r#"{"version":"1","members":{}}"#));
        assert!(team_is_newer(r#"{"members":{},"version":1.5}"#));
        assert!(!team_is_newer(r#"{"version":1,"members":{}}"#));
        assert!(!team_is_newer(r#"{"members":{}}"#), "no version = v1");
        assert!(!team_is_newer("not json") && !team_is_newer(""));
        // still readable, flagged apart from "unreadable"
        assert_eq!(read_team(v2), (BTreeMap::from([("architect".into(), "opus".into())]), false));
        let e = edit_team(v2, "developer", "opus").unwrap_err();
        assert!(e.contains("newer version") && e.contains("update uno-report") && e.contains("เวอร์ชันใหม่กว่า"), "{e}");
        assert!(edit_team(v2, "architect", "auto").is_err(), "never downgrade");
        assert!(edit_team(r#"{"version":1,"members":{}}"#, "developer", "opus").is_ok());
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
        let reg = "projects:\n  - name: a\n    onboarding: done\n    linked: [b, c-d]  # x\n    notes: \"\"\n  - name: b\n    linked: []\n  - name: c\n    linked:\n      - a\n  - name: d\n    linked: [zed, ok, Bad, a b, ok]\n  - name: e\n";
        let got: Vec<Vec<String>> = read_registry(reg).into_iter().map(|e| e.linked).collect();
        assert_eq!(got, vec![vec!["b".to_string(), "c-d".to_string()], vec![], vec![], vec!["ok".to_string(), "zed".to_string()], vec![]]);
        let snap = Snapshot { registry: read_registry(reg), ..Default::default() };
        let ch = Change { file: SettingFile::Registry, project: "a".into(), field: "linked".into(), old: "[b, c-d]".into(), new: "[]".into(), confirm: None };
        let e = validate(&[ch], &snap);
        assert_eq!(e.len(), 1);
        assert!(e[0].en.contains("/core:link") && e[0].th.contains("/core:link"), "{e:?}");
    }
}
