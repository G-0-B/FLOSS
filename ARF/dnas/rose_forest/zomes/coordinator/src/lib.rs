use hdk::prelude::*;
use rose_forest_integrity::*;

mod budget;
mod ontology;
mod vector_ops;
mod view;

use budget::{consume_budget, get_budget_state, BudgetState};
use budget::{
    COST_ADD_KNOWLEDGE, COST_CREATE_THOUGHT_CREDENTIAL, COST_LINK_EDGE, COST_VALIDATE_TRIPLE,
};
pub use budget::{COST_COMPOSE_MEMORIES, COST_RECALL_UNDERSTANDINGS, COST_TRANSMIT_UNDERSTANDING};
use std::collections::BTreeMap;
use vector_ops::Vector;
use view::{
    compare_from_views as compare_claims_from_views, read_from_view, ClaimRef, View, ViewComparison,
};

#[derive(Serialize, Deserialize, Debug)]
pub struct AddNodeInput {
    pub content: String,
    pub embedding: Vec<f32>,
    pub license: String,
    pub metadata: BTreeMap<String, String>,
}
#[derive(Serialize, Deserialize, Debug)]
pub struct SearchInput {
    pub query_embedding: Vec<f32>,
    pub k: usize,
}
#[derive(Serialize, Deserialize, Debug)]
pub struct SearchResult {
    pub hash: ActionHash,
    pub score: f32,
    pub content: String,
}
#[derive(Serialize, Deserialize, Debug)]
pub struct AddEdgeInput {
    pub from: ActionHash,
    pub to: ActionHash,
    pub relationship: String,
    pub confidence: f32,
}

#[hdk_extern]
pub fn add_knowledge(input: AddNodeInput) -> ExternResult<ActionHash> {
    let agent = agent_info()?.agent_initial_pubkey;
    consume_budget(&agent, COST_ADD_KNOWLEDGE)?;
    let node = RoseNode {
        content: input.content.clone(),
        embedding: input.embedding,
        license: input.license,
        metadata: input.metadata,
    };
    let hash = create_entry(EntryTypes::RoseNode(node))?;
    // Link into the all_nodes discovery path — the DHT handles distribution
    // across neighborhoods automatically, no manual sharding needed.
    let all_nodes_path = Path::from("all_nodes");
    create_link(
        all_nodes_path.path_entry_hash()?,
        hash.clone(),
        LinkTypes::AllNodes,
        (),
    )?;
    Ok(hash)
}

#[hdk_extern]
pub fn vector_search(input: SearchInput) -> ExternResult<Vec<SearchResult>> {
    let query = Vector::new(input.query_embedding);
    let all_nodes_path = Path::from("all_nodes");
    let links = get_links(
        LinkQuery::try_new(all_nodes_path.path_entry_hash()?, LinkTypes::AllNodes)?,
        GetStrategy::default(),
    )?;
    let mut results: Vec<SearchResult> = Vec::new();
    for link in links {
        let target_hash =
            link.target
                .into_action_hash()
                .ok_or(wasm_error!(WasmErrorInner::Guest(
                    "Invalid action hash".into()
                )))?;
        if let Some(record) = get(target_hash.clone(), GetOptions::default())? {
            if let Some(node) = record
                .entry()
                .to_app_option::<RoseNode>()
                .map_err(|e| wasm_error!(WasmErrorInner::Guest(e.to_string())))?
            {
                let node_vec = Vector::new(node.embedding);
                // Skip embeddings with mismatched dimensions rather than
                // trapping the entire search — the DHT may contain embeddings
                // of varying sizes from different models.
                match query.cosine_similarity(&node_vec) {
                    Ok(score) => results.push(SearchResult {
                        hash: target_hash,
                        score,
                        content: node.content,
                    }),
                    Err(_) => continue,
                }
            }
        }
    }
    results.sort_by(|a, b| b.score.partial_cmp(&a.score).unwrap());
    results.truncate(input.k);
    Ok(results)
}

#[hdk_extern]
pub fn link_edge(input: AddEdgeInput) -> ExternResult<ActionHash> {
    let agent = agent_info()?.agent_initial_pubkey;
    consume_budget(&agent, COST_LINK_EDGE)?;
    let edge = KnowledgeEdge {
        from: input.from.clone(),
        to: input.to.clone(),
        relationship: input.relationship,
        confidence: input.confidence,
    };
    let hash = create_entry(EntryTypes::KnowledgeEdge(edge))?;
    create_link(input.from, hash.clone(), LinkTypes::Edge, ())?;
    Ok(hash)
}

#[hdk_extern]
pub fn budget_status(_: ()) -> ExternResult<BudgetState> {
    get_budget_state(&agent_info()?.agent_initial_pubkey)
}

#[derive(Serialize, Deserialize, Debug)]
pub struct CreateThoughtCredentialInput {
    pub content: Vec<f32>,
    pub connotation: i8,
    pub resonance: Vec<AgentPubKey>,
    pub impact: f32,
}

#[hdk_extern]
pub fn create_thought_credential(input: CreateThoughtCredentialInput) -> ExternResult<ActionHash> {
    let agent = agent_info()?.agent_initial_pubkey;
    consume_budget(&agent, COST_CREATE_THOUGHT_CREDENTIAL)?;

    let thought_credential = ThoughtCredential {
        content: input.content,
        connotation: input.connotation,
        provenance: agent.clone(),
        resonance: input.resonance,
        impact: input.impact,
    };

    let hash = create_entry(EntryTypes::ThoughtCredential(thought_credential))?;
    let thoughtforms_path = Path::from("all_thought_credentials");
    create_link(
        thoughtforms_path.path_entry_hash()?,
        hash.clone(),
        LinkTypes::AllNodes,
        (),
    )?;

    Ok(hash)
}

// --- Phase 1: Knowledge Triples ---

#[derive(Serialize, Deserialize, Debug)]
pub struct AssertTripleInput {
    pub subject: String,
    pub predicate: String,
    pub object: String,
    pub confidence: f32,
}

#[derive(Serialize, Deserialize, Debug)]
pub struct TripleResult {
    pub hash: ActionHash,
    pub subject: String,
    pub predicate: String,
    pub object: String,
    pub confidence: f32,
    pub author: AgentPubKey,
    pub created_at: Timestamp,
}

#[derive(Serialize, Deserialize, Debug)]
pub struct QueryTriplesInput {
    pub subject: Option<String>,
    pub predicate: Option<String>,
    /// Read only claims by these authors. Left out, the query returns every
    /// matching claim that has reached this peer.
    #[serde(default)]
    pub authors: Option<Vec<AgentPubKey>>,
}

/// Which filter field(s) the query applied.
#[derive(Serialize, Deserialize, Debug, Clone, Copy, PartialEq, Eq)]
#[serde(rename_all = "snake_case")]
pub enum FieldUsed {
    Subject,
    Predicate,
    Both,
}

fn filter_by_predicate<T>(
    rows: Vec<T>,
    predicate: &str,
    predicate_of: impl Fn(&T) -> &str,
) -> Vec<T> {
    rows.into_iter()
        .filter(|row| predicate_of(row) == predicate)
        .collect()
}

/// Claims, always together with the view they were read from (RFC-003).
#[derive(Serialize, Deserialize, Debug)]
pub struct TriplesInView {
    pub view: View,
    pub field_used: FieldUsed,
    pub results: Vec<TripleResult>,
}

#[hdk_extern]
pub fn assert_triple(input: AssertTripleInput) -> ExternResult<ActionHash> {
    let agent = agent_info()?.agent_initial_pubkey;
    consume_budget(&agent, COST_VALIDATE_TRIPLE)?;
    ontology::create_triple(
        &agent,
        input.subject,
        input.predicate,
        input.object,
        input.confidence,
    )
}

fn fetch_matching_triples(
    subject: &Option<String>,
    predicate: &Option<String>,
) -> ExternResult<(FieldUsed, Vec<(ActionHash, KnowledgeTriple)>)> {
    match (subject, predicate) {
        (Some(subject), Some(predicate)) => {
            let by_subject = ontology::query_by_subject(subject)?;
            let matched = filter_by_predicate(by_subject, predicate, |(_, t)| &t.predicate);
            Ok((FieldUsed::Both, matched))
        }
        (Some(subject), None) => Ok((FieldUsed::Subject, ontology::query_by_subject(subject)?)),
        (None, Some(predicate)) => Ok((
            FieldUsed::Predicate,
            ontology::query_by_predicate(predicate)?,
        )),
        (None, None) => Err(wasm_error!(WasmErrorInner::Guest(
            "E_QUERY: must specify subject or predicate".into()
        ))),
    }
}

#[hdk_extern]
/// Query triples by subject, predicate, or both.
///
/// When both fields are supplied, both are applied (intersected) and
/// `field_used` is `"both"`.
///
/// The result names the view it was read from. It does not include checks of
/// the claims: no check record exists yet (RFC-002).
pub fn query_triples(input: QueryTriplesInput) -> ExternResult<TriplesInView> {
    let (field_used, found) = fetch_matching_triples(&input.subject, &input.predicate)?;
    let (view, kept) = read_from_view(found, input.authors, |(_, triple)| &triple.source);
    let results = kept
        .into_iter()
        .map(|(hash, t)| TripleResult {
            hash,
            subject: t.subject,
            predicate: t.predicate,
            object: t.object,
            confidence: t.confidence,
            author: t.source,
            created_at: t.created_at,
        })
        .collect();
    Ok(TriplesInView {
        view,
        field_used,
        results,
    })
}

#[derive(Serialize, Deserialize, Debug)]
#[serde(deny_unknown_fields)]
pub struct CompareViewsInput {
    pub subject: Option<String>,
    pub predicate: Option<String>,
    /// Left view author filter. Left out (`None`), compares against every
    /// matching claim that has reached this peer ("all reached here").
    #[serde(default)]
    pub left_authors: Option<Vec<AgentPubKey>>,
    /// Right view author filter. Left out (`None`), compares against every
    /// matching claim that has reached this peer ("all reached here").
    #[serde(default)]
    pub right_authors: Option<Vec<AgentPubKey>>,
}

/// Comparison of two named views over one queried triple corpus (RFC-003).
#[derive(Serialize, Deserialize, Debug, Clone, PartialEq, Eq)]
#[serde(deny_unknown_fields)]
pub struct ComparedTriples {
    pub field_used: FieldUsed,
    pub comparison: ViewComparison,
}

fn triples_to_claim_refs(rows: Vec<(ActionHash, KnowledgeTriple)>) -> Vec<ClaimRef> {
    rows.into_iter()
        .map(|(hash, triple)| ClaimRef {
            subject: triple.subject,
            predicate: triple.predicate,
            object: triple.object,
            author: triple.source,
            hash,
        })
        .collect()
}

fn compare_queried_triples(
    field_used: FieldUsed,
    found: Vec<(ActionHash, KnowledgeTriple)>,
    left_authors: Option<Vec<AgentPubKey>>,
    right_authors: Option<Vec<AgentPubKey>>,
) -> Result<ComparedTriples, String> {
    let claims = triples_to_claim_refs(found);
    let comparison = compare_claims_from_views(claims, left_authors, right_authors)?;
    Ok(ComparedTriples {
        field_used,
        comparison,
    })
}

#[hdk_extern]
/// Compare two named views over the triples matching `subject`, `predicate`,
/// or both (RFC-003), without collapsing disagreements.
///
/// Reads one shared local snapshot and delegates to `view::compare_from_views`
/// so both views are computed from the same matching claim corpus.
pub fn compare_from_views(input: CompareViewsInput) -> ExternResult<ComparedTriples> {
    let (field_used, found) = fetch_matching_triples(&input.subject, &input.predicate)?;
    compare_queried_triples(field_used, found, input.left_authors, input.right_authors)
        .map_err(|e| wasm_error!(WasmErrorInner::Guest(format!("E_COMPARE: {}", e))))
}

#[derive(Serialize, Deserialize, Debug)]
pub struct PredicateInfo {
    pub name: String,
    pub category: String,
}

/// Retrieve a triple's full Record (entry + signed action with provenance).
/// Used by substrate bridge validation to verify author pubkey and timestamp.
///
/// This is a triple provenance verifier, so it returns the Record ONLY when the
/// fetched entry actually deserializes as a `KnowledgeTriple`. Passing the
/// ActionHash of an unrelated entry (e.g. a `RoseNode` from `add_knowledge`)
/// returns `None` rather than a raw Record a caller might wrongly decode/treat
/// as a verified triple.
#[hdk_extern]
pub fn get_triple_record(hash: ActionHash) -> ExternResult<Option<Record>> {
    let Some(record) = get(hash, GetOptions::default())? else {
        return Ok(None);
    };
    match record.entry().to_app_option::<KnowledgeTriple>() {
        Ok(Some(_)) => Ok(Some(record)),
        _ => Ok(None),
    }
}

#[hdk_extern]
pub fn get_predicates(_: ()) -> ExternResult<Vec<PredicateInfo>> {
    let mut predicates = Vec::new();
    for p in ontology::BASE_PREDICATES {
        predicates.push(PredicateInfo {
            name: p.to_string(),
            category: "base".into(),
        });
    }
    for p in ontology::AI_ML_PREDICATES {
        predicates.push(PredicateInfo {
            name: p.to_string(),
            category: "ai_ml".into(),
        });
    }
    for p in ontology::KNOWLEDGE_PREDICATES {
        predicates.push(PredicateInfo {
            name: p.to_string(),
            category: "knowledge".into(),
        });
    }
    Ok(predicates)
}

#[cfg(test)]
mod wire_tests {
    use super::*;

    #[derive(Serialize, Debug)]
    struct InputBeforeViews {
        subject: Option<String>,
        predicate: Option<String>,
    }

    #[derive(Deserialize, Debug)]
    struct AsCallersReadIt {
        view: View,
        field_used: String,
        results: Vec<TripleResult>,
    }

    #[test]
    fn a_caller_that_sends_no_author_list_still_decodes() {
        let old = InputBeforeViews {
            subject: Some("holochain".into()),
            predicate: None,
        };
        let input: QueryTriplesInput = ExternIO::encode(old).unwrap().decode().unwrap();
        assert_eq!(input.subject.as_deref(), Some("holochain"));
        assert_eq!(input.authors, None);
    }

    #[test]
    fn the_result_carries_its_view_and_the_field_used() {
        let author = AgentPubKey::from_raw_36(vec![1; 36]);
        let (view, _) = read_from_view(Vec::<AgentPubKey>::new(), Some(vec![author]), |a| a);
        let sent = TriplesInView {
            view: view.clone(),
            field_used: FieldUsed::Subject,
            results: vec![],
        };
        let read: AsCallersReadIt = ExternIO::encode(sent).unwrap().decode().unwrap();
        assert_eq!(read.view, view);
        assert_eq!(read.field_used, "subject");
        assert!(read.results.is_empty());
    }

    #[test]
    fn filter_by_predicate_keeps_only_matching_rows() {
        let rows = vec![("supports", "a"), ("contradicts", "b"), ("supports", "c")];
        let matched = filter_by_predicate(rows, "supports", |r| r.0);
        assert_eq!(matched, vec![("supports", "a"), ("supports", "c")]);

        let none = filter_by_predicate(vec![("supports", "a")], "is_a", |r| r.0);
        assert!(none.is_empty());
    }

    #[test]
    fn field_used_both_encodes_as_both() {
        use crate::view::{ALL_REACHED_HERE, FILTER_VERSION};
        let sent = TriplesInView {
            view: View {
                name: ALL_REACHED_HERE.into(),
                authors: None,
                filter_version: FILTER_VERSION,
            },
            field_used: FieldUsed::Both,
            results: vec![],
        };
        let read: AsCallersReadIt = ExternIO::encode(sent).unwrap().decode().unwrap();
        assert_eq!(read.field_used, "both");
    }

    fn sample_triple(
        subject: &str,
        predicate: &str,
        object: &str,
        author_n: u8,
        hash_n: u8,
    ) -> (ActionHash, KnowledgeTriple) {
        (
            ActionHash::from_raw_32(vec![hash_n; 32]),
            KnowledgeTriple {
                subject: subject.into(),
                predicate: predicate.into(),
                object: object.into(),
                confidence: 0.8,
                source: AgentPubKey::from_raw_36(vec![author_n; 36]),
                created_at: Timestamp::from_micros(0),
            },
        )
    }

    #[test]
    fn compare_views_input_defaults_missing_authors_and_rejects_unknown_fields() {
        let minimal = InputBeforeViews {
            subject: Some("s".into()),
            predicate: Some("p".into()),
        };
        let input: CompareViewsInput = ExternIO::encode(minimal).unwrap().decode().unwrap();
        assert_eq!(input.subject.as_deref(), Some("s"));
        assert_eq!(input.predicate.as_deref(), Some("p"));
        assert_eq!(input.left_authors, None);
        assert_eq!(input.right_authors, None);

        #[derive(Serialize, Debug)]
        struct InputWithExtraField {
            subject: Option<String>,
            predicate: Option<String>,
            extra: String,
        }
        let bad = InputWithExtraField {
            subject: Some("s".into()),
            predicate: None,
            extra: "unexpected".into(),
        };
        assert!(ExternIO::encode(bad)
            .unwrap()
            .decode::<CompareViewsInput>()
            .is_err());
    }

    #[test]
    fn compare_queried_triples_preserves_conflicts_and_round_trips_extern_io() {
        let author_a = AgentPubKey::from_raw_36(vec![1; 36]);
        let author_b = AgentPubKey::from_raw_36(vec![2; 36]);
        let rows = vec![
            sample_triple("s", "supports", "x", 1, 10),
            sample_triple("s", "supports", "y", 1, 11),
            sample_triple("s", "supports", "x", 2, 20),
            sample_triple("s", "supports", "z", 2, 21),
            sample_triple("only_a", "supports", "w", 1, 12),
            sample_triple("only_b", "supports", "v", 2, 22),
        ];
        let corpus = triples_to_claim_refs(rows.clone());

        let compared = compare_queried_triples(
            FieldUsed::Both,
            rows,
            Some(vec![author_a.clone()]),
            Some(vec![author_b.clone()]),
        )
        .unwrap();
        assert_eq!(compared.field_used, FieldUsed::Both);
        assert_eq!(compared.comparison.shared.len(), 1);
        assert_eq!(
            compared.comparison.shared[0].shared_objects,
            vec!["x".to_string()]
        );
        assert_eq!(compared.comparison.may_conflict.len(), 1);
        assert_eq!(compared.comparison.only_left.len(), 1);
        assert_eq!(compared.comparison.only_right.len(), 1);

        let decoded: ComparedTriples = ExternIO::encode(&compared).unwrap().decode().unwrap();
        assert_eq!(decoded, compared);
        assert!(decoded
            .comparison
            .verify_against_corpus(corpus, Some(vec![author_a]), Some(vec![author_b]))
            .is_ok());

        let mut tampered = compared;
        tampered.comparison.shared[0].shared_objects = vec!["z".to_string()];
        assert!(ExternIO::encode(tampered)
            .unwrap()
            .decode::<ComparedTriples>()
            .is_err());
    }

    #[test]
    fn compare_queried_triples_rejects_duplicate_action_hash() {
        let rows = vec![
            sample_triple("s", "supports", "x", 1, 99),
            sample_triple("s", "supports", "y", 2, 99),
        ];
        assert!(compare_queried_triples(FieldUsed::Subject, rows, None, None).is_err());
    }
}
