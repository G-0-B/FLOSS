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
