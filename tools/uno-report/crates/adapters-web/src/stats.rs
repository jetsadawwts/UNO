//! The Stats tab (v0.5.49): every chart, for all projects or one, behind the same filter chips.

use domain::Project;


/// All projects' charts (`*`) and one block per project, shown one at a time by the filter chips.
pub(crate) fn stats_view(projects: &[Project]) -> String {
    let mut out = crate::home::chips(projects);
    out += &format!("<div class=\"fblock\" data-proj=\"*\">{}</div>", crate::views::overview_charts(projects));
    for (i, p) in projects.iter().enumerate() {
        out += &format!("<div class=\"fblock\" data-proj=\"p{i}\">{}</div>", crate::project_page::stats(p));
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::home::tests::sample;

    #[test]
    fn all_projects_block_is_the_old_overview_charts_and_each_project_has_one() {
        let ps = sample();
        let s = stats_view(&ps);
        let star = s.split("data-proj=\"*\">").nth(1).unwrap();
        assert!(star.starts_with(&crate::views::overview_charts(&ps)), "the * block holds exactly the old overview charts");
        assert_eq!(s.matches("class=\"fblock\" data-proj=").count(), 3, "* plus one per project");
        assert!(s.contains("data-f=\"*\"") && s.contains("data-f=\"p0\"") && s.contains("data-f=\"p1\""));
    }
}
