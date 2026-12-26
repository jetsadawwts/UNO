//! The Settings tab (v0.5.52): the owner's page for display choices (kept in this browser) and
//! for the files UNO reads (registry, project profile, zones). The server renders the layout and
//! the current values; `SETTINGS_JS` unlocks, tracks changes and saves over `/api`.
//! Every control that edits a file carries `data-file`, `data-project` and `data-field`, and is
//! `disabled` until the owner unlocks (and for good in a file page).
use domain::{host_entries, LocalAiState, Project, RegistryEntry, Snapshot, MEMBER_IDS};

use crate::office::{GO_ROLES, MEMBERS};
use crate::views::{model_rows, PageMode};
use crate::*;

const TIERS: [&str; 3] = ["open", "internal", "sensitive"];
const ONBOARDING: [&str; 5] = ["not-started", "discovery", "review", "setup", "done"];
const LEVELS: [(&str, &str, &str); 3] = [
    ("L1", "Proposes only", "เสนอเท่านั้น"),
    ("L2", "Opens PRs · you review every PR", "เปิด PR · คุณรีวิวทุก PR"),
    ("L3", "Merges itself when risk is low", "merge เองเมื่อเสี่ยงต่ำ"),
];
/// Paths that can never leave `[forbidden]` (the server refuses too).
const PROTECTED: [&str; 2] = [".uno/zones", ".uno/audit.log"];

/// The attributes that name what a control edits.
fn at(file: &str, project: &str, field: &str, old: &str) -> String {
    format!("data-file=\"{file}\" data-project=\"{}\" data-field=\"{}\" data-old=\"{}\"", esc(project), esc(field), esc(old))
}

fn options(vals: &[&str], cur: &str) -> String {
    let mut o: String = vals.iter().map(|v| format!("<option value=\"{v}\"{}>{v}</option>", if *v == cur { " selected" } else { "" })).collect();
    if !vals.contains(&cur) {
        o = format!("<option value=\"{}\" selected>{}</option>", esc(cur), esc(cur)) + &o;
    }
    o
}

fn field(label: String, control: String) -> String {
    format!("<label class=\"sf\"><span>{label}</span>{control}</label>")
}

fn text_input(file: &str, p: &str, name: &str, label: String, cur: &str, kind: &str, mono: bool) -> String {
    let extra = if kind == "number" { " min=\"1\" max=\"9\"" } else { "" };
    field(label, format!("<input type=\"{kind}\"{extra}{} {} value=\"{}\" disabled>", if mono { " class=\"mono\"" } else { "" }, at(file, p, name, cur), esc(cur)))
}

fn select_input(file: &str, p: &str, name: &str, label: String, cur: &str, vals: &[&str]) -> String {
    field(label, format!("<select {} disabled>{}</select>", at(file, p, name, cur), options(vals, cur)))
}

/// The links of a project, read-only: `/core:link` is the only way to change them.
fn links_line(linked: &[String]) -> String {
    if linked.is_empty() {
        return String::new();
    }
    let names = linked.iter().map(|n| esc(n)).collect::<Vec<_>>().join(", ");
    format!("<p class=\"slinks muted small\">{}</p>", t(&format!("Links: {names} · edit with /core:link"), &format!("ลิงก์: {names} · แก้ด้วย /core:link")))
}

fn registry_card(e: &RegistryEntry) -> String {
    let p = e.name.as_str();
    let levels: String = LEVELS.iter().map(|(id, en, th)| {
        format!("<button type=\"button\" data-v=\"{id}\" aria-pressed=\"{}\" disabled><b>{id}</b><span>{}</span></button>", *id == e.autonomy, t(en, th))
    }).collect();
    format!(
        "<section class=\"card scard\"><div class=\"scard-h\"><h2>{}</h2><code>registry/projects.yaml</code></div><div class=\"sgrid\">{}{}{}{}</div>\
         <div class=\"sf-l\">Autonomy</div><div class=\"slv\" {} role=\"group\" aria-label=\"Autonomy\">{levels}</div>\
         <p class=\"muted small\">{}</p>{}{}</section>",
        t("Project registry", "ทะเบียนโครงการ"),
        select_input("registry", p, "tier", "Tier".into(), &e.tier, &TIERS),
        text_input("registry", p, "wave", "Wave".into(), &e.wave, "number", false),
        text_input("registry", p, "owner", "Owner".into(), &e.owner, "text", false),
        select_input("registry", p, "onboarding", "Onboarding".into(), &e.onboarding, &ONBOARDING),
        at("registry", p, "autonomy", &e.autonomy),
        t("A sensitive tier cannot go above L2 (the same rule as UNO's).", "tier sensitive ตั้งเกิน L2 ไม่ได้ (กฎเดียวกับ UNO)"),
        field("Notes".into(), format!("<textarea rows=\"2\" {} disabled>{}</textarea>", at("registry", p, "notes", &e.notes), esc(&e.notes))),
        links_line(&e.linked))
}

fn host_tag(h: &str) -> String {
    format!("<span class=\"stag\" data-h=\"{}\"><code>{}</code><button type=\"button\" class=\"stx\" aria-label=\"Remove\" disabled>×</button></span>", esc(h), esc(h))
}

fn preview_card(p: &str, pv: Option<&std::collections::BTreeMap<String, String>>) -> String {
    let head = format!("<div class=\"scard-h\"><h2>{}</h2><code>project-profile.md · ## Preview</code></div>", t("Preview and allowed hosts", "Preview และ host ที่อนุญาต"));
    let Some(pv) = pv else {
        return format!("<section class=\"card scard\">{head}<p class=\"muted\">{}</p></section>",
                       t("No ## Preview section in this project's project-profile.md.", "ไม่พบส่วน ## Preview ใน project-profile.md ของโครงการนี้"));
    };
    let mut grid = String::new();
    for (name, en, th, mono) in [("Run", "Run (command that starts the preview app)", "Run (คำสั่งเปิดแอปจำลอง)", true), ("URL", "URL", "URL", true),
                                 ("Main pages", "Main pages", "หน้าหลัก", false), ("Health", "Health", "Health", true)] {
        if let Some(v) = pv.get(name) {
            grid += &text_input("preview", p, name, t(en, th), v, "text", mono);
        }
    }
    if let Some(v) = pv.get("Data") {
        grid += &select_input("preview", p, "Data", t("Data in the preview", "ข้อมูลใน preview"), v, &["none", "fake"]);
    }
    let hosts = match pv.get("Allowed hosts") {
        None => String::new(),
        Some(v) => {
            let entries: Vec<String> = host_entries(v).into_iter().filter(|h| !h.eq_ignore_ascii_case("none")).collect();
            format!("<div class=\"sf-l\">Allowed hosts</div><div class=\"shosts\" {}>{}<input type=\"text\" class=\"sadd\" {} placeholder=\"+ host\" aria-label=\"Add a host\" disabled></div>\
                     <p class=\"muted small\">{}</p>",
                    at("preview", p, "Allowed hosts", v), entries.iter().map(|h| host_tag(h)).collect::<String>(), at("preview", p, "Allowed hosts", v),
                    t("Only localhost or test hosts (staging / dev / test) are accepted, never a real production host.",
                      "ใส่ได้เฉพาะ localhost หรือ host ทดสอบ (staging / dev / test) ไม่รับ host จริงของระบบ"))
        }
    };
    format!("<section class=\"card scard\">{head}<div class=\"sgrid wide\">{grid}</div>{hosts}\
             <p class=\"muted small\">{}</p></section>", t("Data: fake needs the project name typed to confirm that every record is fake.", "Data: fake ต้องพิมพ์ชื่อโครงการยืนยันว่าทุกรายการเป็นข้อมูลปลอม"))
}

fn zone_item(path: &str, forbidden: bool) -> String {
    let fixed = forbidden && PROTECTED.contains(&path);
    let x = if fixed { String::new() } else { "<button type=\"button\" class=\"szx\" aria-label=\"Remove\" disabled>×</button>".to_string() };
    format!("<li class=\"szi{}\" data-path=\"{}\"><code>{}</code>{x}</li>", if fixed { " fixed" } else { "" }, esc(path), esc(path))
}

fn zones_card(p: &str, z: Option<&(Vec<String>, Vec<String>)>) -> String {
    let head = "<div class=\"scard-h\"><h2>Zones</h2><code>.uno/zones</code></div>".to_string();
    let Some((forbidden, review)) = z else {
        return format!("<section class=\"card scard\">{head}<p class=\"muted\">{}</p></section>", t("No .uno/zones file in this project.", "ไม่พบไฟล์ .uno/zones ของโครงการนี้"));
    };
    let boxed = |name: &str, list: &Vec<String>, en: &str, th: &str| {
        let f = name == "forbidden";
        format!("<div class=\"szbox\"><div class=\"szh\"><b>{name}</b><span class=\"muted szn\">{} path</span></div><p class=\"muted small\">{}</p>\
                 <ul class=\"szl\" {}>{}</ul><input type=\"text\" class=\"sadd\" {} placeholder=\"+ path\" aria-label=\"Add a path to {name}\" disabled></div>",
                list.len(), t(en, th), at("zones", p, name, ""), list.iter().map(|x| zone_item(x, f)).collect::<String>(), at("zones", p, name, ""))
    };
    format!("<section class=\"card scard\">{head}<div class=\"sgrid wide\">{}{}</div><p class=\"muted small\">{}</p></section>",
            boxed("forbidden", forbidden, "Members cannot edit these at all", "สมาชิกแก้ไม่ได้เลย"),
            boxed("review", review, "Editable, but Epsilon must check", "แก้ได้ แต่ Epsilon ต้องตรวจ"),
            t("Removing a path from forbidden needs the path typed again to confirm.", "ลบ path ออกจาก forbidden ต้องพิมพ์ชื่อ path ยืนยันอีกครั้ง"))
}

fn display_row(key: &str, label: String, hint: String, opts: &[(&str, &str, &str)], extra: &str) -> String {
    let b: String = opts.iter().map(|(v, en, th)| format!("<button type=\"button\" data-val=\"{v}\" aria-pressed=\"false\">{}</button>", t(en, th))).collect();
    format!("<div class=\"srow\"><div class=\"srow-l\">{label}<span class=\"muted small\">{hint}</span>{extra}</div><div class=\"seg\" data-key=\"{key}\" data-ls=\"uno-{key}\" role=\"group\">{b}</div></div>")
}

fn display_section(watch: Option<u64>) -> String {
    let watch_note = match watch {
        Some(m) => t(&format!("This file is being regenerated every {m} min by uno-report --watch."), &format!("ไฟล์นี้ถูกสร้างใหม่ทุก {m} นาทีโดย uno-report --watch")),
        None => t("New data needs uno-report to run again. Keep it updating with: uno-report --watch 5", "ข้อมูลใหม่จะมาเมื่อรัน uno-report อีกครั้ง ให้อัปเดตต่อเนื่องด้วยคำสั่ง uno-report --watch 5"),
    };
    let hours = format!("<div class=\"hours\"><label>{}<input type=\"number\" id=\"s-day\" min=\"0\" max=\"23\"></label><label>{}<input type=\"number\" id=\"s-night\" min=\"0\" max=\"23\"></label></div>",
                        t("Light from (hour)", "โหมดสว่างตั้งแต่ (ชั่วโมง)"), t("Dark from (hour)", "โหมดมืดตั้งแต่ (ชั่วโมง)"));
    let mut rows = String::new();
    rows += &display_row("lang", t("Language", "ภาษา"), t("The whole page", "ทั้งหน้า"), &[("en", "English", "English"), ("th", "ไทย", "ไทย")], "");
    rows += &display_row("theme", t("Theme", "รูปแบบการแสดงผล"), t("Auto switches at the hours below", "อัตโนมัติสลับตามชั่วโมงที่ตั้ง"),
                         &[("auto", "Auto (by time)", "อัตโนมัติ (ตามเวลา)"), ("light", "Light", "โหมดสว่าง"), ("dark", "Dark", "โหมดมืด")], &hours);
    rows += &display_row("reload", t("Reload the page", "โหลดหน้าใหม่อัตโนมัติ"), watch_note,
                         &[("0", "Off", "ปิด"), ("1", "Every 1 min", "ทุก 1 นาที"), ("5", "Every 5 min", "ทุก 5 นาที"), ("15", "Every 15 min", "ทุก 15 นาที"), ("30", "Every 30 min", "ทุก 30 นาที")], "");
    rows += &display_row("window", t("Count the team as working when the last activity is within", "ถือว่าทีมกำลังทำงาน เมื่อมีกิจกรรมล่าสุดภายใน"),
                         t("A session counts as open when Claude Code runs in ~/UNO/projects/<project>.", "นับว่าเปิด session เมื่อ Claude Code ทำงานอยู่ใน ~/UNO/projects/<โครงการ>"),
                         &[("5", "5 min", "5 นาที"), ("15", "15 min", "15 นาที"), ("30", "30 min", "30 นาที"), ("60", "60 min", "60 นาที")], "");
    rows += &display_row("start", t("Start page", "หน้าเริ่มต้น"), String::new(), &[("last", "Last viewed", "หน้าที่ดูล่าสุด"), ("all", "Overview", "ภาพรวม")], "");
    rows += &display_row("live", t("Live update (uno-report --serve)", "อัปเดตสด (uno-report --serve)"),
                         t("Only when opened from http://localhost:8765. The page checks for changes and updates in place.", "ใช้ได้เมื่อเปิดจาก http://localhost:8765 หน้าเว็บจะตรวจการเปลี่ยนแปลงและอัปเดตเองโดยไม่โหลดทั้งหน้า"),
                         &[("2", "Every 2 s", "ทุก 2 วินาที"), ("3", "Every 3 s", "ทุก 3 วินาที"), ("5", "Every 5 s", "ทุก 5 วินาที"), ("10", "Every 10 s", "ทุก 10 วินาที")], "");
    rows += &display_row("srv", t("Server checks in the Office", "การเช็ก Server ในหน้า Office"),
                         t("uno-report --serve tries a connection to each host in a project profile (Health, else Allowed hosts) every minute. Hide only stops showing it; to stop the checks run uno-report --serve --no-server-checks.",
                           "uno-report --serve ลองเชื่อมต่อทุก host ที่อยู่ใน project profile (Health หรือ Allowed hosts) ทุก 1 นาที การซ่อนแค่ไม่แสดงผล ถ้าจะหยุดเช็กให้รัน uno-report --serve --no-server-checks"),
                         &[("on", "Show", "แสดง"), ("off", "Hide", "ซ่อน")], "");
    format!("<section class=\"card scard\" data-pane=\"display\" hidden><div class=\"scard-h\"><div><h2>{}</h2><p class=\"muted small\">{}</p></div></div>{rows}\
             <div class=\"srow\"><div class=\"srow-l\"></div><button type=\"button\" id=\"s-reset\" class=\"sbtn\">{}</button></div></section>",
            t("Display", "การแสดงผล"), t("Kept in this browser only. Takes effect at once, no unlock needed.", "เก็บในเบราว์เซอร์นี้เท่านั้น มีผลทันที ไม่ต้องปลดล็อก"),
            t("Reset to defaults", "คืนค่าเริ่มต้น"))
}

fn project_section(s: Option<&Snapshot>) -> String {
    let Some(s) = s else {
        return format!("<div data-pane=\"project\"><p class=\"muted\">{}</p></div>", t("Cannot read the settings.", "อ่านค่าตั้งค่าไม่ได้"));
    };
    if s.registry.is_empty() {
        return format!("<div data-pane=\"project\"><p class=\"muted\">{}</p></div>", t("No project in registry/projects.yaml.", "ไม่พบโครงการใน registry/projects.yaml"));
    }
    let chips: String = s.registry.iter().enumerate().map(|(i, e)| {
        format!("<button type=\"button\" class=\"chip{}\" data-sp=\"{}\" aria-pressed=\"{}\">{}</button>", if i == 0 { " on" } else { "" }, esc(&e.name), i == 0, esc(&e.name))
    }).collect();
    let mut out = format!("<div data-pane=\"project\"><div class=\"chips schips\"><span class=\"muted\">{}</span>{chips}</div>", t("Project", "โครงการ"));
    for (i, e) in s.registry.iter().enumerate() {
        out += &format!("<div class=\"sproj\" data-proj=\"{}\"{}>{}{}{}</div>", esc(&e.name), if i == 0 { "" } else { " hidden" },
                        registry_card(e), preview_card(&e.name, s.preview.get(&e.name)), zones_card(&e.name, s.zones.get(&e.name)));
    }
    out + "</div>"
}

/// What each pin means, in both languages (an `<option>` cannot hold the page's two-language spans).
const TEAM_CHOICES: [(&str, &str); 5] = [
    ("auto", "Auto · อัตโนมัติ"),
    ("inherit", "Same as Uno · ตามตัวหลัก"),
    ("opus", "Opus"),
    ("sonnet", "Sonnet"),
    ("haiku", "Haiku"),
];

/// The Local AI fallback choices (the alias a Local AI member uses when LiteLLM is down).
const FALLBACK_CHOICES: [(&str, &str); 4] = [
    ("sonnet", "Sonnet"),
    ("opus", "Opus"),
    ("haiku", "Haiku"),
    ("inherit", "Same as Uno · ตามตัวหลัก"),
];

fn option(value: &str, label: &str, cur: &str, disabled: bool) -> String {
    format!("<option value=\"{}\"{}{}>{}</option>", esc(value), if value == cur { " selected" } else { "" }, if disabled { " disabled" } else { "" }, esc(label))
}

/// An alias with the version it last ran on: `Opus (ล่าสุดที่ใช้ / last used: 5.6)`. Other choices, and an
/// alias nobody has used yet, keep their plain label (v0.5.58).
fn alias_label(value: &str, label: &str, rows: &[domain::ModelRow]) -> String {
    match domain::last_used(rows, value) {
        Some(v) => format!("{label} (ล่าสุดที่ใช้ / last used: {v})"),
        None => label.to_string(),
    }
}

/// A member's options: the aliases, then one `<Name> (<ollama model>)` per model in the Local AI state
/// (disabled when it cannot call tools). A saved `local:<Name>` the state no longer lists stays, selected.
fn member_options(cur: &str, local: Option<&LocalAiState>, rows: &[domain::ModelRow]) -> String {
    let mut opts: String = TEAM_CHOICES.iter().map(|(v, label)| option(v, &alias_label(v, label, rows), cur, false)).collect();
    let models = local.map(|l| l.models.as_slice()).unwrap_or_default();
    for m in models {
        let label = if m.tools { format!("{} ({})", m.name, m.model) } else { format!("{} ({}) — เรียกเครื่องมือไม่ได้ / cannot use tools", m.name, m.model) };
        opts += &option(&format!("local:{}", m.name), &label, cur, !m.tools);
    }
    if let Some(name) = cur.strip_prefix("local:") {
        if !models.iter().any(|m| m.name == name) {
            opts += &option(cur, &format!("{name} — ไม่พบใน Local AI ล่าสุด / not in the latest Local AI list"), cur, false);
        }
    }
    opts
}

/// A `team-models.json` select: `cur` is the value, `locked` keeps it disabled for good.
fn team_control(field: &str, cur: &str, locked: bool, opts: &str) -> String {
    format!("<select data-file=\"team\" data-project=\"\" data-field=\"{field}\" data-old=\"{}\" aria-label=\"{field}\"{} disabled>{opts}</select>", esc(cur), if locked { " data-locked" } else { "" })
}

/// The select for one member: `cur` is the pinned value, `auto` when the member is not in the file.
fn team_select(id: &str, cur: &str, locked: bool, local: Option<&LocalAiState>, rows: &[domain::ModelRow]) -> String {
    team_control(id, cur, locked, &member_options(cur, local, rows))
}

/// `2026-12-17T03:04:05Z` as `2026-12-17 03:04 UTC`; anything else is shown as it is (escaped).
fn checked_at(iso: &str) -> String {
    let b = iso.as_bytes();
    let shaped = b.len() == 20 && b[10] == b'T' && b[19] == b'Z' && b[4] == b'-' && b[7] == b'-' && b[13] == b':' && b[16] == b':';
    if shaped && iso.bytes().enumerate().all(|(i, c)| matches!(i, 4 | 7 | 10 | 13 | 16 | 19) || c.is_ascii_digit()) {
        format!("{} {} UTC", &iso[..10], &iso[11..16])
    } else {
        esc(iso)
    }
}

/// The Local AI status line, from the launcher's state file only: running, unavailable, or not set up.
fn local_ai_status(local: Option<&LocalAiState>) -> String {
    let (en, th) = match local {
        None => ("Local AI: not set up".to_string(), "Local AI: ยังไม่ได้ตั้ง".to_string()),
        Some(l) => {
            let when = if l.checked.is_empty() { String::new() } else { checked_at(&l.checked) };
            let (e, h) = if l.up { ("running", "ทำงาน") } else { ("unavailable", "ใช้ไม่ได้") };
            if when.is_empty() { (format!("Local AI: {e}"), format!("Local AI: {h}")) } else { (format!("Local AI: {e} (last checked {when})"), format!("Local AI: {h} (เช็กล่าสุด {when})")) }
        }
    };
    // `when` is escaped already, so the two-language helper (which escapes) is not used here
    format!("<p class=\"lai-status muted small\"><span class=\"l-en\">{en}</span><span class=\"l-th\">{th}</span></p>")
}

/// "If Local AI is unavailable, use ...": saves `local_fallback` in `team-models.json`.
fn fallback_field(cur: &str, locked: bool, rows: &[domain::ModelRow]) -> String {
    let cur = if cur.is_empty() { "sonnet" } else { cur };
    let opts: String = FALLBACK_CHOICES.iter().map(|(v, label)| option(v, &alias_label(v, label, rows), cur, false)).collect();
    field(t("If Local AI is unavailable, use", "ถ้า Local AI ใช้ไม่ได้ ให้ใช้"), team_control("local_fallback", cur, locked, &opts))
}

/// The warning for a `team-models.json` that cannot be read: everyone runs on auto and only the
/// owner, by hand, can fix or delete it (the page never writes over an unreadable file).
pub(crate) fn team_error_note() -> String {
    format!("<p class=\"serr\" role=\"alert\">{}</p>",
            t("team-models.json cannot be read, so everyone uses auto. You can only fix or delete it by hand at ~/UNO/data/team-models.json",
              "team-models.json อ่านไม่ได้ ทุกคนใช้แบบอัตโนมัติ — แก้หรือลบไฟล์เองที่ ~/UNO/data/team-models.json"))
}

/// The warning for a `team-models.json` written by a newer uno-report: shown as is, and the selects
/// stay locked so an older binary never rewrites it.
pub(crate) fn team_newer_note() -> String {
    format!("<p class=\"serr\" role=\"alert\">{}</p>",
            t("team-models.json is a newer version; update uno-report to change it. It is shown read-only here.",
              "team-models.json เป็นเวอร์ชันใหม่กว่า อัปเดต uno-report ก่อนจึงจะแก้ได้ หน้านี้แสดงอย่างเดียว"))
}

/// The team table: one row per member (not Uno) with the model the owner pinned (auto = none) and
/// the models its stops used with whether they matched what was expected (v0.5.47 judgement). The
/// selects edit `team-models.json`; the page refreshes the whole table live.
pub(crate) fn team_table(projects: &[Project], s: Option<&Snapshot>) -> String {
    let all: Vec<&Project> = projects.iter().collect();
    let rows = model_rows(&all);
    let locked = s.is_some_and(|s| s.team_newer);
    let mut out = if s.is_some_and(|s| s.team_error) { team_error_note() } else if locked { team_newer_note() } else { String::new() };
    out += &local_ai_status(s.and_then(|s| s.local_ai.as_ref()));
    out += &fallback_field(s.map(|s| s.team_fallback.as_str()).unwrap_or(""), locked, &rows);
    out += &format!("<div class=\"tablebox\"><table><thead><tr><th>{}</th><th>{}</th><th>{}</th><th>{}</th></tr></thead><tbody>",
                    t("Member", "สมาชิก"), t("Role", "หน้าที่"), t("Model setting", "การตั้ง"), t("Used", "ใช้จริง"));
    for (name, en, th) in MEMBERS.iter().skip(1).chain(&GO_ROLES) {
        let mine: Vec<&domain::ModelRow> = rows.iter().filter(|r| r.member == *name).collect();
        let models = mine.iter().map(|r| if r.model.is_empty() { "?".to_string() } else { r.model.clone() }).collect::<Vec<_>>().join(", ");
        let (n_mis, stops, unknown) = mine.iter().fold((0, 0, 0), |a, r| (a.0 + r.mismatches, a.1 + r.stops, a.2 + r.unknown));
        let older = domain::behind(&rows, name);
        let (pen, pth, class) = if mine.is_empty() {
            ("Not used yet".to_string(), "ยังไม่ใช้".to_string(), "")
        } else if n_mis > 0 {
            (format!("Mismatch ({n_mis}×)"), format!("ไม่ตรง ({n_mis} ครั้ง)"), " s-blocked")
        } else if older.is_some() {
            (String::new(), String::new(), "")
        } else if unknown == stops {
            ("Unknown".to_string(), "ไม่ทราบ".to_string(), "")
        } else {
            ("Match".to_string(), "ตรง".to_string(), " s-done")
        };
        let mut pills = if pen.is_empty() { String::new() } else { format!(" <span class=\"pill{class}\">{}</span>", t(&pen, &pth)) };
        if let Some(b) = older {
            pills += &format!(" <span class=\"pill s-blocked\">{}</span>",
                              t(&format!("Older version ({}, others on {})", b.used, b.others), &format!("รุ่นเก่า ({} คนอื่นใช้ {})", b.used, b.others)));
        }
        let id = MEMBER_IDS.iter().find(|id| domain::agent_name(id) == *name).copied().unwrap_or_default();
        let pinned = s.and_then(|s| s.team.get(id)).map(String::as_str).unwrap_or("auto");
        out += &format!("<tr data-member=\"{name}\"><td>{name}</td><td>{}</td><td>{}</td><td>{}{pills}</td></tr>",
                        t(en, th), team_select(id, pinned, locked, s.and_then(|s| s.local_ai.as_ref()), &rows), if models.is_empty() { "<span class=\"muted\">—</span>".into() } else { esc(&models) });
    }
    out + "</tbody></table></div>"
}

fn team_section(projects: &[Project], s: Option<&Snapshot>) -> String {
    format!("<section class=\"card scard\" data-pane=\"team\" hidden><div class=\"scard-h\"><h2>{}</h2><code>team-models.json</code></div>\
             <p class=\"muted small\">{}</p><div id=\"s-team\">{}</div></section>",
            t("AI team · which models they use", "ทีม AI · โมเดลที่แต่ละคนใช้"),
            t("Pin a model per member, or leave it on auto. Uno passes an alias pin every time it calls the member and a hook refuses any other. A Local AI member is called without a model in a uno session through Local AI (its agent file names the model), and with the fallback in any other session. Match = the model used was the one expected; Unknown = not enough to judge. Older version = others already use a newer version of the same model.",
              "ตั้งโมเดลให้สมาชิกแต่ละคน หรือปล่อยเป็นอัตโนมัติ · Uno ใส่โมเดลที่ตั้งไว้ทุกครั้งที่เรียก และ hook จะปฏิเสธโมเดลอื่น · สมาชิก Local AI ถูกเรียกโดยไม่ใส่โมเดลในเซสชัน uno ที่ผ่าน Local AI (ไฟล์ agent ระบุโมเดลไว้แล้ว) และใส่โมเดลสำรองในเซสชันอื่น · ตรง = ใช้โมเดลที่ควรใช้ · ไม่ทราบ = ข้อมูลไม่พอตัดสิน · รุ่นเก่า = คนอื่นใช้โมเดลเดียวกันในรุ่นที่ใหม่กว่าแล้ว"),
            team_table(projects, s))
}

fn security_section(editable: bool) -> String {
    let live_only = if editable { String::new() } else { format!("<p class=\"muted small\">{}</p>", t("Shown when the page is opened through uno-report --serve.", "แสดงเมื่อเปิดหน้านี้ผ่าน uno-report --serve")) };
    format!(
        "<div data-pane=\"security\" hidden><section class=\"card scard\"><div class=\"scard-h\"><h2>{}</h2></div><div class=\"sgrid\">\
         <div class=\"sbox\"><div class=\"muted\">{}</div><b id=\"s-paired\">—</b><div class=\"muted small\">Google Authenticator</div></div>\
         <div class=\"sbox\"><div class=\"muted\">{}</div><b id=\"s-recov-left\">—</b><div class=\"muted small\">{}</div></div>\
         <label class=\"sf\"><span>{}</span><select id=\"s-auto\" data-auto=\"1\" data-old=\"10\" disabled><option value=\"5\">5 min</option><option value=\"10\" selected>10 min</option><option value=\"30\">30 min</option></select></label></div>{live_only}\
         <p class=\"muted small\">{} <code>uno-report --setup-auth</code> {}</p></section>\
         <section class=\"card scard\"><div class=\"scard-h\"><h2>{}</h2><code>settings-history.log</code></div><div id=\"s-hist\"><p class=\"muted\">—</p></div></section></div>",
        t("Security", "ความปลอดภัย"), t("Authenticator app", "แอปยืนยันตัวตน"), t("Recovery codes", "รหัสสำรอง"),
        t("For when the phone is away · each works once", "ใช้ตอนมือถือไม่อยู่ ใช้ได้รหัสละครั้ง"),
        t("Lock again after unlocking", "ล็อกเองหลังปลดล็อก"),
        t("To pair a new phone or issue a new set of recovery codes, run", "ผูกมือถือใหม่หรือออกรหัสสำรองชุดใหม่: รัน"),
        t("in a Terminal on this machine (the page cannot do it, so nobody can pair their own device through a browser). 5 wrong codes pause unlocking: 5 minutes the first time, and the pause doubles each time, up to 24 h. Recovery codes still work during a pause.",
          "ใน Terminal เครื่องนี้ (หน้าเว็บทำไม่ได้ เพื่อไม่ให้ใครผูกเครื่องตัวเองผ่าน browser) · ใส่ผิด 5 ครั้งพักการปลดล็อก ครั้งแรก 5 นาที แล้วเพิ่มเป็นสองเท่าทุกครั้ง สูงสุด 24 ชั่วโมง · ระหว่างพัก รหัสสำรองยังใช้ได้"),
        t("Edit history", "ประวัติการแก้"))
}

fn dialogs() -> String {
    format!(
        "<dialog id=\"s-udlg\" class=\"sdlg\" aria-labelledby=\"s-ut\"><form id=\"s-uform\" autocomplete=\"off\"><h2 id=\"s-ut\">{}</h2>\
         <p>{}</p><label class=\"sf\"><span id=\"s-ulab\">{}</span>\
         <input type=\"text\" id=\"s-code\" class=\"scode\" inputmode=\"numeric\" autocomplete=\"one-time-code\" maxlength=\"6\" aria-describedby=\"s-uerr\"></label>\
         <p id=\"s-uerr\" class=\"serr\" role=\"alert\" hidden></p>\
         <p class=\"muted small\">{} <a href=\"#\" id=\"s-recov\">{}</a> {}</p>\
         <div class=\"sdf\"><button type=\"button\" class=\"sbtn\" id=\"s-ucancel\">{}</button><button type=\"submit\" class=\"sbtn dark\" id=\"s-ugo\">{}</button></div></form></dialog>\
         <dialog id=\"s-cdlg\" class=\"sdlg wide\" aria-labelledby=\"s-ctitle\"><h2 id=\"s-ctitle\"></h2><div id=\"s-cbody\"></div>\
         <p class=\"muted small\">{}</p><p id=\"s-cerr\" class=\"serr\" role=\"alert\" hidden></p>\
         <div class=\"sdf\"><button type=\"button\" class=\"sbtn\" id=\"s-cback\">{}</button><button type=\"button\" class=\"sbtn ok\" id=\"s-csave\">{}</button></div></dialog>",
        t("Unlock to edit", "ปลดล็อกเพื่อแก้ไข"),
        t("Open Google Authenticator on your phone and enter the 6-digit code for UNO.", "เปิดแอป Google Authenticator ในมือถือ แล้วใส่รหัส 6 หลักของ UNO"),
        t("6-digit code", "รหัส 6 หลัก"),
        t("Unlocked for the time set in Security. Phone not here? Use a", "ปลดล็อกแล้วแก้ได้ตามเวลาที่ตั้งไว้ในหมวดความปลอดภัย · มือถือไม่อยู่? ใช้"),
        t("recovery code", "รหัสสำรอง"),
        t("(works once). Not paired yet? Run uno-report --setup-auth.", "(ใช้ได้ครั้งเดียว) · ยังไม่ได้ผูกแอป? รัน uno-report --setup-auth"),
        t("Cancel", "ยกเลิก"), t("Unlock", "ปลดล็อก"),
        t("Only the changed lines are edited; comments and the rest stay. The old copy is kept as .bak and every change is written to the history.",
          "ไฟล์ถูกแก้เฉพาะบรรทัดที่เปลี่ยน คอมเมนต์และส่วนอื่นคงเดิม · เก็บสำเนาเดิมไว้ที่ .bak · ลงประวัติการแก้"),
        t("Back to editing", "กลับไปแก้"), t("Save", "บันทึก"))
}

const LOCK_ICON: &str = "<svg class=\"ic\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.8\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><rect x=\"4\" y=\"11\" width=\"16\" height=\"10\" rx=\"2\"/><path d=\"M8 11V7a4 4 0 0 1 8 0v4\"/></svg>";

/// The Settings view without the team table (see `settings_view_with_team`).
pub fn settings_view(s: Option<&Snapshot>, mode: &PageMode, token: Option<&str>) -> String {
    settings_view_with_team(s, mode, token, &[])
}

/// The Settings view. `s` is None when the files could not be read. Editing is possible only in
/// a live page that carries a token; anywhere else every control stays disabled.
pub(crate) fn settings_view_with_team(s: Option<&Snapshot>, mode: &PageMode, token: Option<&str>, projects: &[Project]) -> String {
    let editable = matches!(mode, PageMode::Live) && token.is_some();
    let watch = match mode { PageMode::File { watch } => *watch, PageMode::Live => None };
    let n = s.map(|s| s.registry.len()).unwrap_or(0);
    let menu: String = [("display", t("Display", "การแสดงผล"), t("This browser", "เบราว์เซอร์นี้")),
                        ("project", t("Project", "โครงการ"), t(&format!("{n} projects"), &format!("{n} โครงการ"))),
                        ("team", t("AI team", "ทีม AI"), t("12 members + /core:go", "12 คน + /core:go")),
                        ("security", t("Security", "ความปลอดภัย"), t("Authenticator · history", "Authenticator · ประวัติ"))]
        .iter().map(|(id, label, note)| format!("<button type=\"button\" class=\"smi{}\" data-sec=\"{id}\" aria-current=\"{}\"><span>{label}</span><small>{note}</small></button>",
                                              if *id == "project" { " on" } else { "" }, *id == "project")).collect();
    let lock = if editable {
        format!("<section id=\"s-lock\" class=\"card slock\" data-state=\"locked\"><div class=\"slock-t\">{LOCK_ICON}\
                 <span data-for=\"locked\"><b>{}</b> <span class=\"muted\">{}</span></span>\
                 <span data-for=\"unlocked\"><b>{}</b> <span class=\"ok\">{} <b id=\"s-left\">--:--</b> · {}</span></span></div>\
                 <button type=\"button\" id=\"s-unlock\" class=\"sbtn dark\" data-for=\"locked\">{}</button>\
                 <button type=\"button\" id=\"s-lockbtn\" class=\"sbtn\" data-for=\"unlocked\">{}</button></section>",
                t("Locked", "ล็อกอยู่"), t("Project values, the AI team and security can only be read.", "ค่าโครงการ ทีม AI และความปลอดภัยดูได้อย่างเดียว"),
                t("Unlocked", "ปลดล็อกแล้ว"), t("Editable · locks itself in", "แก้ได้ · ล็อกเองใน"), t("every save asks you to confirm", "บันทึกทุกครั้งต้องกดยืนยัน"),
                t("Unlock to edit", "ปลดล็อกเพื่อแก้ไข"), t("Lock now", "ล็อกตอนนี้"))
    } else {
        // a live page without a token comes from a server started on other folders
        let why = if matches!(mode, PageMode::Live) {
            t("Editing works only when --data and --uno are the default folders (~/UNO/data, ~/UNO/uno).",
              "แก้ค่าได้เฉพาะเมื่อ --data และ --uno เป็นโฟลเดอร์ปกติ (~/UNO/data, ~/UNO/uno)")
        } else {
            t("Editing needs uno-report --serve", "แก้ได้เมื่อเปิดผ่าน uno-report --serve")
        };
        format!("<section id=\"s-lock\" class=\"card slock\" data-state=\"readonly\"><div class=\"slock-t\">{LOCK_ICON}<span data-for=\"readonly\"><b>{}</b> <span class=\"muted\">{why}</span></span></div></section>",
                t("Read only", "ดูอย่างเดียว"))
    };
    let editing = if editable {
        format!("<div id=\"s-bar\" class=\"sbar\" hidden><span id=\"s-bart\"></span><button type=\"button\" class=\"sbtn ghostd\" id=\"s-discard\">{}</button>\
                 <button type=\"button\" class=\"sbtn light\" id=\"s-review\">{}</button></div><p id=\"s-msg\" class=\"smsg\" role=\"status\" hidden></p>{}",
                t("Cancel", "ยกเลิก"), t("Review and save", "ตรวจแล้วบันทึก"), dialogs())
    } else {
        String::new()
    };
    format!(
        "<div class=\"shead\"><h1>{}</h1><p class=\"muted\">{}</p></div>{lock}{editing}\
         <div class=\"scols\"><div class=\"smenu\" role=\"group\" aria-label=\"Settings sections\">{menu}</div><div class=\"spanes\">{}{}{}{}</div></div>",
        t("Settings", "ตั้งค่า"),
        t("Anyone can look · changing UNO's values needs the 6-digit code from Google Authenticator · display choices stay in this browser and need no unlock.",
          "ดูได้ทุกคน · แก้ค่าของ UNO ต้องปลดล็อกด้วยรหัส 6 หลักจาก Google Authenticator · ค่าการแสดงผลเก็บในเบราว์เซอร์นี้ ไม่ต้องปลดล็อก"),
        display_section(watch), project_section(s), team_section(projects, s), security_section(editable))
}

#[cfg(test)]
mod tests {
    use super::*;
    use domain::AuditRecord;

    /// One project with token stops `(day, member, model, expected)`, all in session `s1`.
    fn used(stops: &[(u8, &str, &str, &str)]) -> Vec<Project> {
        let mut p = Project { name: "a".into(), ..Default::default() };
        for (day, name, model, expected) in stops {
            p.apply(&AuditRecord { action: "tokens".into(), time: format!("2026-01-{day:02}T03:00:00+00:00"), session: "s1".into(), name: name.to_string(),
                                   model: model.to_string(), expected: expected.to_string(), tokens: [1000, 0, 0, 0], ..Default::default() });
        }
        p.finish();
        vec![p]
    }

    fn mu_row(table: &str) -> &str {
        table.split("<tr data-member=\"Mu\">").nth(1).and_then(|r| r.split("</tr>").next()).expect("Mu's row")
    }

    #[test]
    fn alias_options_show_the_version_last_used() {
        let tb = team_table(&used(&[(1, "uno", "claude-opus-5-5", ""), (2, "uno", "claude-opus-5-6", "")]), None);
        let mu = mu_row(&tb);
        assert!(mu.contains("<option value=\"opus\">Opus (ล่าสุดที่ใช้ / last used: 5.6)</option>"), "{mu}");
        assert!(mu.contains("<option value=\"haiku\">Haiku</option>"), "never used: plain name: {mu}");
        let fallback = tb.split("data-field=\"local_fallback\"").nth(1).unwrap().split("</select>").next().unwrap();
        assert!(fallback.contains("<option value=\"opus\">Opus (ล่าสุดที่ใช้ / last used: 5.6)</option>"), "{fallback}");
    }

    #[test]
    fn team_table_flags_an_older_version() {
        let tb = team_table(&used(&[(1, "uno", "claude-opus-5-6", ""), (2, "core:developer", "claude-opus-5-5", "opus")]), None);
        let mu = mu_row(&tb);
        assert!(mu.contains("Older version (5.5, others on 5.6)") && mu.contains("รุ่นเก่า (5.5 คนอื่นใช้ 5.6)"), "{mu}");
        assert!(!mu.contains(">Match<"), "{mu}");
    }

    #[test]
    fn mismatch_wins_over_older_version() {
        let tb = team_table(&used(&[(1, "uno", "claude-opus-5-6", ""), (2, "core:developer", "claude-opus-5-5", "sonnet")]), None);
        let mu = mu_row(&tb);
        assert!(mu.contains("Mismatch (1×)") && !mu.contains("Older version"), "{mu}");
    }

    #[test]
    fn an_old_mismatch_does_not_hide_an_older_version() {
        let tb = team_table(&used(&[(1, "core:developer", "claude-haiku-5-5", "opus"), (2, "uno", "claude-opus-5-6", ""), (3, "core:developer", "claude-opus-5-5", "opus")]), None);
        let mu = mu_row(&tb);
        assert!(mu.contains("Mismatch (1×)") && mu.contains("Older version (5.5, others on 5.6)"), "{mu}");
    }
}
