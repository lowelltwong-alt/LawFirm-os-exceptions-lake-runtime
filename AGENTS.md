# AGENTS.md

<!-- BEGIN LAWFIRM_OS_BOOTSTRAP -->
Managed bootstrap for the LawFirm OS Skill-Agent Control Plane. This block adds cross-repo routing context; it must not replace the repo-specific instructions preserved below.

Before making changes in this repository, read:

1. AI_WORK_START_HERE.md
2. skill-agent-manifest.json
3. ../LawFirm-os-semantic-substrate/registry/ai-front-door-registry.json, or registry/ai-front-door-registry.json when already in Semantic Substrate
4. ../LawFirm-os-semantic-substrate/registry/skill-agent-control-plane-registry.json, or registry/skill-agent-control-plane-registry.json when already in Semantic Substrate
5. ../LawFirm-os-semantic-substrate/governance/SKILL_AGENT_CONTROL_PLANE_BOUNDARY.md, or local governance/SKILL_AGENT_CONTROL_PLANE_BOUNDARY.md in Semantic Substrate

Repo: LawFirm-os-exceptions-lake-runtime-main
Plane: evidence plane
Repo purpose: Append-only evidence, audit records, defects, retrieval traces, skill-agent events, and learning candidates.
This repo must not own: Canonical semantics, skill promotion authority, raw legal payload storage.

Preservation rule: keep the REPO_SPECIFIC_INSTRUCTIONS section intact unless a human explicitly approves removal. New bootstrap text should be merged around repo-specific doctrine, not overwrite it.
<!-- END LAWFIRM_OS_BOOTSTRAP -->

<!-- BEGIN REPO_SPECIFIC_INSTRUCTIONS -->
# AGENTS.md

## Required AI entry behavior

Before making changes in this repository, read:

1. `AI_WORK_START_HERE.md`
2. `../LawFirm-os-semantic-substrate/registry/ai-front-door-registry.json`
3. `../LawFirm-os-semantic-substrate/governance/AI_FRONT_DOOR_BOUNDARY.md`

This repository is one component of the LawFirm OS multi-repo kernel. Do not treat it as standalone.

## Boundary rule

This repository owns append-only runtime evidence, audit records, retrieval traces, defects, and lake validation surfaces only. It must not store full raw legal document payloads, define canonical schemas or route authority, or mutate Semantic Substrate meaning. Canonical contracts and the AI front door live in `LawFirm-os-semantic-substrate`.

## Required validation

Before reporting success, run `python scripts/run_full_pytest.py` in this repository (set `EXCEPTIONS_LAKE_CONTRACT_REPO_PATH` to your sibling substrate checkout when tests require it) and the AI front-door integrity gate: `python ../LawFirm-os-semantic-substrate/scripts/validate_ai_front_door.py --substrate-root ../LawFirm-os-semantic-substrate`. The pytest wrapper is required by `config/validation-runtime-policy.yaml`; direct pytest invocation is blocked so validation always gets the long ceiling.

## Canonical Names

- Substrate / control plane: `LawFirm-os-semantic-substrate`
- Orchestrator / execution plane: `LawFirm-os-orchestrator`
- Exception Lake / evidence plane: `exceptions-lake-runtime-main` (this repo)

For cross-repo authority order, read the substrate repo's `governance/CROSS_REPO_MAP.md`.

## Core Boundary

This repo is the evidence plane only. It validates and records append-only runtime/audit evidence. It consumes pinned Semantic Substrate contracts through `contracts.lock.json`.

It must not:

- define canonical schemas, route IDs, or event classes;
- mutate the Semantic Substrate;
- promote candidates to canon;
- create production connectors;
- ingest real client, matter, employee, or privileged data;
- run live Research Radar automation;
- call live models, crawlers, external APIs, or external write targets.

## Required Read Order

1. `README.md`
2. `AI_WORK_START_HERE.md`
3. `AI_TABLE_OF_CONTENTS.md`
4. `DATA_FLOW_MAP.md`
5. `ENDPOINTS_AND_COMMANDS.md`
6. `docs/RUNTIME_BOUNDARY.md`
7. `docs/CANONICAL_ROUTE_MAPPING.md`
8. `docs/LOCAL_DEV.md`
9. `RECENT_WORK.md`

## Current Contract Pin

`contracts.lock.json` points to:

- `contract_repo: LawFirm-os-semantic-substrate`
- `contract_sha: 8b0129eafcb8558b71d2d54e5f4a4dc6e922caeb`
- `generated_by: exceptions-lake-runtime-main`

Tests that load contracts need a git checkout of `LawFirm-os-semantic-substrate`. `python scripts/run_full_pytest.py` resolves one automatically: an explicit `EXCEPTIONS_LAKE_CONTRACT_REPO_PATH` wins, then a sibling checkout, then `scripts/bootstrap_contracts.py` fetches the pinned `contract_sha` into the git-ignored `.contracts/` cache.

## Data Flow Map

Use root `DATA_FLOW_MAP.md` as the evidence-plane map. It shows:

- control plane to Exception Lake contract flow;
- control plane to Orchestrator flow;
- Orchestrator to Exception Lake evidence packet flow;
- Exception Lake to human governance candidates;
- human-approved promotion back to the control plane;
- no direct runtime to canon mutation.

## Stop Immediately If

- a task asks this repo to mutate canon;
- a task asks this repo to promote candidates to canon;
- a task asks for invented `route_id` or `event_class` values;
- a task asks for real client or matter data;
- a task asks for live crawling, scheduled jobs, model calls, external APIs, or external writes;
- a task asks to bypass append-only runtime/audit record semantics.

<!-- END REPO_SPECIFIC_INSTRUCTIONS -->

## Skill-Agent Control Plane References

- skill-agent-manifest.json
- Semantic Substrate registry/skill-agent-control-plane-registry.json
- Semantic Substrate registry/skill-agent-graph-index.json
- Semantic Substrate registry/lawfirm-os-repo-registry.json
- Semantic Substrate governance/SKILL_AGENT_CONTROL_PLANE_BOUNDARY.md
- Semantic Substrate governance/SKILL_AGENT_LIFECYCLE_AND_RECURSIVE_IMPROVEMENT.md

## Validation Commands

    python scripts/run_full_pytest.py
    python ../LawFirm-os-semantic-substrate/scripts/validate_skill_agent_control_plane.py --workspace ..

## AI Strategy and Context Quality Runtime Evidence

- Exception Lake records context defects, reviewer corrections, calibration evidence, drift evidence, and pressure vectors as runtime evidence only.
- It does not mutate Semantic Substrate canon.
- Legal Context Bundle outcomes and context-quality events are evidence, not authority.
- Shannon/entropy metrics must be treated as measurement evidence, not legal truth.
- Future richer context-quality event surfaces must wait for Semantic Substrate schemas and Exception Lake adoption.

<!-- BEGIN DIGITAL_ASSET_DIRECTORY_GOVERNANCE -->
## Digital Asset Directory enrollment contract

Repo enrollment ID: `lawfirm-os-exceptions-lake-runtime`
Central DAD hub: `dad://hub/Digital-Assett-Directory` resolved by `--hub`, `DAD_HUB`, or
`~/.dad/hub.json`.
Contract: `.digital-asset/dad-integration.json`

Before material AI-assisted work, read this repo's front door and run:

```text
asset-dir agent preflight --repo . --agent <agent-id> --task "<task>"
```

`<agent-id>` is any arbitrary non-empty string; Claude, Codex, Cursor, Copilot,
human, CI, and future runtimes are optional adapters over the same DAD contract.

Read the returned `context_pack` before editing. If DAD is unavailable, local
coding may continue with a logged warning, but cross-repo writes, public
release, enrollment apply/update, protected repo work, and mail containing
sensitive payloads fail closed unless a named human bypass is recorded.

Use `.digital-asset/context-map.json` to decide which DAD assets, skills,
templates, architecture references, governance maps, or data maps are relevant.
Mail is checked daily by digest; asset, skill, template, architecture,
governance-map, data-map, and enrollment freshness checks are weekly and should
surface preflight warnings only when stale.

DAD may write broadly only during `asset-dir enroll apply` or
`asset-dir enroll update-apply` with a reviewed approval ID. Normal recurring
DAD operation writes only to `.digital-asset/mail/**`.

Mail, assets, skills, and templates are candidate evidence until reviewed
locally. This repo keeps local source authority and decides whether to adopt
any suggestion. Public-facing repos cannot receive private/internal/
restricted/unknown-origin mail without a DAD human release record.

If work is PR-ready, an actual PR is open, or a branch is intentionally left
after a work session, record branch/PR status, owner or next reviewer,
validation refs, next action, and escalation date. Send metadata-only DAD mail
for stuck, superseded, duplicate, conflict-heavy, or stale PR/branch queues when
local policy allows.

Close material work with postflight and include the preflight trace ID plus any
used, ignored, failed, or harmful DAD recommendations.
<!-- END DIGITAL_ASSET_DIRECTORY_GOVERNANCE -->
