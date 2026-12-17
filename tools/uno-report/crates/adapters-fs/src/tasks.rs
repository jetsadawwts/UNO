use domain::Task;

fn cells(line: &str) -> Vec<String> {
    let t = line.trim().trim_start_matches('|').trim_end_matches('|');
    t.split('|').map(|c| c.trim().to_string()).collect()
}

/// First word of a cell, lower-case, without `*` or backticks anywhere (`` `Ready` (ok) `` -> `ready`).
fn first_word(cell: &str) -> String {
    cell.replace(['*', '`'], "").to_lowercase().split_whitespace().next().unwrap_or("").to_string()
}

/// Every whole word `T<digits>` (or `t<digits>`, upper-cased) in `cell`, in order, without repeats.
fn task_ids(cell: &str) -> Vec<String> {
    let mut out: Vec<String> = Vec::new();
    for w in cell.split(|ch: char| !ch.is_ascii_alphanumeric()) {
        let w = w.to_uppercase();
        if w.len() > 1 && w.starts_with('T') && w[1..].chars().all(|ch| ch.is_ascii_digit()) && !out.contains(&w) {
            out.push(w);
        }
    }
    out
}

/// Cut every `<project>:T<digits>` out of `cell` (replaced by a space): returns them (id upper-cased, no repeats) and the
/// rest of the cell. Same scan as `CROSS_ID` in `task_queue.py`: the project name is the whole run of `[A-Za-z0-9-]`
/// before the colon, must be lower-case and must not start with `-`; the id ends at a non-alphanumeric.
fn split_cross(cell: &str) -> (Vec<(String, String)>, String) {
    let chars: Vec<char> = cell.chars().collect();
    let name_ch = |ch: char| ch.is_ascii_alphanumeric() || ch == '-';
    let (mut found, mut rest, mut copied) = (Vec::new(), String::new(), 0usize);
    let mut i = 0;
    while i < chars.len() {
        if chars[i] == ':' {
            let mut start = i;
            while start > copied && name_ch(chars[start - 1]) {
                start -= 1;
            }
            let name: String = chars[start..i].iter().collect();
            let mut end = i + 1;
            if chars.get(end).is_some_and(|c| *c == 'T' || *c == 't') {
                end += 1;
                let digits = end;
                while chars.get(end).is_some_and(char::is_ascii_digit) {
                    end += 1;
                }
                let name_ok = !name.starts_with('-') && !name.is_empty()
                    && name.chars().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == '-');
                if end > digits && name_ok && !chars.get(end).is_some_and(char::is_ascii_alphanumeric) {
                    let id = format!("T{}", chars[digits..end].iter().collect::<String>());
                    if !found.contains(&(name.clone(), id.clone())) {
                        found.push((name, id));
                    }
                    rest.extend(&chars[copied..start]);
                    rest.push(' ');
                    copied = end;
                    i = end;
                    continue;
                }
            }
        }
        i += 1;
    }
    rest.extend(&chars[copied..]);
    (found, rest)
}

/// `(project, T<n>)` when a Notes cell starts with `from <project> T<n>` (what `link_task.py` writes). Only the start counts.
fn origin_of(notes: &str) -> Option<(String, String)> {
    let mut w = notes.strip_prefix("from ")?.split_whitespace();
    let (project, id) = (w.next()?, w.next()?.trim_end_matches([';', ',', '.', ':']));
    let name_ok = project.chars().next().is_some_and(|c| c.is_ascii_lowercase() || c.is_ascii_digit())
        && project.chars().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == '-');
    let id_ok = id.len() > 1 && id.starts_with('T') && id[1..].chars().all(|c| c.is_ascii_digit());
    (name_ok && id_ok).then(|| (project.to_string(), id.to_string()))
}

/// Rows of Markdown tables whose header row starts with `ID` and has a `Status` column.
/// IDs must be `T` + ASCII digits; the first row of a duplicated ID and the first column of a repeated
/// header name win. Status is lower-cased, loses every `*` and backtick, and is cut to its first word. Since v0.5.48 the optional `Priority`
/// column (P1–P3, any case, same stripping) and `depends_on` column (every `T<digits>`) are read too. Since v0.5.52 a `<project>:T<digits>` token in `depends_on` is a cross-project dependency (`cross_deps`) and never a local id.
pub fn parse_tasks(text: &str) -> Vec<Task> {
    let mut tasks: Vec<Task> = Vec::new();
    let (mut id_col, mut task_col, mut status_col) = (None, None, None);
    let (mut prio_col, mut deps_col, mut notes_col) = (None, None, None);
    for line in text.lines() {
        let l = line.trim();
        if !l.starts_with('|') {
            continue;
        }
        let c = cells(l);
        if c.first().map(|x| x == "ID").unwrap_or(false) {
            id_col = Some(0);
            task_col = c.iter().position(|x| x == "Task");
            status_col = c.iter().position(|x| x == "Status");
            prio_col = c.iter().position(|x| x == "Priority");
            deps_col = c.iter().position(|x| x == "depends_on");
            notes_col = c.iter().position(|x| x == "Notes");
            continue;
        }
        let (Some(i), Some(s)) = (id_col, status_col) else { continue };
        let id = c.get(i).cloned().unwrap_or_default();
        if !id.starts_with('T') || id.len() < 2 || !id[1..].chars().all(|ch| ch.is_ascii_digit()) {
            continue;
        }
        if tasks.iter().any(|t| t.id == id) {
            continue;
        }
        let status = c.get(s).map(|x| first_word(x)).unwrap_or_default();
        let title = task_col.and_then(|t| c.get(t)).cloned().unwrap_or_default();
        let prio = prio_col.and_then(|p| c.get(p)).map(|x| first_word(x).to_uppercase()).unwrap_or_default();
        let priority = if matches!(prio.as_str(), "P1" | "P2" | "P3") { prio } else { String::new() };
        let (cross_deps, local) = deps_col.and_then(|d| c.get(d)).map(|cell| split_cross(cell)).unwrap_or_default();
        let depends_on = task_ids(&local);
        let origin = notes_col.and_then(|n| c.get(n)).and_then(|n| origin_of(n));
        tasks.push(Task { id, title, status, priority, depends_on, cross_deps, origin });
    }
    tasks
}
