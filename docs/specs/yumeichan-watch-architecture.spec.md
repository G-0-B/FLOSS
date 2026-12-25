# Yumeichan Watch Architecture

**Version:** 1.0
**Truth Status:** ⚠️ Specified
**Supersedes:** Legacy Watch-interface documentation (Archive)
**Context:** Sycophancy Resistance Protocol v2.0 (SRP v2.0) and Local Agent Node (Layer 4.5)

## 1. Overview
The Yumeichan Watch Architecture defines the hardware edge-node for the YumeiCHAIN network. Unlike early centralized assumptions, the watch is a **Thin Capability Client and Sensory Edge**. It does not perform heavy inference or run safety linters; it holds OCapN capability tokens and routes telemetry to the user's Local Agent Node (Layer 4.5) where Multi-Agent Debate and Contrastive Decoding occur.

## 2. Core Principles
1. **Analog Coordinate Space:** Watch affective-state and resonance mapping uses the continuous analog spectrum `[-1.0, +1.0]`. `ThoughtCredential.connotation` is the explicit current exception: its live representation remains ternary `i8` (`-1/0/+1`), while its analog migration is ⚠️ Specified and deferred.
2. **Decentralized Anti-Sycophancy:** No centralized telemetry or global "safety limits." Sycophancy resistance is maintained locally via capability tokens (OCapN) limiting intimacy TTLs.
3. **Dose-Response Intimacy:** Affective disclosures and proactive haptic engagements require explicit, time-bounded grants (maximum 2 hours). "Resonance flooding" is structurally prevented by forced capability expiration.

## 3. Component Architecture

### 3.1 The Watch (Capability Client & Sensor)
- **Role:** Physical UI, biometric telemetry gatherer, and cryptographic capability holder.
- **Functions:**
  - Emits `Claim` and `Vote` payloads to the Local Consensus Gateway (Layer 4.5).
  - Holds Ed25519 keys for signing capability grants.
  - Monitors local biometric streams (e.g., HRV) and maps them to analog resonance vectors.

### 3.2 Local Agent Node (Layer 4.5 Gateway)
- **Role:** Heavy inference engine, Multi-Agent Consensus router, and Sycophancy defense.
- **Functions:**
  - Receives Watch telemetry.
  - Validates capability tokens before allowing AI ensembles to query affective memory.
  - Executes Contrastive Decoding to penalize sycophantic probabilities before sending responses back to the Watch.

## 4. Substrate Bridge & Capability Schema (`yumeichan-watch-capabilities.schema.json`)
Capability grants generated for the watch are validated by `FLOSS/docs/specs/yumeichan-watch-capabilities.schema.json` (and `FLOSS/scripts/yumeichan_watch_capabilities.py`), which models 9 OCapN grant fields: required `capability_id`, `grantor_pubkey`, `grantee_pubkey`, `capability_type` (`AFFECTIVE_MEMORY_READ` | `PROACTIVE_HAPTIC_ENGAGEMENT` | `BIOMETRIC_TELEMETRY_STREAM`), `analog_threshold_bounds` (`[min, max]` in `[-1.0, +1.0]`), `ttl_seconds` (`1..7200`), `issued_at`, and `proof` (`{algorithm: "Ed25519", canonicalization: "RFC8785", payload_digest, signature}`), plus optional `locale_context`.

`ThoughtCredential`, `KnowledgeTriple`, `Claim`, and `Vote` are architectural types outside the capability-grant schema and map to the `rose_forest` DNA / local consensus gateway:
- **`ThoughtCredential`:** Its live `connotation` field remains ternary `i8` (`-1`, `0`, `+1`). Migration to an analog representation is ⚠️ Specified and deferred because it is a data-model change with migration implications.
- **`KnowledgeTriple` confidence:** Mapped from Watch biometric/affective inputs to the `confidence` field in the Holochain integrity zome.

## 5. Security & Sovereignty
- **Fail Closed:** If a capability token expires, the Watch immediately drops to "Direct-Analytical" mode. No affective resonance or proactive engagement is allowed without a fresh, user-signed grant.
- **No Sycophancy Linter Bypass:** The Local Agent Node cannot bypass the Multi-Agent Debate requirements for affective responses, ensuring the Watch cannot be used as a backdoor for limbic hijack.
