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

/// Rows of Markdown tables whose header row starts with `ID` and has a `Status` column.
/// IDs must be `T` + ASCII digits; the first row of a duplicated ID and the first column of a repeated
/// header name win. Status is lower-cased, loses every `*` and backtick, and is cut to its first word. Since v0.5.48 the optional `Priority`
/// column (P1–P3, any case, same stripping) and `depends_on` column (every `T<digits>`) are read too.
pub fn parse_tasks(text: &str) -> Vec<Task> {
    let mut tasks: Vec<Task> = Vec::new();
    let (mut id_col, mut task_col, mut status_col) = (None, None, None);
    let (mut prio_col, mut deps_col) = (None, None);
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
        let depends_on = deps_col.and_then(|d| c.get(d)).map(|cell| task_ids(cell)).unwrap_or_default();
        tasks.push(Task { id, title, status, priority, depends_on });
    }
    tasks
}
