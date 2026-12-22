//! Does the model a member used match the one it should use? (v0.5.47, `tokens.log`)
use std::collections::BTreeSet;

use crate::TokenUse;

/// How one stop's model compares with the model the member should use.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Fit {
    Match,
    Mismatch,
    /// Not enough to judge: no model name, or no pin and no Uno line in that session.
    Unknown,
    /// Uno itself: it sets the session's model, so it is not judged.
    Lead,
}

const ALIASES: [&str; 4] = ["opus", "sonnet", "haiku", "fable"];

/// `expected` is the member's pinned `model:` ("" = none): an alias matches a model name that
/// contains it, anything else must be equal. With no pin the member should use one of the models
/// Uno used in the same session (`lead_models`; Uno may switch with /model).
pub fn fit(model: &str, expected: &str, lead_models: &BTreeSet<String>) -> Fit {
    if model.is_empty() {
        return Fit::Unknown;
    }
    let pin = expected.trim().to_ascii_lowercase();
    if !pin.is_empty() && pin != "inherit" {
        let ok = if ALIASES.contains(&pin.as_str()) { model.to_ascii_lowercase().contains(&pin) } else { model == expected.trim() };
        return if ok { Fit::Match } else { Fit::Mismatch };
    }
    if lead_models.is_empty() {
        Fit::Unknown
    } else if lead_models.contains(model) {
        Fit::Match
    } else {
        Fit::Mismatch
    }
}

/// Token use of one member on one model, with how its stops compared.
#[derive(Default, Clone, Debug, PartialEq)]
pub struct ModelRow {
    pub member: String,
    pub model: String,
    pub tokens: TokenUse,
    pub stops: usize,
    pub mismatches: usize,
    pub unknown: usize,
    /// Uno's own row: not judged.
    pub lead: bool,
    /// First and last time of use, as logged ("" = no time known) (v0.5.58).
    pub first: String,
    pub last: String,
}

impl ModelRow {
    /// Widens the time range; an empty time is ignored.
    pub fn seen(&mut self, first: &str, last: &str) {
        if !first.is_empty() && (self.first.is_empty() || first < self.first.as_str()) {
            self.first = first.to_string();
        }
        if last > self.last.as_str() {
            self.last = last.to_string();
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn fit_by_pin_alias_or_lead_models() {
        let lead: BTreeSet<String> = ["claude-opus-5-5".to_string(), "claude-sonnet-5-5".to_string()].into();
        assert_eq!(fit("", "opus", &lead), Fit::Unknown);
        assert_eq!(fit("claude-opus-5-5", "opus", &lead), Fit::Match);
        assert_eq!(fit("claude-opus-5-5", "Opus", &lead), Fit::Match);
        assert_eq!(fit("claude-haiku-5-5", "sonnet", &lead), Fit::Mismatch);
        assert_eq!(fit("qwen3-coder:30b", "qwen3-coder:30b", &lead), Fit::Match);
        assert_eq!(fit("claude-opus-5-5", "qwen3.8:27b", &lead), Fit::Mismatch);
        assert_eq!(fit("claude-sonnet-5-5", "", &lead), Fit::Match);
        assert_eq!(fit("qwen3-coder:30b", "", &lead), Fit::Mismatch);
        assert_eq!(fit("claude-opus-5-5", "", &BTreeSet::new()), Fit::Unknown);
    }
}
