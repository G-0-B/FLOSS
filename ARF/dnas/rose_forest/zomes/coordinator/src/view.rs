//! Which view a triple query was read from (RFC-003, points 2 to 4).
//!
//! A view decides whose claims a reader sees. It never says a claim is true,
//! never scores or ranks, and is a local reading: peers do not validate it.

use hdk::prelude::*;

/// Every claim matching the query that has reached this peer. Not a statement
/// about the whole network.
pub const ALL_REACHED_HERE: &str = "all reached here";
/// Only claims by the authors the reader listed.
pub const CHOSEN_AUTHORS: &str = "chosen authors";
/// Raise this when the filter below changes what it returns, so that an old
/// citation can name the rule it was read with.
pub const FILTER_VERSION: u32 = 1;

#[derive(Serialize, Deserialize, Debug, Clone, PartialEq)]
pub struct View {
    /// Set by this code, never by the caller.
    pub name: String,
    /// The list that was applied. `None` means no list was given.
    pub authors: Option<Vec<AgentPubKey>>,
    pub filter_version: u32,
}

/// Read `rows` from a view. No list means "all reached here". An empty list is
/// a different view: it names no authors, so it returns nothing.
pub fn read_from_view<T>(
    rows: Vec<T>,
    authors: Option<Vec<AgentPubKey>>,
    author_of: impl Fn(&T) -> &AgentPubKey,
) -> (View, Vec<T>) {
    let (name, kept) = match &authors {
        None => (ALL_REACHED_HERE, rows),
        Some(list) => (
            CHOSEN_AUTHORS,
            rows.into_iter()
                .filter(|row| list.contains(author_of(row)))
                .collect(),
        ),
    };
    let view = View {
        name: name.into(),
        authors,
        filter_version: FILTER_VERSION,
    };
    (view, kept)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn agent(n: u8) -> AgentPubKey {
        AgentPubKey::from_raw_36(vec![n; 36])
    }

    fn rows() -> Vec<(AgentPubKey, &'static str)> {
        vec![
            (agent(1), "affirmed"),
            (agent(2), "disputed"),
            (agent(1), "again"),
        ]
    }

    #[test]
    fn no_list_keeps_every_claim_and_says_all_reached_here() {
        let (view, kept) = read_from_view(rows(), None, |r| &r.0);
        assert_eq!(kept, rows());
        assert_eq!(view.name, "all reached here");
        assert_eq!(view.authors, None);
        assert_eq!(view.filter_version, FILTER_VERSION);
    }

    #[test]
    fn a_list_keeps_only_its_authors_in_the_original_order() {
        let (view, kept) = read_from_view(rows(), Some(vec![agent(1)]), |r| &r.0);
        assert_eq!(kept, vec![(agent(1), "affirmed"), (agent(1), "again")]);
        assert_eq!(view.name, "chosen authors");
        assert_eq!(view.authors, Some(vec![agent(1)]));
    }

    #[test]
    fn an_empty_list_is_not_the_default_view() {
        let (view, kept) = read_from_view(rows(), Some(vec![]), |r| &r.0);
        assert!(kept.is_empty());
        assert_eq!(view.name, "chosen authors");
        assert_eq!(view.authors, Some(vec![]));
    }

    #[test]
    fn two_authors_who_disagree_both_stay() {
        let (_, kept) = read_from_view(rows(), Some(vec![agent(2), agent(1)]), |r| &r.0);
        assert_eq!(kept, rows());
    }

    #[test]
    fn an_author_with_no_claims_adds_nothing() {
        let (_, kept) = read_from_view(rows(), Some(vec![agent(9)]), |r| &r.0);
        assert!(kept.is_empty());
    }
}
