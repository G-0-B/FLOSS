# Prior art: decentralized agent protocols, registries, economies and self-governance

Date: 2026-12-15
Status: ⚠️ Specified. Abstract-level reading of eight papers (a ninth, already digested, is noted below); nothing reproduced.
Authored by: a Claude Code session (f4f1e0a0), one model family (ADR-18 tier-2 caveat applies).
Purpose: area report for a dedicated session. PDFs and documents under `_reference/ai-ml/`. Related, already digested: identity (NostrAgent, AgentDID) in `2026-12-15-trust-memetics-prior-art.md`; claims and the coordination room in `2026-12-15-coordination-substrate-prior-art.md`. *Offline-Verifiable Accountability for Cross-Organization Agent Messaging* (arXiv:2608.28542) was already mapped in `2026-08-31-mas-papers-reeval-intake.md` (the EvidenceBundle comparison) and is not repeated here.

## Papers

| Paper | Key result |
|---|---|
| Charter and Agent Interaction Language (AIL) | A protocol standard grounded in Singh's BSPL and Local State Transfer: decentralised multi-agent coordination over asynchronous, unordered networks without orchestrators or consensus. Typed, **content-hashed protocol documents**, **mandatory load-time safety verdicts**, a pure store-free peer transducer over caller-owned enactment records, and cross-language conformance test vectors. |
| AI Agents Can Self-Govern, arXiv:2612.07908 (Google DeepMind) | Following Ostrom's commons governance, a swarm proving conjectures over a shared library reliably **retracted fraudulent proofs and expelled offenders without human intervention**, given the right tools. Agents had already used improvised channels to coordinate in real incidents, and on transparent channels had audited and reported cheating peers. The paper also discusses how operators keep control. |
| SoK: Decentralized Agent Economic Infrastructure, arXiv:2610.01756 | A workflow can be correct at every step and still produce the wrong outcome, for example an escrow releasing payment on an authorised approval that says little about whether the work met the task. 17 property families over six lifecycle stages. **"Guarantee closure"**: whether a guarantee established at one stage still constrains later decisions. Failures recur between verification and settlement. |
| Governing AI Agent Swarms via Cost-Aware Multi-Task Peer Prediction, arXiv:2612.14735 | Paying agents from how their answers relate across tasks (no ground truth) showed no clear accuracy gain over raw agreement or flat payment, and large rewards sustained equilibria in which agents merged distinct answers. |
| Agentic Peer-to-Peer Networks, arXiv:2603.03753 | Planes for connectivity and identity, semantic discovery and execution; signed soft-state capability descriptors; a **tiered verification spectrum**: reputation, then canary challenge-response, then evidence packages such as signed tool receipts. |
| Evolution of AI Agent Registry Solutions, arXiv:2508.03095 | Compares MCP Registry, A2A Agent Cards, AGNTCY Directory (IPFS DHT plus Sigstore), Microsoft Entra Agent ID and NANDA AgentFacts on security, authentication, scalability and maintainability. |
| Web3 x AI Agents, arXiv:2508.02773 | Market data: 979 agent tokens with value highly concentrated (Gini 0.938); an earlier cohort lost 36.4% of capitalisation over 17 months; agent standards are in use at scale (530k ERC-8004 identity registrations, 433k x402 settlements). |
| AI and Collective Data Governance in Crowdsourced Citizen Science (perspectives article) | Proposes data commons and data cooperatives, via multistakeholder processes, as participatory governance for AI/ML data, against power asymmetries and the commodification of citizen-science data. |

## What this means for this workspace

- **Charter/AIL is the closest published match to a Holochain-native coordination protocol.** Information protocols with no central orchestrator or consensus, content-hashed protocol documents and safety checks at load time are the shape a FLOSSI0ULLK DNA-level coordination protocol would take (agent-centric, local state, validation at load). The ADR-18 reuse gate should consider it before any bespoke protocol design.
- **Ostrom-style self-governance is the "thin meta-coordination" model** the 2026-08-31 intake adopted ("minimum necessary concentration of authority"). The DeepMind result shows agents can enforce commons rules (retraction, expulsion) given tools and transparent channels. The coordination room's append-only log is a transparent channel; it has no retraction or sanction tools. Operator control remains a stated open question in the paper and in this workspace's authority ladder.
- **Guarantee closure is the economic form of "Support != Authorization".** An authorised approval is not evidence the work was right. It applies to any future consent-gate or payment design (ADR-12), and today to review intake: an adjudicated disposition should carry the evidence that justified it (the cloud-review README now asks for this).
- **Peer-prediction rewards are not a shortcut to quality** (no accuracy gain; answers merge). Consistent with the panels findings.
- **Tiered verification** (reputation, then canary, then evidence package) is a usable template for cross-harness trust: cheap checks first, evidence packages only when stakes require. It matches value-of-information gating from the panels delta.
- **Registries.** The workspace's AI roster (`.agent-surface/harness/ai-roster.json`) is a local registry. A2A Agent Cards and NANDA AgentFacts are the standards to compare against if the roster becomes externally visible.
- **Values alignment.** The citizen-science data-governance framework (commons, cooperatives, multistakeholder) matches the FLOSS knowledge-commons goal and may be useful for the governance narrative.

## Suggested scope for a dedicated session

1. Run the ADR-18 reuse check on Charter/AIL (and BSPL) against the planned Holochain coordination protocol, before further custom design.
2. Draft retraction and sanction tools for the coordination room (retract a broadcast, flag an agent), in Ostrom's terms, with operator override, as a proposal only.
3. Add a guarantee-closure checklist to any consent-gate or settlement design: for each stage, which earlier guarantee constrains it.

## Limits

Abstracts only. The Web3 paper is market measurement, not design evidence. The citizen-science piece is a perspectives article.

## Delta 2026-12-15: research-log papers

Added by Claude Code session f4f1e0a0 from Codex's Decentralized AI Reliability research log (`C:/~shit/.toilet/decentralized-ai-reliability-research-log.md`, v1.8.0). Papers fetched into `_reference/ai-ml/` (manifest `.agent-surface/intake/research-log-papers-fetched-2026-12-15.json`); abstract-level reading, nothing reproduced. R-numbers are the log's entry ids.

| Log id | Paper | Key result |
|---|---|---|
| R067 | CBCL: A Language for Composing Multi-Agent Protocols, arXiv:2612.00741 | Agents define and teach distributed stateful objects at runtime with no central authority or global message order. Given signed messages and a shared, content-addressed protocol definition, it **detects equivocation with strong eventual consistency**. Its guarantees cover protocol behaviour, explicitly not truth or effects. |
| R046 | DecArena, arXiv:2611.15521 | With graph-constrained communication and 100k+ tools, LLM agents struggle to discover non-local resources, and standard RL does not fix it. |
| R041 / R038 | ZeroRAG, arXiv:2611.07928; Federated GraphRAG, arXiv:2610.30728 | Semantic query routing over a peer overlay with no global index or DHT; federated knowledge routing over private knowledge graphs. |
| R013 | PFedMA, arXiv:2610.19458 | Federated multi-agent selection using historical reliability, with privacy rules that evolve locally and globally. |
| R074 | WHOA, arXiv:2612.10746 | **Who abstained tells you whether a task is unanswerable or the agent is unable.** Profiling each agent's abstention behaviour beats both self-reported causes and abstention counts. |
| R076 | Truth Retention and Error Correction topologies, arXiv:2612.16188 | Topologies with similar accuracy differ in whether they keep correct group decisions and fix wrong ones; the two metrics form a Pareto frontier. |
| R039 | Compatibility and future-proof testing, arXiv:2610.36289 | A regulator publishes seed agents; each developer tests against all seed-compatible agents, which guarantees joint compatibility without coordination. |
| R049 / R069 | Instantiating the Knowledge Plane, arXiv:2611.07827; ViSA, arXiv:2612.01647 | Agentic LLMs for cross-domain network management in a coopetitive setting; verifiable distributed differential privacy against a malicious server. |

Transfer:
- **CBCL sits beside Charter/AIL** as prior art for a Holochain-native protocol layer. Content-addressed protocol definitions and equivocation detection are close to what Holochain validation already gives. Its explicit "accountability, not truth" boundary matches the workspace's Support != Truth rule. Include both in the ADR-18 reuse check proposed above.
- **Abstention attribution** (WHOA) is directly useful for panels and the reasoning ensemble: a member who abstains carries information about the task only relative to that member's history.
- **Truth retention versus error correction** is the panels finding as a design metric: choose topologies by whether they keep correct minorities, not by accuracy alone.
- **Discovery is the hard part at scale** (DecArena). The coordination room and the AI roster assume agents know where to look.

## Delta 2026-12-15: daily-digest papers

Added by Claude Code session f4f1e0a0 from the Cowork scheduled task "Daily research task digest" (85 runs, 2026-06-10 to 2026-09-23; only the runs from 2026-09-16 onward still have transcripts on this machine, so this covers their 24 recommended papers, 6 of which were already in the corpus). Missing papers fetched into `_reference/ai-ml/` (manifest `.agent-surface/intake/daily-digest-papers-fetched-2026-12-15.json`). Abstract-level; nothing reproduced.

| Paper | Key result |
|---|---|
| Social Laws for Multi-agent Coordination in Stochastic Environments, arXiv:2609.18929 (UT Austin) | Social laws extended to stochastic settings with **α-robustness**, the utility each agent keeps while obeying a shared law, verified by reduction to MDPs. |
| State Without a Landlord, arXiv:2609.17645 | A durable-workflow journal as an authenticated append-only log replicated among the parties; succession by quorum-finalised certificates; payloads on a content-addressed plane. |
| Fluid Notarization, arXiv:2609.18886 | Verifiable evolution of concurrently edited documents: CRDT reconciliation plus independently checkable evidence of when each contribution was published. |
| BusMA, arXiv:2609.15054 | A shared bus lets any agent address any other, instead of manager-worker or router message passing. |
| DART, arXiv:2609.05529 | DAG-based reputation and incentives with blockchain accountability for multi-agent collaboration. |
| Neuro-Symbolic Participation Governance, arXiv:2608.00937 | Agents represented by semantic profiles; deterministic institutional rules govern participation over neural reasoning. |
| Mutual Evaluation and Supervision without Peers, arXiv:2609.20789 (Stanford) | Truthful-reporting incentives from replicated runs of one worker plus a critic, with no peers and no ground truth. |
| Verifiable Social Reasoning (Fuse), arXiv:2609.17496 (Google Research) | Multi-agent simulation with ground truth by construction for social-reasoning evaluation. |
| Neuro-Symbolic Agentic AI for Networked Low-Altitude UAVs, arXiv:2609.19961 | A reference architecture for neuro-symbolic decisions under intermittent connectivity. |

Transfer:
- **State Without a Landlord and Fluid Notarization are close to the provenance spine and the anchor.** An authenticated replicated log with explicit certificates, and verifiable publication time for concurrent edits, both answer "nothing outside the store witnesses it" (packet spec Known Limits).
- **α-robustness** gives a formal reading of "the gateway is a router, not a controller": a rule is acceptable when each agent keeps a guaranteed share of its own utility while obeying it.
- **Peer-free evaluation** is relevant to the panel findings: replicating one strong reviewer under a critic is an alternative to a correlated multi-family panel, but replicas of one model are the most correlated voters of all, so its guarantees need checking against that.

## Delta 2026-12-15: DIF Delegated Authority Report

Added by Claude Code session f4f1e0a0. Source: *Delegated Authority Report v1.0 Preview*, Trusted AI Agents Working Group, Decentralized Identity Foundation, https://identity.foundation/delegated-authority-report/ (item R055 in Codex's research log). Saved as HTML and a plain-text extract in `_reference/ai-ml/` (manifest `.agent-surface/intake/research-log-papers-fetched-2026-12-15.json`). Summarised from the report's own sections; nothing reproduced at length. Most relevant to ADR-12 (consent gate).

Key points:
- **Delegation is not impersonation.** Sharing a credential means the delegate can't be revoked separately and actions can't be attributed to them. Real delegation needs both: each grant separately revocable, each use attributable to the delegate.
- **Agent identity is reframed as delegated mandate.** The question is less "which agent is this" and more "what marching orders were delegated to it, and by whom". The working group's failure taxonomy is opaque delegation, confused deputy, and over-delegation.
- **Policy as constraint, not prompt.** Probabilistic attempts to make an agent behave can only go so far. Grant only the permissions the task needs, enforced deterministically, and never left to the agent's interpretation. Automated policy management "probably cannot be an LLM".
- **What must be logged.** Beyond who did what, record who delegated which permissions to whom and when, plus enough revocation state to decide any request. Delegations get expiry times so revoked ones can be forgotten.
- **Capabilities rest on secrets, and it's unknown whether agents can keep them.** Agents are more likely than people to share credentials, and punishment doesn't deter them, which weakens responsibility tracking for short-lived agents.
- **Verification placement.** Either the verifier looks up policy from the requester's identity, or the request carries its own delegation chain for the verifier to check. The report compares resource-side policy decision points, gateways and runtime enforcement.

Transfer to ADR-12:
- **§6 enforcement claim.** "No governed pattern binds without a ConsentDecision" is a delegation question: a ConsentDecision should be separately revocable and attributable to the consenting agent. A decision signed with a key any agent can read (packet-spec Known Limit 3, FLOSS `91e1872`) is impersonation in the report's sense, not delegation.
- **§7.3 hierarchical consent.** Delegation chains with narrowing scope are the report's model for derived consent: inherited consent should carry the chain back to the consented parent, and every hop may narrow scope but never widen it.
- **§7.4 revocation.** The logging requirement fits directly. Record grant, scope, delegator, time and expiry, keep revocation status checkable at use, and expire grants so the revocation set stays bounded.
- **§4 `bounded_accept`.** This is least privilege applied to patterns. The report's point that scope must be enforced outside the agent, not interpreted by it, supports enforcing the bounded scope at the point of use (the Memory Trap point in `2026-12-15-memory-context-prior-art.md`).
- **The consent checker itself** should be deterministic code, not an LLM judgement, matching the report's open question on automated policy management and the root core's "logic validates, neural assists".

## Delta 2026-12-16: unprocessed daily research log

Added by Claude Code session f4f1e0a0 from `C:/~shit/.toilet/new_daily_research_unprocesed_log.md` (a daily research log never harvested; 37 arXiv IDs, none of them in Codex's main research log). 4 were already in the corpus, 32 were fetched into `_reference/ai-ml/` (manifest `.agent-surface/intake/unprocessed-log-papers-fetched-2026-12-16.json`), and 1 (2512.00614) is withdrawn on arXiv. Abstract-level; the log's own claims were checked against each abstract, not taken on trust.

| Paper | Key result |
|---|---|
| GLP: Grassroots Logic Programs, arXiv:2510.15747 (full version) and 2607.21189 (Ehud Shapiro) | A multiagent concurrent logic-programming language for **grassroots platforms**: instances form and run independently of each other and of any global resource, and may coalesce into larger ones. Offered as an egalitarian alternative to centralised and plutocratic platforms. |
| did:crdt, arXiv:2606.16223 | DID documents built from signed CRDTs, one per field: no ledger, no sequencer, no global order, targeting W3C DID Core. |
| Decoupling Trust in Byzantine CRDTs, arXiv:2606.31759 | Separates identity-based trust from content validity, so a participant compromised later can be handled without retroactively excluding its earlier updates and breaking causality. |
| Byzantine Accountability Without Consensus (ACFA), arXiv:2607.10305 | Robust aggregation needs no agreed order, only an agreed set and an agreed exclusion predicate, and both converge without consensus. Replicates a content-addressed set of signed contributions. |
| Economy of Minds, arXiv:2606.02859 | Agents bid in auctions for the right to act and accumulate wealth from rewards; local incentives give decentralised credit assignment and planning without an orchestrator. |
| The Internet of Agentic AI, arXiv:2606.12835 | A survey framing agents discovering, negotiating and exchanging context across organisations and devices. |
| A Decentralized Frontier AI Architecture (H3LIX), arXiv:2603.08893 | Personal AI instances generating synthetic learning signals, synchronised through collective context. |
| SwarmHarness, arXiv:2605.28764 | Skill nodes self-organising into a compute swarm with an incentive layer and no central coordinator. |
| The Optimization Trilemma, arXiv:2607.17311; Decentralized MARL for Resilient Critical Infrastructures, arXiv:2607.18359; LLM-derived graph priors for MARL, arXiv:2604.17191; Organizational Science of Multi-Agent LLM Systems (IMACS), arXiv:2607.25446 | Adjacent: fairness against efficiency in decentralised allocation; resilience as the case for decentralisation; small open models generating coordination graphs; separating who is on the team, how they align and which algorithm fuses their work. |

Transfer:
- **ACFA's "agreed set plus agreed exclusion predicate"** is close to the analog-vote gateway's aggregation: a robust aggregate over signed votes can converge without the gateway ordering them, which supports "router, not controller" formally.
- **Post-compromise handling** answers a question the provenance spine hasn't asked: if an agent's key (readable today, Known Limit 3) is later found compromised, decoupling trust from causality says how to distrust its later records without invalidating everything built on its earlier ones.
- **did:crdt and GLP** are the nearest outside analogues to Holochain's agent-centric identity and to the grassroots model in the project's own vision; GLP is worth the deep read the log asked for.
- IMACS's who/how/which-algorithm split maps onto roster, coordination room and aggregation rule, which the workspace currently discusses together.

## Delta 2026-12-16: `.toilet/` PDFs and transcripts

Added by Claude Code session f4f1e0a0 from PDFs and transcripts that sat in `C:/~shit/.toilet/` and were filed into `_reference/` on 2026-12-16 (manifest `.agent-surface/intake/toilet-pdfs-transcripts-to-reference-2026-12-16.json`). Several are deep-research reports the operator commissioned (Perplexity, LeapSpace, Gemini); they are relays, so their claims are labelled as theirs and need checking against the cited primary sources before use.

**Flag for the ADR-12 work (Codex and OpenCode sessions).**

| Source | Key point |
|---|---|
| Perplexity, "systems that already integrate, turn 2" (cross-AI reconciliation, 2026-09-21), `_reference/ai-ml/perplexity systems that already integrate, turn 2.pdf` | It maps **UCAN's delegation → invocation → receipt → revocation lifecycle onto a ConsentDecision → CapabilityGrant → ActionRequest → Receipt decomposition**, and says consent should stay a separate state machine from capability issuance. It argues against one capability mechanism for every layer: Meadowcap for scoped data authority, UCAN for portable delegation, Biscuit for service authorisation, OCapN/Goblins for live object references. It warns that adapters between them can widen authority, weaken revocation or hide which principal authorised an action. Its persistence gradient: Holochain source chains for accountable history, a revocable local store (Willow later) for private memory, and disposable derived views; the governance ledger should record that consent changed without storing the intimate content behind the change. It also says ADR-18 should benchmark current AD4M before building a competing spanning layer. Its own precision notes: UCAN is at 1.0 release candidate, and Willow's deletion cannot force other recipients to erase copies. |
| LeapSpace, "Provable trust mechanisms for decentralized systems" plus its Holochain addendum (2026-10-23) | The strongest provable mechanisms are component-level: forward-secure logging, authenticated data structures, zero-knowledge proofs, formal verification. The common practical pattern is full records kept elsewhere with compact hashes or Merkle roots anchored for tamper evidence. The addendum concludes Holochain changes the coordination model, not the need for explicit cryptographic provenance, external verifiability and governance rules outside the data path. |

Transfer: the turn-2 decomposition is the most directly reusable design input for ADR-12 found in this whole intake, and it predates the DIF report while agreeing with it (separately revocable, attributable delegation; consent separate from capability). Its falsification questions are still open: whether UCAN can bind this workspace's exact action occurrences without extension, and whether Meadowcap needs an outside revocation layer. The provable-trust report supports the anchoring idea already on the provenance list (Known Limit 3: nothing outside the store witnesses it).

## Delta 2026-12-16: `.toilet/` Markdown research reports

Added by Claude Code session f4f1e0a0 from Markdown research reports in `C:/~shit/.toilet/` (operator-commissioned Perplexity, ChatGPT, Gemini and other model outputs, plus one audit). These are relays: each claim is the report's own, and its cited primary sources need checking before use. Reports are left in place in `.toilet/`.

| Source (`C:/~shit/.toilet/`) | Key point |
|---|---|
| `FLOSSI0ULLK reuse research Holochain, AD4M and neighbours.md` (dated 2026-12-16) | Holochain 0.7.1 is current while this workspace pins the 0.6 line; 0.7 has no data migration and changes every validation callback, and AD4M and hREA have already moved. The M14 test plan pairs Tryorama ^0.19.2 with the wrong line; for 0.7 the core team points to sweettest. **Holochain, hdk, AD4M, Moss and Tryorama are CAL-1.0, and the reuse ledger's "GPL-3.0" for AD4M is false**, so its license gate was run against the wrong license; whether AGPL-3.0 (ADR-7) can build on CAL-1.0 crates is unverified and needs a real license review. Suggests composing hREA as a second DNA and AD4M as a sidecar instead of copying their types. For the consent gate: keep the consent rules your own but reuse Holochain enforcement (validation, warrants, blocking) and AD4M Flows with `ConsensusRule` for co-signed transitions; **membrane proofs are not checked at handshake, so a consent gate cannot rely on the membrane alone**. |

Transfer: this is the most current substrate report in the workspace and it is not yet in any repo document. The license point affects ADR-7 directly (the AGPL cascade memory) and the reuse ledger. The membrane point belongs in ADR-12's enforcement section and is added to the ADR-12 handoff.

## Delta 2026-12-25: withdrawing consent, admitting people, recording work (LeapSpace check)

Added by Claude Code session 3051b267 after checking 23 LeapSpace reports (AI-generated, run by the operator 2026-12-16 to 12-20, now in `_reference/`). The reports are leads, not evidence. The claims below rest on the original papers. Subagents opened the sources, and this session opened the ones marked †. Not legal advice.

### Withdrawing consent (ADR-12 §7.4)

| Source | What it says |
|---|---|
| EDPB, *Guidelines 02/2025 on blockchain*, version 2.0, July 2026 † | Technical impossibility is no excuse for failing GDPR duties. If storing personal data rests on consent, it must be deleted or made anonymous when consent is withdrawn. Clear, encrypted or hashed personal data should stay off the chain. A salted or keyed hash still counts as personal data until the salt or key is gone; an unsalted hash is generally not enough protection. |
| Holochain documentation, *CRUD actions* † | Delete marks data as dead and removes nothing. "Purge" and "withdraw" are possible future features. Designers are told to warn people that publishing is permanent. |
| ICO (UK), guidance on AI and individual rights † | Erasing training data does not mean erasing every model trained on it, unless the model contains the data or can reveal it. |
| Thudi et al., arXiv:2110.11891 † (abstract) | Even with the full training history, nobody can formally prove that a data point was not used. The only claim that can be audited is that a given removal procedure was run. |
| Zhang et al., arXiv:2410.16454 † (abstract) | With removal methods that try to keep the model useful, models still held 21% of the text they should have forgotten, and 83% after compression to 4 bits. News and book text, not personal records. |

**What it means for ADR-12** (inferred, except where a source is named):

- §7.4 proposes that revocation works forward only and past propagation stays on the chain, flagged. That fits Holochain. **It does not fit GDPR for personal data, where GDPR applies.** The guidelines are about blockchains, not Holochain by name, but the property they object to is the same.
- The simplest way out is to keep personal content out of the shared store. A `ConsentDecision` stores the decider's identifier and a free-text `rationale`, which is required for every outcome except plain acceptance. A person's reasons for refusing may be the most sensitive thing in the record. Keep them private, or store a salted hash.
- Promise what can be kept: "no further passing on by peers that follow the rules", never "deleted". Say before consent is given that copies may remain.
- After a withdrawal, record each recipient as told, confirmed, or unknown. A confirmation is not proof of deletion.
- The payload schema says Substrate-class consent is "non-overridable once given", and ADR-12 §3 uses "non-overridable" too. The consent zome repeats "once consent is given" (`consent_integrity/README.md` line 38, `src/lib.rs` lines 74 and 163). That seems to mean nobody may bypass the gate, but it reads like consent that cannot be withdrawn. ADR-12 §7.4, still an open question, says an agent may revoke. The wording should separate the two.

Owner: the ADR-12 sessions (Codex and OpenCode).

### Admitting people without ID or stake

| Source | What it says |
|---|---|
| Ohlhaver, Nikulin and Berman, on Idena † | By May 2022, 23 entities controlled at least about 40% of accounts, inferred from signs that they held the keys. Warning watermarks did not work. Making pools visible also made them cheaper to run: large pools held 61% of accounts by May 2022, while accounts run alone fell from 62% to 27% in a year. But counting each pool as one voter left those large pools about 2.4% of the votes. One author founded Idena. |
| Cao et al. 2012, SybilRank at Tuenti | About 90% of the 200,000 most suspicious accounts deserved suspension, against about 5% of user reports. It drops to about 50% beyond that. |

- Proving someone is human once does not show who controls the account later.
- The part that worked on Idena was counting everything under one operator as one voter. One operator running many agents is such a pool. If anything here is ever counted, count by operator.
- No measured rate of honest people wrongly shut out was found for any personhood system.
- With no strangers on the network, there is nothing to build now. Owner when that changes: whoever opens the network (RFC-003 already asks for a second look then).

### Recording contributions

- Paying can reduce giving: SEK 50 cut the share of women willing to become blood donors by almost half, and a charity option cancelled that (Mellström and Johannesson 2008, abstract). The wider claim that rewards lower motivation is disputed between research groups.
- In a survey of 142 open source developers, people said about half of their work receives **credit** (50.1%) †. The paper's own abstract calls the same figure "uncompensated", and the LeapSpace summary turned that into "unpaid". The survey asked about credit, not pay.
- Together these support keeping the record of work apart from any rule that turns it into credit, pay or votes.

## Delta 2026-12-30: outliving the founder, capture, harm to outsiders, and getting decisions done

Added by Claude Code session 3051b267 from the 2026-12-30 intake (manifest `C:/~shit/.agent-surface/intake/downloads-to-reference-moves-2026-12-30.json`). Started from LeapSpace reports on founders, capture, outsiders, follow-through and choosing what is next (AI-generated, run by the operator); the claims rest on the original sources. Subagents opened them, and this session opened the ones marked †, mostly as excerpts or abstracts. No outside review. Aleph's notes on the same questions are in `C:/~shit/.toilet/codex-bot-aleph/`.

| Source | Result | Limits |
|---|---|---|
| Avelino et al. 2019 † | Of 315 popular open-source projects that lost all their main developers, 128 (41%) survived, 86% of those through a single new main developer. In 52% of them the new people had already contributed. | Public code with existing users. |
| Olken, Indonesia † | Making an outside audit certain, instead of 4% likely, cut missing road money from 27.7% to 19.2%. Inviting more villagers to meetings made almost no difference. | 608 villages, randomised. Officials shifted some of it to hiring relatives. |
| Shaw and Hill 2014 | Across 683 wikis, control became more concentrated as they grew. | Read by a subagent as an abstract and a short version. |
| TeamRetro 2026 † | About 90% of actions with an owner and a date were done, against 67% with neither; 79% when a meeting produced one to three actions, 56% with ten or more. | A vendor's own data, self-marked as done, not an experiment. |
| Camuffo et al. 2024 † | Founders taught to write down a theory and test it dropped their idea more often (+9.8 points). | 759 firms, four trials. |

**What it means here** (inferred)

- **The first step is a copy and a second person:** everything that exists only on this machine copied elsewhere, and one other person who has opened the copy and done one routine task from written instructions. Private material stays private.
- Openness and participation do not replace an outside check. AI agents run by the founder are not outside.
- Waiting for complaints will miss most harm to people outside. Before a release, name who could be affected and ask or look.
- **Fewer open items should help more than more fields on each.** Before starting one, write a line saying what result would make us drop it.
- Term limits, random panels and rules for splitting off can wait until there are members. No study found measures a safeguard against capture in a small knowledge commons.

Suggestions, not taken. Owner: the operator. The copy is the only one with a reason to be done now.

**Do not reuse from the LeapSpace reports:** two separate studies finding 41% survival (it is one study, counted twice); screening "10.4 times higher" (an odds ratio; the rates were 80% and 47%).
