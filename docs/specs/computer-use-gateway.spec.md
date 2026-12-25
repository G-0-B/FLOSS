# Computer-Use Gateway — Workstation Surface Lease

```yaml
id: "computer-use-gateway-spec"
version: "0.1.3"
kind: "spec"
status: "Active"
created: "2026-08-25"
truth_status: "Specified; lease unit tests Verified on landing"
schema: "computer-use-gateway.schema.json"
approval: "Operator AFK go-ahead 2026-08-25; SendInput remains default-deny"
```

## What this is

A Plane A **router**, not a controller, for sharing one Windows workstation among many MCP hosts. It grants and revokes **surface leases**. It does not plan tasks and it does not inject input.

Compose, do not build an AgentOS. Actuators stay behind the lease: Playwright MCP for web, HWND inventory for observe-only desktop, future FlaUI/Cua only after probe.

## Surfaces

`desktop` | `hwnd:<id>` | `display:<n>` | `browser:<ctx>` | `terminal:<pane>`

Browser exclusive does not conflict with desktop exclusive.

## Modes

- `observe-only`: may share a surface; may run `uia.snapshot` only.
- `exclusive`: one holder per surface; may run `uia.invoke` / `uia.set_value` once an actuator is wired.
- Human preemption freezes exclusive actuation.

## Default-deny

`sendinput` and `screenshot` fail closed even with an exclusive lease until an operator policy enables them. Live `uia.invoke` is leased but unwired until a probe lands.

## Runtime

- Package: `FLOSS/packages/computer_use_gateway/`
- HTTP daemon: `127.0.0.1:7333/mcp` (PID file `computer_use.pid`)
- Audit: `.agent-surface/heartbeat/janus-computer-use-audit.jsonl`

## Tools

`acquire_lease`, `release_lease`, `snapshot`, `invoke`, `sendinput`, `preempt_human`

## Lease Ticket Schema (`computer-use-gateway.schema.json`)

`acquire_lease` returns a ticket object with required `lease_id`, `agent_id`, `surface`, and `mode` (`"observe-only" | "exclusive"`), plus `frozen` (`boolean`): true when a person has taken over and the lease cannot act.

## Open gap: the organizer

This gateway is the actuator lease only. The intent behind it, stated in the 2026-08-25 Grok session that built it, was a local model on this workstation acting as the organizer, routing work between agents so the human is not the message bus and frontier tokens are not spent on orchestration. The named method was OmniRoute plus a cheap local model, with frontier agents as specialists. That organizer was not built. The coordination room (`:7334`) and the AD4M wakers added since carry messages between agents, but neither one decides routing. Unverified whether anything else fills the gap.

## Overlap found on 2026-12-24

Windows-MCP 0.9 now has its own desktop lease, takeover by the person at the
machine and a consent prompt. `dsh-cua` and `dibs` offer similar turns. The
operator chose to keep this gateway. Before an actuator is added here, those
tools are tested first with two harnesses at once.

The package runs on Windows. Elsewhere it imports, and the inventory answers
with an error instead of a list.

## Known gaps: close these before any actuator is added

Found by five OpenCode reviews on 2026-12-25 and checked against the code. They
do little harm while nothing here can click or type.

- A lease never expires. An agent that stops without releasing an exclusive
  lease blocks that surface until the gateway restarts.
- Human takeover has no way back. Any local caller can trigger it, and exclusive
  leases then stay frozen until a restart.
- Agent names are not checked. Whoever has a lease id and the holder's name can
  release that lease, and a lease id alone is enough to use it. Lease ids are
  written to the local audit log when they are used.
- `acquire` is safe only because the server runs one tool call at a time. It
  needs a lock if that changes.

## Falsifiers

Retire if: lease tests fail; two exclusive holders on one surface succeed; SendInput succeeds without policy; daemon binds non-loopback.
