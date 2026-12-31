//! Which view a triple query was read from (RFC-003, points 2 to 4).
//!
//! A view decides whose claims a reader sees. It never says a claim is true,
//! never scores or ranks, and is a local reading: peers do not validate it.

use hdk::prelude::*;
use std::collections::{BTreeMap, BTreeSet};

/// Every claim matching the query that has reached this peer. Not a statement
/// about the whole network.
pub const ALL_REACHED_HERE: &str = "all reached here";
/// Only claims by the authors the reader listed.
pub const CHOSEN_AUTHORS: &str = "chosen authors";
/// Raise this when the filter below changes what it returns, so that an old
/// citation can name the rule it was read with.
pub const FILTER_VERSION: u32 = 1;

#[derive(Serialize, Deserialize, Debug, Clone, PartialEq, Eq)]
#[serde(try_from = "ViewWire")]
pub struct View {
    /// Set by this code, never by the caller.
    pub name: String,
    /// The list that was applied. `None` means no list was given.
    pub authors: Option<Vec<AgentPubKey>>,
    pub filter_version: u32,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct ViewWire {
    name: String,
    authors: Option<Vec<AgentPubKey>>,
    filter_version: u32,
}

impl View {
    /// Validate that view metadata matches a view `read_from_view` can produce.
    pub fn validate(&self) -> Result<(), String> {
        if self.filter_version != FILTER_VERSION {
            return Err(format!(
                "unsupported filter_version {}: expected {}",
                self.filter_version, FILTER_VERSION
            ));
        }
        match (self.name.as_str(), &self.authors) {
            (ALL_REACHED_HERE, None) | (CHOSEN_AUTHORS, Some(_)) => Ok(()),
            _ => Err(format!(
                "view name {:?} does not match authors presence (some={})",
                self.name,
                self.authors.is_some()
            )),
        }
    }

    /// Whether `author` is permitted by this view's author filter.
    pub fn allows(&self, author: &AgentPubKey) -> bool {
        match &self.authors {
            None => true,
            Some(allowed) => allowed.contains(author),
        }
    }
}

impl TryFrom<ViewWire> for View {
    type Error = String;

    fn try_from(wire: ViewWire) -> Result<Self, String> {
        let view = Self {
            name: wire.name,
            authors: wire.authors,
            filter_version: wire.filter_version,
        };
        view.validate()?;
        Ok(view)
    }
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

/// First-class algebraic conflict term inspired by Jujutsu (`jj`)
/// `Merge::flatten()` / `Merge::simplify()` (`docs/technical/conflicts.md`).
///
/// Represents `adds[0] + (adds[1] - removes[0]) + (adds[2] - removes[1]) + ...`
/// with invariant `adds.len() == removes.len() + 1` after valid construction.
/// Conflicts stay explicit data and cancel intermediate terms on rebase/revert
/// instead of nesting conflict markers.
///
/// Only for a real merge, where the caller holds the common base both sides
/// came from. Two peers' views have no such base: use [`PeerDiff`].
#[derive(Serialize, Deserialize, Debug, Clone, PartialEq, Eq)]
pub struct ConflictTerm<T> {
    pub adds: Vec<T>,
    pub removes: Vec<T>,
}

impl<T: PartialEq> ConflictTerm<T> {
    pub fn resolved(value: T) -> Self {
        Self {
            adds: vec![value],
            removes: vec![],
        }
    }

    pub fn is_resolved(&self) -> bool {
        self.adds.len() == 1 && self.removes.is_empty()
    }

    pub fn three_way(base: T, left: T, right: T) -> Self {
        let mut term = Self {
            adds: vec![left, right],
            removes: vec![base],
        };
        term.simplify();
        term
    }

    /// Compose `self + (replacement - base)` without nesting, then simplify.
    pub fn apply_delta(mut self, base: T, replacement: T) -> Self {
        self.adds.push(replacement);
        self.removes.push(base);
        self.simplify();
        self
    }

    /// Compose `self + (added - removed_base)` by flattening inner conflict
    /// terms and cancelling matching add/remove pairs.
    pub fn compose_term(
        mut self,
        mut removed_base: ConflictTerm<T>,
        mut added: ConflictTerm<T>,
    ) -> Self {
        self.adds.append(&mut added.adds);
        self.adds.append(&mut removed_base.removes);
        self.removes.append(&mut added.removes);
        self.removes.append(&mut removed_base.adds);
        self.simplify();
        self
    }

    /// Cancel identical elements appearing in both `adds` and `removes`
    /// one-for-one, then apply the same-change rule: if every remaining
    /// positive side agrees, collapse to that single value.
    pub fn simplify(&mut self) {
        let mut i = 0;
        while i < self.adds.len() {
            if let Some(j) = self.removes.iter().position(|r| r == &self.adds[i]) {
                self.adds.remove(i);
                self.removes.remove(j);
            } else {
                i += 1;
            }
        }
        if self.adds.len() >= 2 && self.adds.iter().all(|a| a == &self.adds[0]) {
            let value = self.adds.swap_remove(0);
            self.adds.clear();
            self.adds.push(value);
            self.removes.clear();
        }
    }
}

/// What two peers each hold in one slot, side by side.
///
/// There is no base, so nothing can cancel: a side that holds less is a
/// different view, not an older one. Both sides are sorted, distinct, non-empty
/// and unequal, and decoding refuses anything else.
#[derive(Serialize, Deserialize, Debug, Clone, PartialEq, Eq)]
#[serde(try_from = "PeerDiffWire", into = "PeerDiffWire")]
pub struct PeerDiff {
    left: Vec<String>,
    right: Vec<String>,
}

/// Encoded with `kind: "peer"`, so it cannot be read as a merge term.
#[derive(Serialize, Deserialize)]
#[serde(tag = "kind", rename_all = "snake_case", deny_unknown_fields)]
enum PeerDiffWire {
    Peer {
        left: Vec<String>,
        right: Vec<String>,
    },
}

impl PeerDiff {
    pub fn left(&self) -> &[String] {
        &self.left
    }

    pub fn right(&self) -> &[String] {
        &self.right
    }

    /// Always false. Choosing a side is a separate act, never a property of the
    /// comparison.
    pub fn is_resolved(&self) -> bool {
        false
    }
}

impl From<PeerDiff> for PeerDiffWire {
    fn from(diff: PeerDiff) -> Self {
        Self::Peer {
            left: diff.left,
            right: diff.right,
        }
    }
}

impl TryFrom<PeerDiffWire> for PeerDiff {
    type Error = String;

    fn try_from(wire: PeerDiffWire) -> Result<Self, String> {
        let PeerDiffWire::Peer { left, right } = wire;
        for side in [&left, &right] {
            if side.is_empty() || side.windows(2).any(|pair| pair[0] >= pair[1]) {
                return Err("each side must be non-empty, sorted and distinct".into());
            }
        }
        if left == right {
            return Err("equal sides are an overlap, not a difference".into());
        }
        Ok(Self { left, right })
    }
}

/// Lightweight signed claim reference used for view comparison (RFC-003, point 7).
#[derive(Serialize, Deserialize, Debug, Clone, PartialEq, Eq)]
#[serde(deny_unknown_fields)]
pub struct ClaimRef {
    pub subject: String,
    pub predicate: String,
    pub object: String,
    pub author: AgentPubKey,
    pub hash: ActionHash,
}

/// Reject duplicate `ActionHash`es within either side, and reject an
/// `ActionHash` that carries different claim payloads across left and right.
/// The exact same `ClaimRef` appearing on both sides is allowed (e.g.
/// overlapping views such as `ALL_REACHED_HERE` vs `CHOSEN_AUTHORS`).
fn validate_claim_hashes(
    left_claims: &[ClaimRef],
    right_claims: &[ClaimRef],
) -> Result<(), String> {
    let mut left_by_hash: BTreeMap<&ActionHash, &ClaimRef> = BTreeMap::new();
    for claim in left_claims {
        if left_by_hash.insert(&claim.hash, claim).is_some() {
            return Err(format!(
                "duplicate or equivocating ActionHash {} on left side",
                claim.hash
            ));
        }
    }

    let mut right_seen: BTreeSet<&ActionHash> = BTreeSet::new();
    for claim in right_claims {
        if !right_seen.insert(&claim.hash) {
            return Err(format!(
                "duplicate or equivocating ActionHash {} on right side",
                claim.hash
            ));
        }
        if let Some(left_claim) = left_by_hash.get(&claim.hash) {
            if *left_claim != claim {
                return Err(format!(
                    "equivocating ActionHash {}: left and right carry different payloads",
                    claim.hash
                ));
            }
        }
    }
    Ok(())
}

/// Objects held by both views for the same `(subject, predicate)` slot, with
/// all signed claims from both sides preserved intact.
///
/// Decoding refuses empty sides, claims from another slot, duplicate or
/// equivocating `ActionHash`es, or `shared_objects` that differ from the exact
/// sorted intersection of the claims beside it.
#[derive(Serialize, Deserialize, Debug, Clone, PartialEq, Eq)]
#[serde(try_from = "SlotOverlapWire")]
pub struct SlotOverlap {
    pub subject: String,
    pub predicate: String,
    pub shared_objects: Vec<String>,
    pub left_claims: Vec<ClaimRef>,
    pub right_claims: Vec<ClaimRef>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct SlotOverlapWire {
    subject: String,
    predicate: String,
    shared_objects: Vec<String>,
    left_claims: Vec<ClaimRef>,
    right_claims: Vec<ClaimRef>,
}

impl TryFrom<SlotOverlapWire> for SlotOverlap {
    type Error = String;

    fn try_from(wire: SlotOverlapWire) -> Result<Self, String> {
        if wire.left_claims.is_empty() || wire.right_claims.is_empty() {
            return Err("an overlap requires claims on both sides".into());
        }
        let mut claims = wire.left_claims.iter().chain(&wire.right_claims);
        if claims.any(|c| c.subject != wire.subject || c.predicate != wire.predicate) {
            return Err("a claim belongs to another slot".into());
        }
        validate_claim_hashes(&wire.left_claims, &wire.right_claims)?;
        let expected = shared_object_set(&wire.left_claims, &wire.right_claims);
        if expected.is_empty() || wire.shared_objects != expected {
            return Err("shared_objects do not match the overlap of the claims".into());
        }
        Ok(Self {
            subject: wire.subject,
            predicate: wire.predicate,
            shared_objects: wire.shared_objects,
            left_claims: wire.left_claims,
            right_claims: wire.right_claims,
        })
    }
}

/// Slot where both views have claims whose object sets differ ("may conflict").
/// Software cannot judge contradiction for multi-valued predicates; a signed
/// check record is still required (RFC-003, point 7).
///
/// Decoding refuses a `term` that says something else than the claims beside it,
/// or duplicate/equivocating `ActionHash`es.
#[derive(Serialize, Deserialize, Debug, Clone, PartialEq, Eq)]
#[serde(try_from = "SlotConflictWire")]
pub struct SlotConflict {
    pub subject: String,
    pub predicate: String,
    pub term: PeerDiff,
    pub left_claims: Vec<ClaimRef>,
    pub right_claims: Vec<ClaimRef>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct SlotConflictWire {
    subject: String,
    predicate: String,
    term: PeerDiff,
    left_claims: Vec<ClaimRef>,
    right_claims: Vec<ClaimRef>,
}

impl TryFrom<SlotConflictWire> for SlotConflict {
    type Error = String;

    fn try_from(wire: SlotConflictWire) -> Result<Self, String> {
        let mut claims = wire.left_claims.iter().chain(&wire.right_claims);
        if claims.any(|c| c.subject != wire.subject || c.predicate != wire.predicate) {
            return Err("a claim belongs to another slot".into());
        }
        validate_claim_hashes(&wire.left_claims, &wire.right_claims)?;
        if !wire.term.left.iter().eq(&objects(&wire.left_claims))
            || !wire.term.right.iter().eq(&objects(&wire.right_claims))
        {
            return Err("the difference does not match its claims".into());
        }
        Ok(Self {
            subject: wire.subject,
            predicate: wire.predicate,
            term: wire.term,
            left_claims: wire.left_claims,
            right_claims: wire.right_claims,
        })
    }
}

/// The distinct objects of some claims, sorted.
fn objects(claims: &[ClaimRef]) -> BTreeSet<String> {
    claims.iter().map(|c| c.object.clone()).collect()
}

/// Sorted, distinct objects present on both sides.
fn shared_object_set(left_claims: &[ClaimRef], right_claims: &[ClaimRef]) -> Vec<String> {
    let left_set = objects(left_claims);
    let right_set = objects(right_claims);
    left_set.intersection(&right_set).cloned().collect()
}

/// Deterministic comparison of two named views without merging them.
///
/// This type supports two distinct guarantees:
/// - **Independent peer slices** ([`compare_views`] / `ExternIO::decode`):
///   preserves legitimate partial-gossip differences when two peers hold
///   different local claim snapshots under the same or different filters.
///   Decoding validates view metadata, rejects duplicate/split-brain/
///   disjoint-slot forgeries and duplicate/equivocating `ActionHash`es,
///   verifies every carried claim is permitted by its side's view, and
///   recomputes from the carried slices to require an exact match.
/// - **Shared corpus** ([`compare_from_views`] / [`ViewComparison::verify_against_claims`]
///   / [`ViewComparison::verify_against_corpus`]): enforces exact recomputation
///   from one shared claim pool, refusing filter widening, omitted claims, and
///   injected claims (`verify_against_claims` trusts the carried views;
///   `verify_against_corpus` also enforces caller-supplied expected filters and
///   refuses filter substitution).
#[derive(Serialize, Deserialize, Debug, Clone, PartialEq, Eq)]
#[serde(try_from = "ViewComparisonWire")]
pub struct ViewComparison {
    pub left_view: View,
    pub right_view: View,
    pub shared: Vec<SlotOverlap>,
    pub may_conflict: Vec<SlotConflict>,
    pub only_left: Vec<ClaimRef>,
    pub only_right: Vec<ClaimRef>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct ViewComparisonWire {
    left_view: View,
    right_view: View,
    shared: Vec<SlotOverlap>,
    may_conflict: Vec<SlotConflict>,
    only_left: Vec<ClaimRef>,
    only_right: Vec<ClaimRef>,
}

impl TryFrom<ViewComparisonWire> for ViewComparison {
    type Error = String;

    fn try_from(wire: ViewComparisonWire) -> Result<Self, String> {
        wire.left_view.validate()?;
        wire.right_view.validate()?;

        let mut shared_seen: BTreeSet<(String, String)> = BTreeSet::new();
        let mut conflict_seen: BTreeSet<(String, String)> = BTreeSet::new();
        let mut slot_claims: BTreeMap<(String, String), (Vec<ClaimRef>, Vec<ClaimRef>)> =
            BTreeMap::new();

        for overlap in &wire.shared {
            let key = (overlap.subject.clone(), overlap.predicate.clone());
            if !shared_seen.insert(key.clone()) {
                return Err(format!("duplicate slot in shared: {:?}", key));
            }
            slot_claims.insert(
                key,
                (overlap.left_claims.clone(), overlap.right_claims.clone()),
            );
        }

        for conflict in &wire.may_conflict {
            let key = (conflict.subject.clone(), conflict.predicate.clone());
            if !conflict_seen.insert(key.clone()) {
                return Err(format!("duplicate slot in may_conflict: {:?}", key));
            }
            if let Some((existing_left, existing_right)) = slot_claims.get(&key) {
                if existing_left != &conflict.left_claims
                    || existing_right != &conflict.right_claims
                {
                    return Err(format!(
                        "split-brain slot {:?}: shared and may_conflict carry different claims",
                        key
                    ));
                }
            } else {
                slot_claims.insert(
                    key,
                    (conflict.left_claims.clone(), conflict.right_claims.clone()),
                );
            }
        }

        let mut only_left_slots: BTreeSet<(String, String)> = BTreeSet::new();
        for claim in &wire.only_left {
            let key = (claim.subject.clone(), claim.predicate.clone());
            if slot_claims.contains_key(&key) {
                return Err(format!(
                    "slot {:?} appears in both only_left and shared/may_conflict",
                    key
                ));
            }
            only_left_slots.insert(key);
        }

        for claim in &wire.only_right {
            let key = (claim.subject.clone(), claim.predicate.clone());
            if slot_claims.contains_key(&key) {
                return Err(format!(
                    "slot {:?} appears in both only_right and shared/may_conflict",
                    key
                ));
            }
            if only_left_slots.contains(&key) {
                return Err(format!(
                    "disjoint-slot forgery: slot {:?} split across only_left and only_right",
                    key
                ));
            }
        }

        let mut all_left = Vec::new();
        let mut all_right = Vec::new();
        for (_key, (left_slot, right_slot)) in slot_claims {
            all_left.extend(left_slot);
            all_right.extend(right_slot);
        }
        all_left.extend(wire.only_left.clone());
        all_right.extend(wire.only_right.clone());

        let rebuilt = compare_views(
            wire.left_view.clone(),
            all_left,
            wire.right_view.clone(),
            all_right,
        )?;
        let candidate = Self {
            left_view: wire.left_view,
            right_view: wire.right_view,
            shared: wire.shared,
            may_conflict: wire.may_conflict,
            only_left: wire.only_left,
            only_right: wire.only_right,
        };
        if rebuilt != candidate {
            return Err("comparison does not match recomputation from its views and claims".into());
        }
        Ok(candidate)
    }
}

/// Compare two views over `(subject, predicate)` slots. Where the object sets
/// differ, both are kept side by side, also when one contains the other.
///
/// Refuses invalid view metadata, duplicate or equivocating `ActionHash`es, or
/// any claim whose author is not permitted by its side's view.
///
/// Note: struct fields remain `pub` for coordinator ergonomics; the enforced
/// validation boundary is `compare_views` and `Deserialize` (`TryFrom`).
pub fn compare_views(
    left_view: View,
    left_claims: Vec<ClaimRef>,
    right_view: View,
    right_claims: Vec<ClaimRef>,
) -> Result<ViewComparison, String> {
    left_view.validate()?;
    right_view.validate()?;
    validate_claim_hashes(&left_claims, &right_claims)?;

    if let Some(bad) = left_claims.iter().find(|c| !left_view.allows(&c.author)) {
        return Err(format!(
            "left claim by author {} is not permitted by left_view",
            bad.author
        ));
    }
    if let Some(bad) = right_claims.iter().find(|c| !right_view.allows(&c.author)) {
        return Err(format!(
            "right claim by author {} is not permitted by right_view",
            bad.author
        ));
    }

    let mut slots: BTreeMap<(String, String), (Vec<ClaimRef>, Vec<ClaimRef>)> = BTreeMap::new();
    for claim in left_claims {
        slots
            .entry((claim.subject.clone(), claim.predicate.clone()))
            .or_default()
            .0
            .push(claim);
    }
    for claim in right_claims {
        slots
            .entry((claim.subject.clone(), claim.predicate.clone()))
            .or_default()
            .1
            .push(claim);
    }

    let mut shared = Vec::new();
    let mut may_conflict = Vec::new();
    let mut only_left = Vec::new();
    let mut only_right = Vec::new();

    for ((subject, predicate), (left_slot, right_slot)) in slots {
        match (left_slot.is_empty(), right_slot.is_empty()) {
            (false, true) => only_left.extend(left_slot),
            (true, false) => only_right.extend(right_slot),
            (true, true) => {}
            (false, false) => {
                let left_set = objects(&left_slot);
                let right_set = objects(&right_slot);
                let shared_objects: Vec<String> =
                    left_set.intersection(&right_set).cloned().collect();

                if !shared_objects.is_empty() {
                    shared.push(SlotOverlap {
                        subject: subject.clone(),
                        predicate: predicate.clone(),
                        shared_objects,
                        left_claims: left_slot.clone(),
                        right_claims: right_slot.clone(),
                    });
                }
                if left_set != right_set {
                    may_conflict.push(SlotConflict {
                        subject,
                        predicate,
                        term: PeerDiff {
                            left: left_set.into_iter().collect(),
                            right: right_set.into_iter().collect(),
                        },
                        left_claims: left_slot,
                        right_claims: right_slot,
                    });
                }
            }
        }
    }

    Ok(ViewComparison {
        left_view,
        right_view,
        shared,
        may_conflict,
        only_left,
        only_right,
    })
}

impl ViewComparison {
    /// Verify that this comparison equals the exact recomputation from one
    /// shared `claims` pool using the views carried in `self.left_view` and
    /// `self.right_view`.
    ///
    /// Refuses filter widening (e.g. widening `right_view` without adding the
    /// newly matching claims from `claims`), omitted claims, and injected claims.
    pub fn verify_against_claims(&self, claims: Vec<ClaimRef>) -> Result<(), String> {
        self.left_view.validate()?;
        self.right_view.validate()?;
        let expected = compare_from_views(
            claims,
            self.left_view.authors.clone(),
            self.right_view.authors.clone(),
        )?;
        if self != &expected {
            return Err(
                "view comparison does not match recomputation from the shared claim corpus".into(),
            );
        }
        Ok(())
    }

    /// Verify that this comparison equals the exact recomputation from one
    /// shared `claims` pool under the caller's `expected_left_authors` and
    /// `expected_right_authors` filters.
    ///
    /// Refuses filter substitution (even when slots match), filter widening,
    /// omitted claims, and injected claims.
    pub fn verify_against_corpus(
        &self,
        claims: Vec<ClaimRef>,
        expected_left_authors: Option<Vec<AgentPubKey>>,
        expected_right_authors: Option<Vec<AgentPubKey>>,
    ) -> Result<(), String> {
        let expected = compare_from_views(claims, expected_left_authors, expected_right_authors)?;
        if self != &expected {
            return Err(
                "view comparison does not match recomputation from the shared claim corpus and expected filters"
                    .into(),
            );
        }
        Ok(())
    }
}

/// Filter `claims` through both named views via [`read_from_view`] and compare
/// the resulting view slices.
///
/// Validates `ActionHash` uniqueness and consistency across the entire input
/// `claims` corpus before filtering, so equivocation on unselected authors is
/// refused too.
pub fn compare_from_views(
    claims: Vec<ClaimRef>,
    left_authors: Option<Vec<AgentPubKey>>,
    right_authors: Option<Vec<AgentPubKey>>,
) -> Result<ViewComparison, String> {
    validate_claim_hashes(&claims, &[])?;
    let (left_view, left_claims) = read_from_view(claims.clone(), left_authors, |c| &c.author);
    let (right_view, right_claims) = read_from_view(claims, right_authors, |c| &c.author);
    compare_views(left_view, left_claims, right_view, right_claims)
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

    fn claim(subject: &str, predicate: &str, object: &str, author_n: u8, hash_n: u8) -> ClaimRef {
        ClaimRef {
            subject: subject.into(),
            predicate: predicate.into(),
            object: object.into(),
            author: agent(author_n),
            hash: ActionHash::from_raw_32(vec![hash_n; 32]),
        }
    }

    fn view_for(n: u8) -> View {
        view_for_authors(&[n])
    }

    fn view_for_authors(authors: &[u8]) -> View {
        View {
            name: CHOSEN_AUTHORS.into(),
            authors: Some(authors.iter().copied().map(agent).collect()),
            filter_version: FILTER_VERSION,
        }
    }

    fn all_reached_view() -> View {
        View {
            name: ALL_REACHED_HERE.into(),
            authors: None,
            filter_version: FILTER_VERSION,
        }
    }

    #[test]
    fn conflict_term_cancels_intermediate_rebase() {
        // E = C + (B - A), then rebase onto D: D + (E - C) => D + (B - A)
        let e = ConflictTerm::three_way("A", "C", "B");
        let rebased = ConflictTerm::resolved("D").compose_term(ConflictTerm::resolved("C"), e);
        assert_eq!(rebased, ConflictTerm::three_way("A", "D", "B"));
        assert!(!rebased.adds.contains(&"C"));
        assert!(!rebased.removes.contains(&"C"));
    }

    #[test]
    fn conflict_term_revert_cancels_to_clean_state() {
        // E = C + (B - A), then revert: E + (C - E) => resolved(C)
        let e = ConflictTerm::three_way("A", "C", "B");
        let reverted = e.clone().compose_term(e, ConflictTerm::resolved("C"));
        assert_eq!(reverted, ConflictTerm::resolved("C"));
        assert!(reverted.is_resolved());
    }

    #[test]
    fn conflict_term_same_change_rule_resolves() {
        let term = ConflictTerm::three_way("a", "b", "b");
        assert_eq!(term, ConflictTerm::resolved("b"));
        assert!(term.is_resolved());
    }

    #[test]
    fn compare_views_classifies_shared_may_conflict_and_unique_slots() {
        let left = vec![
            claim("holochain", "is_a", "framework", 1, 10),
            claim("floss", "is_a", "protocol", 1, 11),
            claim("only_a", "has_property", "alpha", 1, 12),
        ];
        let right = vec![
            claim("holochain", "is_a", "framework", 2, 20),
            claim("floss", "is_a", "memetic_system", 2, 21),
            claim("only_b", "has_property", "beta", 2, 22),
        ];
        let cmp = compare_views(view_for(1), left, view_for(2), right).unwrap();

        assert_eq!(cmp.shared.len(), 1);
        assert_eq!(cmp.shared[0].subject, "holochain");
        assert_eq!(cmp.shared[0].shared_objects, vec!["framework".to_string()]);
        assert_eq!(cmp.shared[0].left_claims.len(), 1);
        assert_eq!(cmp.shared[0].right_claims.len(), 1);

        assert_eq!(cmp.may_conflict.len(), 1);
        assert_eq!(cmp.may_conflict[0].subject, "floss");
        assert_eq!(cmp.may_conflict[0].term.left(), ["protocol"]);
        assert_eq!(cmp.may_conflict[0].term.right(), ["memetic_system"]);
        assert_eq!(cmp.may_conflict[0].left_claims.len(), 1);
        assert_eq!(cmp.may_conflict[0].right_claims.len(), 1);

        assert_eq!(cmp.only_left.len(), 1);
        assert_eq!(cmp.only_left[0].subject, "only_a");
        assert_eq!(cmp.only_right.len(), 1);
        assert_eq!(cmp.only_right[0].subject, "only_b");
    }

    #[test]
    fn compare_views_preserves_multi_object_partial_overlap() {
        let left = vec![
            claim("item", "related_to", "x", 1, 10),
            claim("item", "related_to", "y", 1, 11),
        ];
        let right = vec![
            claim("item", "related_to", "y", 2, 20),
            claim("item", "related_to", "z", 2, 21),
        ];
        let cmp = compare_views(view_for(1), left, view_for(2), right).unwrap();

        assert_eq!(cmp.shared.len(), 1);
        assert_eq!(cmp.shared[0].shared_objects, vec!["y".to_string()]);
        assert_eq!(cmp.may_conflict.len(), 1);
        assert_eq!(cmp.may_conflict[0].term.left(), ["x", "y"]);
        assert_eq!(cmp.may_conflict[0].term.right(), ["y", "z"]);
    }

    /// One test per direction, so a failure in one cannot hide the other.
    fn check_strict_subset(
        left_view: View,
        l: Vec<ClaimRef>,
        right_view: View,
        r: Vec<ClaimRef>,
    ) -> PeerDiff {
        let cmp = compare_views(left_view, l.clone(), right_view, r.clone()).unwrap();
        assert_eq!(cmp.shared.len(), 1);
        assert_eq!(cmp.shared[0].shared_objects, ["x"]);
        assert_eq!(cmp.may_conflict.len(), 1);
        assert_eq!(cmp.may_conflict[0].left_claims, l);
        assert_eq!(cmp.may_conflict[0].right_claims, r);
        assert!(!cmp.may_conflict[0].term.is_resolved());
        assert!(cmp.only_left.is_empty() && cmp.only_right.is_empty());
        cmp.may_conflict[0].term.clone()
    }

    #[test]
    fn a_left_view_that_holds_less_is_not_absorbed() {
        // Two signatures for the same object: both must survive.
        let small = vec![claim("s", "p", "x", 1, 10), claim("s", "p", "x", 3, 11)];
        let large = vec![claim("s", "p", "x", 2, 20), claim("s", "p", "y", 2, 21)];
        let term = check_strict_subset(view_for_authors(&[1, 3]), small, view_for(2), large);
        assert_eq!(term.left(), ["x"]);
        assert_eq!(term.right(), ["x", "y"]);
    }

    #[test]
    fn a_right_view_that_holds_less_is_not_absorbed() {
        let large = vec![claim("s", "p", "x", 2, 20), claim("s", "p", "y", 2, 21)];
        let small = vec![claim("s", "p", "x", 1, 10)];
        let term = check_strict_subset(view_for(2), large, view_for(1), small);
        assert_eq!(term.left(), ["x", "y"]);
        assert_eq!(term.right(), ["x"]);
    }

    #[test]
    fn the_same_objects_in_another_order_are_not_a_difference() {
        let left = vec![claim("s", "p", "x", 1, 10), claim("s", "p", "y", 1, 11)];
        let right = vec![claim("s", "p", "y", 2, 20), claim("s", "p", "x", 2, 21)];
        let cmp = compare_views(view_for(1), left, view_for(2), right).unwrap();
        assert_eq!(cmp.shared.len(), 1);
        assert_eq!(cmp.shared[0].shared_objects, ["x", "y"]);
        assert!(cmp.may_conflict.is_empty());
    }

    #[test]
    fn the_same_object_under_another_predicate_is_another_slot() {
        let left = vec![claim("s", "p", "x", 1, 10)];
        let right = vec![claim("s", "q", "x", 2, 20)];
        let cmp = compare_views(view_for(1), left.clone(), view_for(2), right.clone()).unwrap();
        assert!(cmp.shared.is_empty() && cmp.may_conflict.is_empty());
        assert_eq!(cmp.only_left, left);
        assert_eq!(cmp.only_right, right);
    }

    #[test]
    fn a_true_merge_still_takes_the_only_side_that_changed() {
        // Unlike two views, here the caller knows the base.
        let term = ConflictTerm::three_way(vec!["x"], vec!["x"], vec!["x", "y"]);
        assert_eq!(term, ConflictTerm::resolved(vec!["x", "y"]));
    }

    #[derive(Serialize, Deserialize, Debug)]
    struct Wire {
        kind: String,
        left: Vec<String>,
        right: Vec<String>,
    }

    fn decode_peer(kind: &str, left: &[&str], right: &[&str]) -> Option<PeerDiff> {
        let own = |side: &[&str]| side.iter().map(|o| o.to_string()).collect();
        let wire = Wire {
            kind: kind.into(),
            left: own(left),
            right: own(right),
        };
        ExternIO::encode(wire).unwrap().decode().ok()
    }

    #[test]
    fn a_peer_difference_is_tagged_and_survives_encoding() {
        let sent = PeerDiff {
            left: vec!["x".into()],
            right: vec!["x".into(), "y".into()],
        };
        let seen: Wire = ExternIO::encode(sent.clone()).unwrap().decode().unwrap();
        assert_eq!(seen.kind, "peer");
        assert_eq!((seen.left.len(), seen.right.len()), (1, 2));
        assert_eq!(decode_peer("peer", &["x"], &["x", "y"]), Some(sent));
    }

    #[test]
    fn a_conflict_that_contradicts_its_claims_is_refused() {
        let left = vec![claim("s", "p", "x", 1, 10)];
        let right = vec![claim("s", "p", "x", 2, 20), claim("s", "p", "y", 2, 21)];
        let cmp = compare_views(view_for(1), left, view_for(2), right).unwrap();
        let good = cmp.may_conflict[0].clone();
        let read = |sent: SlotConflict| -> Option<SlotConflict> {
            ExternIO::encode(sent).unwrap().decode().ok()
        };
        assert_eq!(read(good.clone()), Some(good.clone()));

        let mut swapped = good.clone();
        std::mem::swap(&mut swapped.term.left, &mut swapped.term.right);
        assert_eq!(read(swapped), None);
        let mut claim_dropped = good.clone();
        claim_dropped.right_claims.pop();
        assert_eq!(read(claim_dropped), None);
        let mut other_slot = good;
        other_slot.left_claims[0].predicate = "q".into();
        assert_eq!(read(other_slot), None);
    }

    #[test]
    fn a_malformed_peer_difference_is_refused() {
        assert_eq!(decode_peer("peer", &["x"], &["x"]), None);
        assert_eq!(decode_peer("peer", &[], &["x"]), None);
        assert_eq!(decode_peer("peer", &["y", "x"], &["x"]), None);
        assert_eq!(decode_peer("peer", &["x", "x"], &["y"]), None);
        assert_eq!(decode_peer("merge", &["x"], &["y"]), None);
        let old = ConflictTerm::three_way(vec!["b"], vec!["x"], vec!["y"]);
        let read: Result<PeerDiff, _> = ExternIO::encode(old).unwrap().decode();
        assert!(read.is_err());
    }

    #[test]
    fn compare_views_empty_views_produce_empty_comparison() {
        let cmp = compare_views(view_for(1), vec![], view_for(2), vec![]).unwrap();
        assert!(cmp.shared.is_empty());
        assert!(cmp.may_conflict.is_empty());
        assert!(cmp.only_left.is_empty());
        assert!(cmp.only_right.is_empty());
    }

    fn round_trip_cmp(sent: &ViewComparison) -> Result<ViewComparison, SerializedBytesError> {
        ExternIO::encode(sent).unwrap().decode()
    }

    #[test]
    fn valid_view_comparisons_and_compare_from_views_round_trip() {
        let claims = vec![
            claim("s", "p", "x", 1, 10),
            claim("s", "p", "y", 1, 11),
            claim("s", "p", "x", 2, 20),
            claim("s", "p", "z", 2, 21),
            claim("only", "q", "w", 3, 30),
        ];

        // Chosen authors filters out author 3 completely.
        let chosen =
            compare_from_views(claims.clone(), Some(vec![agent(1)]), Some(vec![agent(2)])).unwrap();
        assert!(chosen.only_left.is_empty() && chosen.only_right.is_empty());
        assert_eq!(chosen.shared.len(), 1);
        assert_eq!(chosen.shared[0].shared_objects, vec!["x".to_string()]);
        assert_eq!(chosen.may_conflict.len(), 1);
        assert_eq!(round_trip_cmp(&chosen).unwrap(), chosen);

        // ALL_REACHED_HERE vs CHOSEN_AUTHORS also round-trips cleanly (identical
        // ActionHash with identical payload appearing on both sides is allowed).
        let mixed = compare_from_views(claims, None, Some(vec![agent(2)])).unwrap();
        assert_eq!(mixed.left_view, all_reached_view());
        assert_eq!(mixed.right_view, view_for(2));
        assert_eq!(mixed.only_left.len(), 1);
        assert_eq!(mixed.only_left[0].author, agent(3));
        assert_eq!(round_trip_cmp(&mixed).unwrap(), mixed);
    }

    #[test]
    fn forged_shared_objects_are_refused_on_overlap_and_comparison_decode() {
        let left = vec![claim("s", "p", "x", 1, 10)];
        let right = vec![claim("s", "p", "x", 2, 20)];
        let mut forged = compare_views(view_for(1), left, view_for(2), right).unwrap();
        assert_eq!(round_trip_cmp(&forged).unwrap(), forged);

        // Codex Counterexample #1: claim holds "x", wire claims shared_objects = ["z"].
        forged.shared[0].shared_objects = vec!["z".into()];
        let overlap_decode: Result<SlotOverlap, _> =
            ExternIO::encode(&forged.shared[0]).unwrap().decode();
        assert!(overlap_decode.is_err());
        assert!(round_trip_cmp(&forged).is_err());
    }

    #[test]
    fn wrong_author_view_is_refused_at_construction_and_decode() {
        let left = vec![claim("s", "p", "x", 1, 10)];
        let right = vec![claim("s", "p", "x", 2, 20)];

        // Codex Counterexample #2: left_view allows author 9, left_claims hold author 1.
        assert!(compare_views(view_for(9), left.clone(), view_for(2), right.clone()).is_err());
        assert!(compare_views(view_for(1), left.clone(), view_for(9), right.clone()).is_err());
        assert!(compare_views(
            view_for_authors(&[]),
            left.clone(),
            view_for(2),
            right.clone()
        )
        .is_err());

        let mut forged = compare_views(view_for(1), left, view_for(2), right).unwrap();
        forged.left_view = view_for(9);
        assert!(round_trip_cmp(&forged).is_err());

        forged.left_view = view_for_authors(&[]);
        assert!(round_trip_cmp(&forged).is_err());
    }

    #[test]
    fn dropped_overlap_and_dropped_conflict_are_refused() {
        let left = vec![claim("s", "p", "x", 1, 10), claim("s", "p", "y", 1, 11)];
        let right = vec![claim("s", "p", "x", 2, 20), claim("s", "p", "z", 2, 21)];
        let good = compare_views(view_for(1), left, view_for(2), right).unwrap();
        assert_eq!(good.shared.len(), 1);
        assert_eq!(good.may_conflict.len(), 1);

        let mut dropped_overlap = good.clone();
        dropped_overlap.shared.clear();
        assert!(round_trip_cmp(&dropped_overlap).is_err());

        let mut dropped_conflict = good;
        dropped_conflict.may_conflict.clear();
        assert!(round_trip_cmp(&dropped_conflict).is_err());
    }

    #[test]
    fn split_brain_and_disjoint_slot_forgeries_are_refused() {
        let left = vec![claim("s", "p", "x", 1, 10), claim("s", "p", "y", 1, 11)];
        let right = vec![claim("s", "p", "x", 2, 20), claim("s", "p", "z", 2, 21)];
        let mut split_brain = compare_views(view_for(1), left, view_for(2), right).unwrap();
        split_brain.may_conflict[0]
            .left_claims
            .push(claim("s", "p", "w", 1, 12));
        assert!(round_trip_cmp(&split_brain).is_err());

        let disjoint_forgery = ViewComparison {
            left_view: view_for(1),
            right_view: view_for(2),
            shared: vec![],
            may_conflict: vec![],
            only_left: vec![claim("s", "p", "x", 1, 10)],
            only_right: vec![claim("s", "p", "y", 2, 20)],
        };
        assert!(round_trip_cmp(&disjoint_forgery).is_err());
    }

    #[test]
    fn duplicate_slots_and_invalid_view_metadata_are_refused() {
        let left = vec![claim("s", "p", "x", 1, 10)];
        let right = vec![claim("s", "p", "x", 2, 20), claim("s", "p", "y", 2, 21)];
        let good = compare_views(view_for(1), left, view_for(2), right).unwrap();

        let mut dup_shared = good.clone();
        dup_shared.shared.push(good.shared[0].clone());
        assert!(round_trip_cmp(&dup_shared).is_err());

        let mut dup_conflict = good;
        dup_conflict
            .may_conflict
            .push(dup_conflict.may_conflict[0].clone());
        assert!(round_trip_cmp(&dup_conflict).is_err());

        let bad_views = vec![
            View {
                name: ALL_REACHED_HERE.into(),
                authors: Some(vec![agent(1)]),
                filter_version: FILTER_VERSION,
            },
            View {
                name: CHOSEN_AUTHORS.into(),
                authors: None,
                filter_version: FILTER_VERSION,
            },
            View {
                name: CHOSEN_AUTHORS.into(),
                authors: Some(vec![agent(1)]),
                filter_version: FILTER_VERSION + 1,
            },
        ];
        for bad in bad_views {
            assert!(bad.validate().is_err());
            let decoded: Result<View, _> = ExternIO::encode(&bad).unwrap().decode();
            assert!(decoded.is_err());
            assert!(compare_views(bad, vec![], view_for(2), vec![]).is_err());
        }
    }

    #[test]
    fn unknown_extra_fields_are_refused_on_all_wire_types() {
        #[derive(Serialize, Debug)]
        struct ViewExtra {
            name: String,
            authors: Option<Vec<AgentPubKey>>,
            filter_version: u32,
            extra: bool,
        }
        #[derive(Serialize, Debug)]
        struct OverlapExtra {
            subject: String,
            predicate: String,
            shared_objects: Vec<String>,
            left_claims: Vec<ClaimRef>,
            right_claims: Vec<ClaimRef>,
            extra: bool,
        }
        #[derive(Serialize, Debug)]
        struct ConflictExtra {
            subject: String,
            predicate: String,
            term: PeerDiff,
            left_claims: Vec<ClaimRef>,
            right_claims: Vec<ClaimRef>,
            extra: bool,
        }
        #[derive(Serialize, Debug)]
        struct ComparisonExtra {
            left_view: View,
            right_view: View,
            shared: Vec<SlotOverlap>,
            may_conflict: Vec<SlotConflict>,
            only_left: Vec<ClaimRef>,
            only_right: Vec<ClaimRef>,
            extra: bool,
        }

        let left = vec![claim("s", "p", "x", 1, 10)];
        let right = vec![claim("s", "p", "x", 2, 20), claim("s", "p", "y", 2, 21)];
        let cmp = compare_views(view_for(1), left, view_for(2), right).unwrap();
        let o = &cmp.shared[0];
        let c = &cmp.may_conflict[0];

        let view_extra = ViewExtra {
            name: CHOSEN_AUTHORS.into(),
            authors: Some(vec![agent(1)]),
            filter_version: FILTER_VERSION,
            extra: true,
        };
        assert!(ExternIO::encode(view_extra)
            .unwrap()
            .decode::<View>()
            .is_err());

        let overlap_extra = OverlapExtra {
            subject: o.subject.clone(),
            predicate: o.predicate.clone(),
            shared_objects: o.shared_objects.clone(),
            left_claims: o.left_claims.clone(),
            right_claims: o.right_claims.clone(),
            extra: true,
        };
        assert!(ExternIO::encode(overlap_extra)
            .unwrap()
            .decode::<SlotOverlap>()
            .is_err());

        let conflict_extra = ConflictExtra {
            subject: c.subject.clone(),
            predicate: c.predicate.clone(),
            term: c.term.clone(),
            left_claims: c.left_claims.clone(),
            right_claims: c.right_claims.clone(),
            extra: true,
        };
        assert!(ExternIO::encode(conflict_extra)
            .unwrap()
            .decode::<SlotConflict>()
            .is_err());

        let cmp_extra = ComparisonExtra {
            left_view: cmp.left_view.clone(),
            right_view: cmp.right_view.clone(),
            shared: cmp.shared.clone(),
            may_conflict: cmp.may_conflict.clone(),
            only_left: cmp.only_left.clone(),
            only_right: cmp.only_right.clone(),
            extra: true,
        };
        assert!(ExternIO::encode(cmp_extra)
            .unwrap()
            .decode::<ViewComparison>()
            .is_err());

        #[derive(Serialize, Debug)]
        struct ClaimRefExtra {
            subject: String,
            predicate: String,
            object: String,
            author: AgentPubKey,
            hash: ActionHash,
            extra: bool,
        }
        #[derive(Serialize, Debug)]
        struct PeerDiffExtra {
            kind: String,
            left: Vec<String>,
            right: Vec<String>,
            extra: bool,
        }

        let claim_extra = ClaimRefExtra {
            subject: "s".into(),
            predicate: "p".into(),
            object: "x".into(),
            author: agent(1),
            hash: ActionHash::from_raw_32(vec![10; 32]),
            extra: true,
        };
        assert!(ExternIO::encode(claim_extra)
            .unwrap()
            .decode::<ClaimRef>()
            .is_err());

        let peer_extra = PeerDiffExtra {
            kind: "peer".into(),
            left: vec!["x".into()],
            right: vec!["y".into()],
            extra: true,
        };
        assert!(ExternIO::encode(peer_extra)
            .unwrap()
            .decode::<PeerDiff>()
            .is_err());
    }

    #[test]
    fn duplicate_and_equivocating_action_hashes_are_refused() {
        let c1 = claim("s", "p", "x", 1, 10);
        let c1_equiv = claim("s", "p", "y", 1, 10);
        let c2 = claim("s", "p", "x", 2, 20);

        // Multiplicity inflation on left side (identical ClaimRef repeated).
        assert!(compare_views(
            view_for(1),
            vec![c1.clone(), c1.clone()],
            view_for(2),
            vec![c2.clone()],
        )
        .is_err());
        let dup_left_cmp = ViewComparison {
            left_view: view_for(1),
            right_view: view_for(2),
            shared: vec![SlotOverlap {
                subject: "s".into(),
                predicate: "p".into(),
                shared_objects: vec!["x".into()],
                left_claims: vec![c1.clone(), c1.clone()],
                right_claims: vec![c2.clone()],
            }],
            may_conflict: vec![],
            only_left: vec![],
            only_right: vec![],
        };
        assert!(ExternIO::encode(&dup_left_cmp.shared[0])
            .unwrap()
            .decode::<SlotOverlap>()
            .is_err());
        assert!(round_trip_cmp(&dup_left_cmp).is_err());

        // Equivocating ActionHash on the same side.
        assert!(compare_views(
            view_for(1),
            vec![c1.clone(), c1_equiv.clone()],
            view_for(2),
            vec![c2.clone()],
        )
        .is_err());

        // Equivocating ActionHash across left and right (even when both views allow author 1).
        assert!(compare_views(
            view_for(1),
            vec![c1.clone()],
            view_for(1),
            vec![c1_equiv.clone()],
        )
        .is_err());
        let equiv_conflict = SlotConflict {
            subject: "s".into(),
            predicate: "p".into(),
            term: PeerDiff {
                left: vec!["x".into()],
                right: vec!["y".into()],
            },
            left_claims: vec![c1.clone()],
            right_claims: vec![c1_equiv.clone()],
        };
        assert!(ExternIO::encode(&equiv_conflict)
            .unwrap()
            .decode::<SlotConflict>()
            .is_err());

        // compare_from_views propagates duplicate-hash error instead of panicking.
        assert!(
            compare_from_views(vec![c1.clone(), c1.clone()], None, Some(vec![agent(1)])).is_err()
        );

        // Multiplicity inflation in only_left and only_right.
        let dup_only_left = ViewComparison {
            left_view: view_for(1),
            right_view: view_for(2),
            shared: vec![],
            may_conflict: vec![],
            only_left: vec![c1.clone(), c1.clone()],
            only_right: vec![],
        };
        assert!(round_trip_cmp(&dup_only_left).is_err());

        let dup_only_right = ViewComparison {
            left_view: view_for(1),
            right_view: view_for(2),
            shared: vec![],
            may_conflict: vec![],
            only_left: vec![],
            only_right: vec![c2.clone(), c2],
        };
        assert!(round_trip_cmp(&dup_only_right).is_err());
    }

    #[test]
    fn additional_wire_and_ordering_negative_cases_are_refused() {
        let c_a = claim("a", "p", "x", 1, 1);
        let c_a_y = claim("a", "p", "y", 1, 3);
        let c_b = claim("b", "p", "x", 1, 2);
        let c_a_r = claim("a", "p", "x", 2, 11);
        let c_a_r_y = claim("a", "p", "y", 2, 13);
        let c_b_r = claim("b", "p", "x", 2, 12);

        // Standalone SlotOverlap negative cases: empty side, wrong slot, unsorted/dup/subset.
        let bad_overlaps = vec![
            SlotOverlap {
                subject: "a".into(),
                predicate: "p".into(),
                shared_objects: vec!["x".into()],
                left_claims: vec![],
                right_claims: vec![c_a_r.clone()],
            },
            SlotOverlap {
                subject: "a".into(),
                predicate: "p".into(),
                shared_objects: vec!["x".into()],
                left_claims: vec![c_b.clone()],
                right_claims: vec![c_a_r.clone()],
            },
            SlotOverlap {
                subject: "a".into(),
                predicate: "p".into(),
                shared_objects: vec!["x".into(), "x".into()],
                left_claims: vec![c_a.clone()],
                right_claims: vec![c_a_r.clone()],
            },
            SlotOverlap {
                subject: "a".into(),
                predicate: "p".into(),
                shared_objects: vec!["y".into(), "x".into()],
                left_claims: vec![c_a.clone(), c_a_y.clone()],
                right_claims: vec![c_a_r.clone(), c_a_r_y.clone()],
            },
            SlotOverlap {
                subject: "a".into(),
                predicate: "p".into(),
                shared_objects: vec!["x".into()],
                left_claims: vec![c_a.clone(), c_a_y],
                right_claims: vec![c_a_r.clone(), c_a_r_y],
            },
        ];
        for bad in bad_overlaps {
            assert!(ExternIO::encode(&bad)
                .unwrap()
                .decode::<SlotOverlap>()
                .is_err());
        }

        // Wrong author in right_view, only_left, and only_right.
        let mut wrong_right = compare_views(
            view_for(1),
            vec![c_a.clone()],
            view_for(2),
            vec![c_a_r.clone()],
        )
        .unwrap();
        wrong_right.right_view = view_for(9);
        assert!(round_trip_cmp(&wrong_right).is_err());

        let wrong_only_left = ViewComparison {
            left_view: view_for(9),
            right_view: view_for(2),
            shared: vec![],
            may_conflict: vec![],
            only_left: vec![c_a.clone()],
            only_right: vec![],
        };
        assert!(round_trip_cmp(&wrong_only_left).is_err());

        let wrong_only_right = ViewComparison {
            left_view: view_for(1),
            right_view: view_for(9),
            shared: vec![],
            may_conflict: vec![],
            only_left: vec![],
            only_right: vec![c_a_r.clone()],
        };
        assert!(round_trip_cmp(&wrong_only_right).is_err());

        // Slot appearing in both only_left and shared.
        let mut overlap_and_only_left = compare_views(
            view_for(1),
            vec![c_a.clone()],
            view_for(2),
            vec![c_a_r.clone()],
        )
        .unwrap();
        overlap_and_only_left
            .only_left
            .push(claim("a", "p", "z", 1, 99));
        assert!(round_trip_cmp(&overlap_and_only_left).is_err());

        // Out-of-order shared slots and out-of-order only_left slots.
        let mut swapped_shared = compare_views(
            view_for(1),
            vec![c_a.clone(), c_b.clone()],
            view_for(2),
            vec![c_a_r, c_b_r],
        )
        .unwrap();
        swapped_shared.shared.swap(0, 1);
        assert!(round_trip_cmp(&swapped_shared).is_err());

        let mut swapped_only_left =
            compare_views(view_for(1), vec![c_a, c_b], view_for(2), vec![]).unwrap();
        swapped_only_left.only_left.swap(0, 1);
        assert!(round_trip_cmp(&swapped_only_left).is_err());

        // Unknown View name and filter_version 0.
        for bad_view in [
            View {
                name: "custom".into(),
                authors: None,
                filter_version: FILTER_VERSION,
            },
            View {
                name: ALL_REACHED_HERE.into(),
                authors: None,
                filter_version: 0,
            },
        ] {
            assert!(ExternIO::encode(&bad_view)
                .unwrap()
                .decode::<View>()
                .is_err());
        }
    }

    #[test]
    fn exhaustive_16x16_subset_regression_and_round_trip() {
        let universe = ["a", "b", "c", "d"];
        let mut subsets: Vec<Vec<&str>> = Vec::with_capacity(16);
        for mask in 0u8..16 {
            let mut s = Vec::new();
            for (bit, &obj) in universe.iter().enumerate() {
                if (mask & (1 << bit)) != 0 {
                    s.push(obj);
                }
            }
            subsets.push(s);
        }

        let mut total_pairs = 0usize;
        let mut unequal_populated_pairs = 0usize;
        let mut false_resolutions = 0usize;

        for (li, left_objs) in subsets.iter().enumerate() {
            for (ri, right_objs) in subsets.iter().enumerate() {
                total_pairs += 1;
                let left_claims: Vec<ClaimRef> = left_objs
                    .iter()
                    .enumerate()
                    .map(|(k, &obj)| claim("s", "p", obj, 1, (li * 4 + k) as u8))
                    .collect();
                let right_claims: Vec<ClaimRef> = right_objs
                    .iter()
                    .enumerate()
                    .map(|(k, &obj)| claim("s", "p", obj, 2, (128 + ri * 4 + k) as u8))
                    .collect();

                let cmp = compare_views(
                    view_for(1),
                    left_claims.clone(),
                    view_for(2),
                    right_claims.clone(),
                )
                .unwrap();

                // Full ViewComparison ExternIO round-trip on every pair.
                let decoded = round_trip_cmp(&cmp).unwrap();
                assert_eq!(decoded, cmp);

                if !left_objs.is_empty() && !right_objs.is_empty() && left_objs != right_objs {
                    unequal_populated_pairs += 1;
                    assert_eq!(cmp.may_conflict.len(), 1);
                    if cmp.may_conflict[0].term.is_resolved() {
                        false_resolutions += 1;
                    }
                }
            }
        }

        assert_eq!(total_pairs, 256);
        assert_eq!(unequal_populated_pairs, 210);
        assert_eq!(false_resolutions, 0);
    }

    #[test]
    fn shared_corpus_verifiers_refuse_codex_filter_widening_counterexamples() {
        let a_x = claim("s", "p", "x", 1, 10);
        let b_y = claim("s", "p", "y", 2, 20);
        let corpus = vec![a_x.clone(), b_y.clone()];

        let base =
            compare_from_views(corpus.clone(), Some(vec![agent(1)]), Some(vec![agent(2)])).unwrap();
        assert!(base.shared.is_empty());
        assert_eq!(base.may_conflict.len(), 1);
        assert!(base.verify_against_claims(corpus.clone()).is_ok());
        assert!(base
            .verify_against_corpus(corpus.clone(), Some(vec![agent(1)]), Some(vec![agent(2)]))
            .is_ok());

        // Codex Counterexample #1: widen only right_view from [B] to [A, B].
        // Peer-slice decode still succeeds (independent partial gossip preserved),
        // while shared-corpus verification refuses the missing overlap {x}.
        let mut widened_right = base.clone();
        widened_right.right_view = view_for_authors(&[1, 2]);
        let decoded_right = round_trip_cmp(&widened_right).unwrap();
        assert!(decoded_right.shared.is_empty());
        assert!(decoded_right.verify_against_claims(corpus.clone()).is_err());
        assert!(decoded_right
            .verify_against_corpus(
                corpus.clone(),
                Some(vec![agent(1)]),
                Some(vec![agent(1), agent(2)]),
            )
            .is_err());

        let expected_right = compare_from_views(
            corpus.clone(),
            Some(vec![agent(1)]),
            Some(vec![agent(1), agent(2)]),
        )
        .unwrap();
        assert_eq!(expected_right.shared.len(), 1);
        assert_eq!(expected_right.shared[0].shared_objects, vec!["x"]);
        assert!(expected_right.verify_against_claims(corpus.clone()).is_ok());
        assert!(expected_right
            .verify_against_corpus(
                corpus.clone(),
                Some(vec![agent(1)]),
                Some(vec![agent(1), agent(2)]),
            )
            .is_ok());

        // Codex Counterexample #2: widen both views to [A, B].
        // Peer-slice decode still succeeds, while shared-corpus verification
        // refuses the false conflict and requires shared = {x, y}, 0 conflicts.
        let mut widened_both = base.clone();
        widened_both.left_view = view_for_authors(&[1, 2]);
        widened_both.right_view = view_for_authors(&[1, 2]);
        let decoded_both = round_trip_cmp(&widened_both).unwrap();
        assert_eq!(decoded_both.may_conflict.len(), 1);
        assert!(decoded_both.verify_against_claims(corpus.clone()).is_err());
        assert!(decoded_both
            .verify_against_corpus(
                corpus.clone(),
                Some(vec![agent(1), agent(2)]),
                Some(vec![agent(1), agent(2)]),
            )
            .is_err());

        let expected_both = compare_from_views(
            corpus.clone(),
            Some(vec![agent(1), agent(2)]),
            Some(vec![agent(1), agent(2)]),
        )
        .unwrap();
        assert_eq!(expected_both.shared.len(), 1);
        assert_eq!(expected_both.shared[0].shared_objects, vec!["x", "y"]);
        assert!(expected_both.may_conflict.is_empty());
        assert!(expected_both.verify_against_claims(corpus.clone()).is_ok());
        assert!(expected_both
            .verify_against_corpus(
                corpus,
                Some(vec![agent(1), agent(2)]),
                Some(vec![agent(1), agent(2)])
            )
            .is_ok());
    }

    #[test]
    fn shared_corpus_verifiers_refuse_substitution_omission_injection_and_unselected_equivocation()
    {
        let a_x = claim("s", "p", "x", 1, 10);
        let a_z = claim("s", "p", "z", 1, 11);
        let b_y = claim("s", "p", "y", 2, 20);
        let corpus = vec![a_x.clone(), b_y.clone()];

        let base =
            compare_from_views(corpus.clone(), Some(vec![agent(1)]), Some(vec![agent(2)])).unwrap();

        // Filter substitution refused even though base is self-consistent for [A] vs [B].
        assert!(base
            .verify_against_corpus(
                corpus.clone(),
                Some(vec![agent(1)]),
                Some(vec![agent(1), agent(2)]),
            )
            .is_err());

        // Swapping ALL_REACHED_HERE vs Some([A]) refused even when claim slices are identical.
        let single_author_corpus = vec![a_x.clone()];
        let all_view_cmp =
            compare_from_views(single_author_corpus.clone(), None, Some(vec![agent(1)])).unwrap();
        assert!(all_view_cmp
            .verify_against_corpus(
                single_author_corpus,
                Some(vec![agent(1)]),
                Some(vec![agent(1)]),
            )
            .is_err());

        // Omitted claim relative to a larger corpus refused by both verifiers.
        let larger_corpus = vec![a_x.clone(), a_z, b_y.clone()];
        assert!(base.verify_against_claims(larger_corpus.clone()).is_err());
        assert!(base
            .verify_against_corpus(larger_corpus, Some(vec![agent(1)]), Some(vec![agent(2)]))
            .is_err());

        // Extra injected claim not present in corpus refused by both verifiers.
        let smaller_corpus = vec![a_x.clone()];
        assert!(base.verify_against_claims(smaller_corpus.clone()).is_err());
        assert!(base
            .verify_against_corpus(smaller_corpus, Some(vec![agent(1)]), Some(vec![agent(2)]))
            .is_err());

        // Equivocating ActionHash on an unselected author (9) in the corpus is refused.
        let bad_corpus = vec![
            a_x,
            b_y,
            claim("u", "q", "one", 9, 99),
            claim("u", "q", "two", 9, 99),
        ];
        assert!(
            compare_from_views(bad_corpus, Some(vec![agent(1)]), Some(vec![agent(2)])).is_err()
        );
    }
}
