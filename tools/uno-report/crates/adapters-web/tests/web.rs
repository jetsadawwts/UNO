use adapters_web::*;
use app::ports::*;
use app::Dashboard;
use domain::{AuditRecord, Task};
use std::collections::BTreeMap;

struct Store;
impl ProjectStore for Store {
    fn projects(&self) -> Result<Vec<ProjectFiles>, String> {
        let r = AuditRecord { event: "smoke".into(), time: "2026-01-01T00:00".into(), ..Default::default() };
        Ok(vec![ProjectFiles { name: "alpha".into(), audit: vec![r], tasks: vec![Task { id: "T1".into(), title: "x".into(), status: "open".into(), ..Default::default() }], ..Default::default() }])
    }
    fn stamp(&self) -> String { "s".into() }
}
struct Man;
impl ManualSource for Man {
    fn manual(&self) -> ManualText { ManualText { en: Some("# Hi".into()), th: None, location: "/m/manual.md".into() } }
}
struct Sess(Option<BTreeMap<String, usize>>);
impl SessionProbe for Sess {
    fn open_sessions(&self) -> Option<BTreeMap<String, usize>> { self.0.clone() }
}
struct Clk;
impl Clock for Clk {
    fn now(&self) -> String { "2026-01-15 09:30".into() }
}

#[test]
fn file_page_has_no_live_flag_and_watch_note() {
    let d = app::build_dashboard(&Store, &Sess(None), &Clk).unwrap();
    let page = render_page(&d, &Man.manual(), "/d", &PageMode::File { watch: Some(5) }, None, None);
    assert!(!page.contains("window.UNO_LIVE=true;"));
    assert!(page.contains("regenerated every 5 min"));
}

#[test]
fn sessions_unknown_panel() {
    let d = app::build_dashboard(&Store, &Sess(None), &Clk).unwrap();
    let page = render_page(&d, &Man.manual(), "/d", &PageMode::Live, None, None);
    assert!(page.contains("data-sessions=\"?\""));
    assert!(page.contains("? open session(s)"));
}

#[test]
fn sessions_known_panel() {
    let d: Dashboard = app::build_dashboard(&Store, &Sess(Some(BTreeMap::from([("alpha".into(), 2)]))), &Clk).unwrap();
    let page = render_page(&d, &Man.manual(), "/d", &PageMode::Live, None, None);
    assert!(page.contains("data-sessions=\"2\""));
}

#[test]
fn manual_only_en_copies_to_th() {
    let h = manual_html(&ManualText { en: Some("# A".into()), th: None, location: "/m".into() });
    assert_eq!(h, "<div class=\"l-en\"><h1>A</h1>\n</div><div class=\"l-th\"><h1>A</h1>\n</div>");
}

#[test]
fn manual_only_th_copies_to_en() {
    let h = manual_html(&ManualText { en: None, th: Some("# ก".into()), location: "/m".into() });
    assert_eq!(h, "<div class=\"l-en\"><h1>ก</h1>\n</div><div class=\"l-th\"><h1>ก</h1>\n</div>");
}

#[test]
fn manual_none_shows_location_message() {
    let h = manual_html(&ManualText { en: None, th: None, location: "/m/manual.md".into() });
    assert!(h.contains("No manual found at /m/manual.md — add manual.md there and run again."));
    assert!(h.contains("ไม่พบคู่มือที่ /m/manual.md — วางไฟล์ manual.md ไว้แล้วรันใหม่"));
}

#[test]
fn records_without_full_time_do_not_panic() {
    struct Odd;
    impl ProjectStore for Odd {
        fn projects(&self) -> Result<Vec<ProjectFiles>, String> {
            let a = AuditRecord { event: "plan-approved".into(), task: "T1".into(), ..Default::default() };
            let b = AuditRecord { event: "smoke".into(), time: "2026".into(), ..Default::default() };
            Ok(vec![ProjectFiles { name: "alpha".into(), audit: vec![a, b], tasks: vec![], ..Default::default() }])
        }
        fn stamp(&self) -> String { String::new() }
    }
    let d = app::build_dashboard(&Odd, &Sess(None), &Clk).unwrap();
    let page = render_page(&d, &Man.manual(), "/d", &PageMode::Live, None, None);
    assert!(page.contains("alpha"));
}

#[test]
fn live_page_has_socket_script() {
    let d = app::build_dashboard(&Store, &Sess(None), &Clk).unwrap();
    let page = render_page(&d, &Man.manual(), "/d", &PageMode::Live, None, None);
    assert!(page.contains("new WebSocket") && page.contains("/ws"));
    assert!(page.contains("fetch('/version'"), "polling stays as the fallback");
    let file = render_page(&d, &Man.manual(), "/d", &PageMode::File { watch: None }, None, None);
    assert!(!file.contains("new WebSocket"));
}

#[test]
fn stats_tab_filter_chips_and_hidden_picker_are_wired() {
    let d = app::build_dashboard(&Store, &Sess(None), &Clk).unwrap();
    let page = render_page(&d, &Man.manual(), "/d", &PageMode::Live, None, None);
    assert!(page.contains("data-v=\"stats\"") && page.contains("<div id=\"stats\" class=\"view\">"), "Stats tab");
    assert!(!page.contains("class=\"pbar\""), "the old back bar is gone");
    assert!(page.contains("<select id=\"psel\" hidden"), "picker kept for Office and live updates, hidden");
    assert!(page.contains("put('filter',f)") && page.contains("S('filter','*')") && page.contains("function filter("), "filter chips remember their choice");
    assert!(page.contains("['dash','stats','ofc-data','manual','s-team']"), "a full refresh also refills the Stats tab");
}

#[test]
fn page_script_keeps_choices_and_old_css_is_gone() {
    let d = app::build_dashboard(&Store, &Sess(None), &Clk).unwrap();
    let page = render_page(&d, &Man.manual(), "/d", &PageMode::Live, None, None);
    assert!(page.contains("function filter(f,save)") && page.contains("if(save)put('filter',f)"), "a fallback never overwrites the saved choice");
    assert!(page.contains("details[data-k]"), "open <details> are remembered by key, not position");
    assert!(page.contains("aria-selected") && page.contains("aria-pressed") && page.contains("ArrowRight"), "tab and toggle state for screen readers and keys");
    assert!(page.contains("function fillStats("), "project Stats tab borrows the charts from #stats");
    assert!(page.contains("'.livecard,.pcard'"), "live lines on cards age like the team panel's");
    assert!(!page.contains(".pbar") && !page.contains("tr.go"), "old back bar and summary-table rules are gone");
    assert!(page.contains("details.more{margin-top:0}"), "a folded list sits right under the rows, without the old 22 px gap");
}

// ---- Settings tab (Task 7)

fn snap() -> domain::Snapshot {
    let entry = |name: &str, tier: &str, autonomy: &str| domain::RegistryEntry {
        name: name.into(), tier: tier.into(), wave: "1".into(), owner: "JWT".into(), autonomy: autonomy.into(),
        onboarding: "done".into(), notes: "x <b>".into(), linked: if name == "alpha" { vec!["beta".into(), "web-portal".into()] } else { vec![] },
    };
    let mut s = domain::Snapshot { registry: vec![entry("alpha", "internal", "L1"), entry("beta", "sensitive", "L2")], ..Default::default() };
    let pv: BTreeMap<String, String> = [("Run", "npm run dev"), ("Health", "http://localhost:5173/health"), ("Allowed hosts", "localhost, staging.alpha.test"), ("Data", "none")]
        .into_iter().map(|(k, v)| (k.to_string(), v.to_string())).collect();
    s.preview.insert("alpha".into(), pv);
    s.zones.insert("alpha".into(), (vec![".env*".into(), "infra/prod/**".into()], vec!["src/auth/**".into()]));
    s
}

fn settings_page(mode: &PageMode, token: Option<&str>, s: Option<&domain::Snapshot>) -> String {
    let d = app::build_dashboard(&Store, &Sess(None), &Clk).unwrap();
    render_page(&d, &Man.manual(), "/d", mode, token, s)
}

/// The Settings view of a page: from its `<div id="settings"` to the script that follows.
fn settings_part(page: &str) -> &str {
    let from = page.find("<div id=\"settings\" class=\"view\">").expect("settings view");
    let rest = &page[from..];
    &rest[..rest.find("<script>").unwrap_or(rest.len())]
}

#[test]
fn settings_tab_replaces_the_gear_dialog() {
    let page = settings_page(&PageMode::Live, Some("abc"), Some(&snap()));
    assert!(!page.contains("<dialog id=\"settings\"") && !page.contains("id=\"gear\""), "the gear dialog is gone");
    assert!(page.contains("<button data-v=\"settings\">"), "nav button");
    assert!(page.contains("<div id=\"settings\" class=\"view\">"), "view");
    let v = settings_part(&page);
    for sec in ["display", "project", "team", "security"] {
        assert!(v.contains(&format!("data-sec=\"{sec}\"")), "menu {sec}");
    }
    assert!(v.contains("inputmode=\"numeric\"") && v.contains("autocomplete=\"one-time-code\"") && v.contains("maxlength=\"6\""), "one numeric code input");
    assert!(v.contains("ตรวจแล้วบันทึก") && v.contains("ยกเลิก"), "bottom bar");
    assert!(v.contains("alpha") && v.contains("beta"), "project chips");
    assert!(v.contains("x &lt;b&gt;"), "values are escaped");
}

#[test]
fn file_mode_settings_are_read_only_and_say_how_to_edit() {
    let page = settings_page(&PageMode::File { watch: None }, None, Some(&snap()));
    let v = settings_part(&page);
    assert!(v.contains("แก้ได้เมื่อเปิดผ่าน uno-report --serve") && v.contains("Editing needs uno-report --serve"));
    assert!(!v.contains("id=\"s-unlock\""), "no unlock button");
    assert!(v.contains("data-state=\"readonly\""));
    for tag in v.split('<').filter(|t| t.starts_with("input") || t.starts_with("select") || t.starts_with("textarea") || t.starts_with("button")) {
        if tag.contains("data-file=") {
            assert!(tag.contains(" disabled"), "editable control must be disabled: <{tag}");
        }
    }
    // unreadable store: the page still renders, with a note
    let none = settings_page(&PageMode::File { watch: None }, None, None);
    assert!(settings_part(&none).contains("อ่านค่าตั้งค่าไม่ได้"));
}

#[test]
fn every_editable_control_names_its_file_and_field() {
    let page = settings_page(&PageMode::Live, Some("abc"), Some(&snap()));
    let v = settings_part(&page);
    let (mut n, mut files) = (0, std::collections::BTreeSet::new());
    for tag in v.split('<').filter(|t| t.starts_with("input") || t.starts_with("select") || t.starts_with("textarea")) {
        if !tag.contains("data-file=") { continue }
        n += 1;
        assert!(tag.contains("data-project=\"") && tag.contains("data-field=\""), "<{tag}");
        assert!(tag.contains(" disabled"), "locked until unlocked: <{tag}");
        files.insert(tag.split("data-file=\"").nth(1).unwrap().split('"').next().unwrap().to_string());
    }
    assert!(n >= 8, "{n} controls");
    assert!(files.contains("registry") && files.contains("preview"), "{files:?}");
    // groups and lists carry the same three attributes
    assert!(v.contains("class=\"slv\" data-file=\"registry\" data-project=\"alpha\" data-field=\"autonomy\" data-old=\"L1\""), "autonomy group");
    assert!(v.contains("data-file=\"zones\" data-project=\"alpha\" data-field=\"forbidden\""), "zones");
    assert!(v.contains("data-file=\"preview\" data-project=\"alpha\" data-field=\"Allowed hosts\""), "hosts");
    assert!(v.contains("staging.alpha.test") && v.contains("infra/prod/**") && v.contains("src/auth/**"));
    assert!(v.contains("projects.yaml") && v.contains("project-profile.md") && v.contains("zones"), "each card shows its file");
}

#[test]
fn live_mode_page_carries_a_token_meta_and_file_mode_does_not() {
    let live = settings_page(&PageMode::Live, Some("ab12"), Some(&snap()));
    assert!(live.contains("<meta name=\"uno-token\" content=\"ab12\">"));
    assert!(live.contains("X-UNO-Token") && live.contains("/api/unlock") && live.contains("/api/settings") && live.contains("/api/lock"));
    assert!(settings_part(&live).contains("id=\"s-unlock\"") && settings_part(&live).contains("data-state=\"locked\""));
    let file = settings_page(&PageMode::File { watch: None }, None, Some(&snap()));
    assert!(!file.contains("uno-token\" content"));
}

#[test]
fn display_keys_are_the_old_local_storage_keys() {
    let page = settings_page(&PageMode::File { watch: Some(5) }, None, Some(&snap()));
    let v = settings_part(&page);
    for k in ["lang", "theme", "reload", "window", "start", "live", "srv"] {
        assert!(v.contains(&format!("class=\"seg\" data-key=\"{k}\" data-ls=\"uno-{k}\"")), "{k}");
    }
    assert!(v.contains("id=\"s-day\"") && v.contains("id=\"s-night\""), "theme hours");
    assert!(v.contains("regenerated every 5 min"), "watch note");
    assert!(page.contains("function put(k,v){try{localStorage.setItem('uno-'+k,v)}catch(e){}}"), "same writer");
    for dead in ["name=\"s-lang\"", "id=\"s-reset\"\" "] {
        assert!(!v.contains(dead), "{dead}");
    }
    assert!(v.contains("id=\"s-reset\""), "reset to defaults stays");
}

#[test]
fn team_table_has_a_select_per_member_disabled_when_locked() {
    let mut sn = snap();
    sn.team.insert("security-reviewer".into(), "opus".into());
    let page = settings_page(&PageMode::Live, Some("abc"), Some(&sn));
    let team = page.split("id=\"s-team\"").nth(1).expect("team pane").split("</table>").next().unwrap();
    for m in ["Alpha", "Beta", "Gamma", "Delta", "Epsilon", "Zeta", "Eta", "Theta", "Iota", "Kappa", "Lambda", "Mu"] {
        assert!(team.contains(&format!("<td>{m}</td>")), "{m}");
    }
    assert_eq!(team.matches("<tr data-member=").count(), 12, "twelve members, not Uno");
    for id in domain::MEMBER_IDS {
        let tag = team.split("<select ").find(|t| t.contains(&format!("data-field=\"{id}\""))).unwrap_or_else(|| panic!("select for {id}"));
        let tag = tag.split('>').next().unwrap();
        assert!(tag.contains("data-file=\"team\"") && tag.contains("data-project=\"\"") && tag.contains(" disabled"), "{id}: <{tag}");
    }
    assert_eq!(team.matches("<select ").count(), 12);
    assert_eq!(team.split("</tr>").next().unwrap().matches("<th>").count(), 4, "four columns");
    assert!(team.contains("<th><span class=\"l-en\">Used</span><span class=\"l-th\">ใช้จริง</span></th>") && !team.contains("7 วัน") && !team.contains("7 days"));
    let eps = team.split("data-field=\"security-reviewer\"").nth(1).unwrap().split("</select>").next().unwrap();
    assert!(eps.starts_with(" data-old=\"opus\"") && eps.contains("<option value=\"opus\" selected>"), "{eps}");
    let alpha = team.split("data-field=\"intake-triager\"").nth(1).unwrap().split("</select>").next().unwrap();
    assert!(alpha.contains("data-old=\"auto\"") && alpha.contains("<option value=\"auto\" selected>"), "unpinned shows auto");
    for v in ["auto", "inherit", "opus", "sonnet", "haiku"] {
        assert!(alpha.contains(&format!("<option value=\"{v}\"")), "{v}");
    }
    assert!(alpha.contains("อัตโนมัติ") && alpha.contains("ตามตัวหลัก"));
    assert!(!page.contains("แก้ได้ใน v0.5.53") && !page.contains("Editable in v0.5.53"), "the read-only note is gone");
    assert!(!team.contains("team-models.json อ่านไม่ได้"), "no warning when the file is fine");
    // a file page edits nothing: still disabled, same controls
    let file = settings_page(&PageMode::File { watch: None }, None, Some(&sn));
    assert!(file.split("id=\"s-team\"").nth(1).unwrap().contains("data-field=\"developer\" data-old=\"auto\" aria-label=\"developer\" disabled"));
}

#[test]
fn team_error_shows_a_warning() {
    let mut sn = snap();
    sn.team_error = true;
    let page = settings_page(&PageMode::Live, Some("abc"), Some(&sn));
    let team = page.split("id=\"s-team\"").nth(1).unwrap();
    assert!(team.contains("team-models.json อ่านไม่ได้ ทุกคนใช้แบบอัตโนมัติ") && team.contains("~/UNO/data/team-models.json"), "Thai warning with the fix");
    assert!(team.contains("team-models.json cannot be read") && team.contains("fix or delete it by hand"), "English warning");
    // the overview gets one Model item for project UNO
    let dash = page.split("id=\"settings\"").next().unwrap();
    assert_eq!(dash.matches("team-models.json อ่านไม่ได้").count(), 1, "one attention item");
    assert!(dash.contains("<span class=\"att-p\">UNO</span>"));
    // and none when the file is fine
    assert!(!settings_page(&PageMode::Live, Some("abc"), Some(&snap())).split("id=\"settings\"").next().unwrap().contains("team-models.json"));
}

#[test]
fn pause_copy_says_it_doubles_and_recovery_codes_still_work() {
    let page = settings_page(&PageMode::Live, Some("abc"), Some(&snap()));
    let view = settings_part(&page);
    assert!(view.contains("doubles each time") && view.contains("up to 24 h"), "English pause rule");
    assert!(view.contains("Recovery codes still work during a pause"));
    assert!(view.contains("เพิ่มเป็นสองเท่า") && view.contains("รหัสสำรองยังใช้ได้"), "Thai pause rule");
    assert!(!view.contains("pause unlocking for 5 minutes."), "the flat 5-minute claim is gone");
    assert!(!page.contains("before a 5-minute pause"), "the unlock dialog script no longer says 5 minutes flat");
}

#[test]
fn newer_team_file_shows_a_warning_and_locks_the_selects() {
    let mut sn = snap();
    sn.team_newer = true;
    let page = settings_page(&PageMode::Live, Some("abc"), Some(&sn));
    let team = page.split("id=\"s-team\"").nth(1).unwrap();
    assert!(team.contains("newer version") && team.contains("update uno-report"), "English warning");
    assert!(team.contains("เวอร์ชันใหม่กว่า"), "Thai warning");
    assert!(!team.contains("cannot be read"), "not the unreadable message");
    assert!(team.contains("data-field=\"developer\" data-old=\"auto\" aria-label=\"developer\" data-locked disabled"), "selects stay locked");
    let ok = settings_page(&PageMode::Live, Some("abc"), Some(&snap()));
    assert!(!ok.split("id=\"s-team\"").nth(1).unwrap().contains("aria-label=\"developer\" data-locked"));
    assert!(page.contains("hasAttribute('data-locked')"), "page script keeps locked selects disabled");
}

// ---- Linked projects (v0.5.54, Task 5)

struct LinkStore;
impl ProjectStore for LinkStore {
    fn projects(&self) -> Result<Vec<ProjectFiles>, String> {
        let row = |id: &str, status: &str, notes_from: Option<(&str, &str)>, cross: &[(&str, &str)]| Task {
            id: id.into(), title: format!("task {id}"), status: status.into(), priority: "P2".into(),
            cross_deps: cross.iter().map(|(p, t)| (p.to_string(), t.to_string())).collect(),
            origin: notes_from.map(|(p, t)| (p.to_string(), t.to_string())), ..Default::default()
        };
        let mut cross = BTreeMap::new();
        cross.insert(("his-api".to_string(), "T5".to_string()), domain::Cross::Open);
        Ok(vec![
            ProjectFiles { name: "web-portal".into(), linked: vec!["his-api".into(), "auth-service".into()],
                tasks: vec![row("T1", "ready", None, &[("his-api", "T5")]), row("T2", "proposed", Some(("his-api", "T5")), &[("his-api", "T9")]), row("T3", "proposed", None, &[])],
                cross, ..Default::default() },
            ProjectFiles { name: "his-api".into(), linked: vec!["web-portal".into()], tasks: vec![row("T5", "in-progress", None, &[])], ..Default::default() },
            ProjectFiles { name: "solo".into(), tasks: vec![row("T1", "ready", None, &[])], ..Default::default() },
        ])
    }
    fn stamp(&self) -> String { "s".into() }
}

fn link_page() -> String {
    let d = app::build_dashboard(&LinkStore, &Sess(None), &Clk).unwrap();
    render_page(&d, &Man.manual(), "/d", &PageMode::File { watch: None }, None, None)
}

/// The project card whose title is `name`, up to its closing tag.
fn card_of<'a>(page: &'a str, name: &str) -> &'a str {
    let from = page.find(&format!("<span class=\"pc-top\"><b>{name}</b>")).expect("card");
    page[from..].split("</a>").next().unwrap()
}

#[test]
fn card_lists_linked_projects() {
    let page = link_page();
    let c = card_of(&page, "web-portal");
    assert!(c.contains("Works with his-api, auth-service") && c.contains("ทำงานร่วมกับ his-api, auth-service"), "{c}");
    assert!(!card_of(&page, "solo").contains("Works with"), "an unlinked project gets no line");
}

#[test]
fn task_from_other_project_shows_origin() {
    let page = link_page();
    assert!(page.contains("from his-api T5") && page.contains("จาก his-api T5"), "badge");
    // in the needs-attention list, next to the approval row, and in the project's task table
    let att = page.split("class=\"att\"").find(|a| a.contains("T2 waits for your approval")).expect("approval row");
    let row = att.split("</a>").next().unwrap();
    let title = row.split("class=\"att-t\">").nth(1).unwrap().split("</span><span class=\"att-p\"").next().unwrap();
    assert!(title.contains("จาก his-api T5"), "the badge sits inside the title element: {row}");
    let tbl = page.split("<tr data-g=\"queue\"><td>T2</td>").nth(1).expect("task row").split("</tr>").next().unwrap();
    assert!(tbl.contains("from his-api T5"), "{tbl}");
    let t3 = page.split("<tr data-g=\"queue\"><td>T3</td>").nth(1).unwrap().split("</tr>").next().unwrap();
    assert!(!t3.contains("his-api"), "a task with no origin has no badge");
}

struct UpperStore;
impl ProjectStore for UpperStore {
    fn projects(&self) -> Result<Vec<ProjectFiles>, String> {
        let t = |id: &str, status: &str, origin: Option<(&str, &str)>, cross: &[(&str, &str)]| Task {
            id: id.into(), title: format!("task {id}"), status: status.into(), priority: "P2".into(),
            cross_deps: cross.iter().map(|(p, t)| (p.to_string(), t.to_string())).collect(),
            origin: origin.map(|(p, t)| (p.to_string(), t.to_string())), ..Default::default()
        };
        let mut cross = BTreeMap::new();
        cross.insert(("BR-API".to_string(), "T5".to_string()), domain::Cross::Open);
        Ok(vec![
            ProjectFiles { name: "uno-sandbox".into(), linked: vec!["BR-API".into()],
                tasks: vec![t("T1", "ready", None, &[("BR-API", "T5")]), t("T2", "proposed", Some(("BR-API", "T5")), &[])], cross, ..Default::default() },
            ProjectFiles { name: "BR-API".into(), linked: vec!["uno-sandbox".into()], tasks: vec![t("T5", "in-progress", None, &[])], ..Default::default() },
        ])
    }
    fn stamp(&self) -> String { "s".into() }
}

#[test]
fn upper_case_project_names_show_in_badge_and_wait() {
    let d = app::build_dashboard(&UpperStore, &Sess(None), &Clk).unwrap();
    let page = render_page(&d, &Man.manual(), "/d", &PageMode::File { watch: None }, None, None);
    assert!(page.contains("from BR-API T5") && page.contains("จาก BR-API T5"), "badge");
    assert!(page.contains("waits for BR-API T5") && page.contains("รอ BR-API T5"), "open cross wait");
    assert!(card_of(&page, "uno-sandbox").contains("Works with BR-API"), "card");
}

#[test]
fn waiting_on_other_project_is_named() {
    let page = link_page();
    assert!(page.contains("waits for his-api T5") && page.contains("รอ his-api T5"), "open cross wait");
    assert!(page.contains("waits for his-api T9 (not found)") && page.contains("รอ his-api T9 (ไม่พบงานนี้)"), "unknown cross task");
}

#[test]
fn settings_shows_links_read_only() {
    let page = settings_page(&PageMode::Live, Some("abc"), Some(&snap()));
    let v = settings_part(&page);
    assert!(v.contains("Links: beta, web-portal") && v.contains("ลิงก์: beta, web-portal") && v.contains("/core:link"), "line with the command");
    let line = v.split("class=\"slinks muted small\"").nth(1).unwrap().split("</p>").next().unwrap();
    assert!(!line.contains("<input") && !line.contains("data-field"), "no control: {line}");
    assert_eq!(v.matches("class=\"slinks muted small\"").count(), 1, "beta has no links, so no line");
}

#[test]
fn linked_field_cannot_be_saved() {
    let ch = domain::Change { file: domain::SettingFile::Registry, project: "alpha".into(), field: "linked".into(), old: "[beta]".into(), new: "[]".into(), confirm: None };
    let e = domain::validate(&[ch], &snap());
    assert_eq!(e.len(), 1);
    assert!(e[0].en.contains("/core:link"), "{e:?}");
}
