# exceptions-lake-runtime

[![CI](https://github.com/lowelltwong-alt/LawFirm-os-exceptions-lake-runtime/actions/workflows/ci.yml/badge.svg)](https://github.com/lowelltwong-alt/LawFirm-os-exceptions-lake-runtime/actions/workflows/ci.yml)

**An evidence store for the moments an AI system gets something wrong, built so that the evidence can be trusted.**

When an AI workflow in a law firm misses a retrieval, escalates, or conflicts with an authority rule, that event is worth more than a log line. It is the raw material for the next eval, the next guardrail, and the next process change. This runtime is the place those events land. It decides what is allowed in, validates it against contracts it does not own, stores it append-only, and records every decision it makes, including the refusals.

Everything here runs on synthetic data. It is a library-first, non-production MVP with no model calls, no connectors, and no network services.

## Try it in two commands

Requires Python 3.11+ and git.

```bash
python -m pip install -e ".[dev]"
python scripts/demo.py
```

The demo pushes four synthetic events through the real admission pipeline:

```text
[2] Ingest a valid synthetic exception event
    event                  EXC-900001 (retrieval_miss)
    accepted / stored      True / True

[3] Try an event with an invented route_id
    accepted / stored      False / False
    refused by             contract validation: route.route_id: unknown route_id 'route.made_up.v9'.

[4] Try an envelope flagged as real client data
    accepted / stored      False / False
    refused by             policy gate: real_client_data_must_be_false

[5] Try an event that attempts to mutate canon directly
    accepted / stored      False / False
    refused by             contract validation: canonical_mutation_control.direct_mutation_attempted must be false.

[6] What did the lake keep?
    events stored          1
    audit records          4
```

One event is stored, three are refused, and all four decisions are in the audit log. Run the test suite the same way, with no setup:

```bash
python scripts/run_full_pytest.py
```

## How it works

```mermaid
flowchart LR
    E["Synthetic exception event"] --> P{"Policy gate<br/>deny by default"}
    P -- denied --> A[("Audit log<br/>append-only")]
    P -- allowed --> V{"Contract validation<br/>schema + route registry"}
    V -- invalid --> A
    V -- valid --> S[("Event store<br/>append-only")]
    S --> A
    S --> C["Pressure-vector candidate<br/>in memory, not canonical"]
    K["Pinned contracts<br/>separate repo, exact git SHA"] -. read-only .-> V
```

The design choices that matter:

- **Deny by default.** The policy gate runs first and only admits envelopes explicitly marked synthetic, with every real-data flag set to false. Anything else is refused before validation even starts.
- **Contracts live somewhere else.** Schemas, route IDs, and reason codes are owned by a separate repository, [LawFirm-os-semantic-substrate](https://github.com/lowelltwong-alt/LawFirm-os-semantic-substrate). This runtime reads them and never defines or edits them, so the system that records failures cannot quietly redefine what a failure is.
- **Pinned and verified.** `contracts.lock.json` names one exact contract commit and a hash of the contract surface. The loader checks both and fails closed on any drift.
- **Append-only evidence.** Events and audit records are only ever appended. Refusals are audited too, so the log shows what was kept out as well as what got in.
- **Evidence is not authority.** The furthest this runtime goes is a draft pressure-vector candidate. Changing canonical rules still requires the governed path, with a human decision at the end:

```text
exception-event -> pressure-vector -> adaptation-proposal -> promotion-decision
```

Beyond the core ingest flow, the package also includes dry-run admission of orchestrator evidence packets with hash verification (`evidence_packet_admission.py`, `validators/`), defect records that turn into eval candidates and acceptance-test steps (`generators/`, `eval_suites/`), a tripwire that proves eval minting did not modify the contract checkout (`governance/`), and a synthetic insurance-budget proof of concept (`insurance_budget_poc.py`, `examples/insurance_budget_poc/`).

## Fresh clones just work

The contracts are in another repository, and the runtime insists on a real git checkout at the pinned commit. To keep that rule without making setup painful, `scripts/bootstrap_contracts.py` fetches exactly the pinned commit into a git-ignored `.contracts/` folder the first time the demo or the tests need it, then verifies the checkout SHA. Nothing is vendored or copied into this repository's history.

If you already have a checkout, it is used instead. The resolution order is:

1. `EXCEPTIONS_LAKE_CONTRACT_REPO_PATH`, when set
2. `./LawFirm-os-semantic-substrate` (the GitHub Actions layout)
3. `../LawFirm-os-semantic-substrate` (a sibling checkout)
4. `.contracts/LawFirm-os-semantic-substrate`, fetched at the pinned SHA

CI runs both paths on every push: one job with an explicit contract checkout, and one that starts from a bare clone and runs the demo and the full suite. See `docs/LOCAL_DEV.md` for manual setup and fork overrides.

## Tests

```bash
python scripts/run_full_pytest.py                       # full suite
python scripts/run_full_pytest.py tests/test_cli.py -q  # focused run
python scripts/ci_check_contract_lock.py                # lock file shape check
```

Use the wrapper for all runs. Direct pytest invocation is blocked by `config/validation-runtime-policy.yaml` so that slow contract-fixture tests always get the configured timeout ceiling.

The suite covers contract loading and pin enforcement, surface-hash locking, policy denial, append-only storage and audit, canon non-mutation, evidence-packet admission, defect-to-eval generation, the CLI, and the fresh-clone bootstrap.

## Command line

The demo and tests find the contracts on their own. The installed `exceptions-lake` CLI takes an explicit path, in keeping with its fail-closed design:

```bash
export EXCEPTIONS_LAKE_CONTRACT_REPO_PATH="$(python scripts/bootstrap_contracts.py --force)"

exceptions-lake health
exceptions-lake ingest-synthetic examples/synthetic_exception_event.json
exceptions-lake list-events
exceptions-lake build-pressure-candidate
exceptions-lake non-synthetic-preflight examples/non_synthetic_readiness.example.json
```

The readiness example is metadata-only and dry-run-only. Replace its `contract_sha` with the currently pinned contract SHA before expecting a ready result. `python scripts/update_contract_lock.py` refreshes the pin when you intentionally adopt a new contract commit.

## Project layout

```text
src/exceptions_lake_runtime/   runtime library and CLI
scripts/                       demo, contract bootstrap, test wrapper, validators
tests/                         pytest suite
examples/                      synthetic events and proof-of-concept cases
contracts.lock.json            pinned contract commit and surface hash
docs/                          boundaries, local development, event references
```

## What this MVP is not

This repo is not:

- a production runtime
- a deployment package
- a dashboard system
- a connector implementation repo
- a source of canonical semantic truth
- a canon mutation engine

It does not include:

- real firm operational data
- real clients, matters, employees, policies, or incidents
- Litify, BillBlast, iManage, portal, AR, SharePoint, or Excel connectors
- deployment secrets or cloud configuration
- production telemetry
- FastAPI or an HTTP service surface

HTTP is intentionally out of scope for this first implementation so we can keep the MVP small, library-first, and easy to validate locally.

## Where this fits

This is one of seven repositories that together sketch an operating system for a law firm that uses AI under supervision. Each one runs on its own with synthetic data.

| Repository | What it does |
| --- | --- |
| [LawFirm-os-semantic-substrate](https://github.com/lowelltwong-alt/LawFirm-os-semantic-substrate) | The shared contracts: schemas, vocabularies, and governance rules the others pin to |
| [LawFirm-os-intake](https://github.com/lowelltwong-alt/LawFirm-os-intake) | Reads a new case package and prepares a budget proposal for human review |
| [LawFirm-os-orchestrator](https://github.com/lowelltwong-alt/LawFirm-os-orchestrator) | Runs gated AI workflows and writes an evidence packet for every run |
| [LawFirm-os-legal-knowledge-runtime](https://github.com/lowelltwong-alt/LawFirm-os-legal-knowledge-runtime) | Checks documents before indexing and assembles context bundles with provenance |
| [LawFirm-os-exceptions-lake-runtime](https://github.com/lowelltwong-alt/LawFirm-os-exceptions-lake-runtime) | Stores the moments a workflow fails or escalates, as evidence that can be trusted |
| [LawFirm-os-skills-registry](https://github.com/lowelltwong-alt/LawFirm-os-skills-registry) | Screens agent skills for security problems before they can be installed |
| [law-firm-digital-twin](https://github.com/lowelltwong-alt/law-firm-digital-twin) | Simulates a traditional firm and an AI-first firm on the same lawsuit, blind |

## Names and sibling repositories

Canonical machine name: `exceptions-lake-runtime-main`. Human label: Law Firm OS Exceptions Lake Runtime. Plane: evidence. Sibling repos: `LawFirm-os-semantic-substrate` (control plane), `LawFirm-os-orchestrator` (execution plane). For sibling-repo names and authority order across repos, see substrate `governance/CROSS_REPO_MAP.md`.

## Intake Lake Admission Review

`registry/intake-lake-admission-review-registry.json` is a candidate-only owner review docket for intake-to-budget evidence mapping and carrier rejection admission. It is validated by `scripts/validate_intake_lake_admission_review.py`.

The docket keeps all intake/carrier evidence admission future-facing and fail-closed: no SQLite migration is authorized, no email or portal connector is enabled, every future carrier rejection notice must land in a deterministic known bucket or `unknown_or_new_rejection_pattern`, appeal records require human authorization refs, and budget actuals comparisons keep proposed, compliant, approved-if-known, actual, and disallowed amounts separate.

`scripts/validate_intake_lake_admission_review_packet.py` validates the Orchestrator-produced `intake_lake_admission_review_packet.v0_1` artifact as local review evidence only. It recomputes hashes and rejects any packet that tries to authorize Lake writes, SQLite writes, raw-payload storage, real-data admission, external writes, canonical route/event assignment, or admitted records.

## Contract consumption

The loader prefers `registry/exceptions-lake-contract-export.json` when it exists in the contract repo. If it is absent, the runtime falls back to the current-main contract surfaces:

- `registry/schema-registry.json`
- `registry/exceptions-schema-registry.json`
- `registry/governed-learning-schema-registry.json`
- `registry/exception-route-registry.json`
- `schemas/exception-event.schema.json`
- `schemas/pressure-vector.schema.json`
- `schemas/adaptation-proposal.schema.json`
- `schemas/promotion-decision.schema.json`
- `schemas/source-ingestion-manifest.schema.json`
- `schemas/access-decision.schema.json`
- `governance/EXCEPTIONS_LAKE_BOUNDARY.md`
- `governance/AI_CONTROL_PLANE_BOUNDARY.md`

The runtime also reads `contracts.lock.json` when present and fail-closes if the live contract repo SHA does not match the pinned SHA. This pins the synthetic MVP to one reviewed contract version and makes contract drift explicit for local development.

The runtime intentionally does not infer a git SHA from ZIP/archive folders. Archive-mode contract locking would require a separate governed export manifest/hash policy from the control plane.

Runtime route/action labels are mapped to Law Firm canonical route authority in:

- `docs/CANONICAL_ROUTE_MAPPING.md`

## Safety posture

- deny by default
- allow synthetic/test envelopes only
- never write into the contract repo path
- never mutate canon
- never create adaptation proposals in MVP
- never create promotion decisions in MVP

Contract pinning does not create production readiness. It only makes the synthetic MVP more explicit about which reviewed contract version it is consuming.

## Governance Dependency-Map Mirror

This repo carries `.ai/control/governance-dependency-map-mirror.json` as a local mirror of the upstream governance dependency map in `LawFirm-os-semantic-substrate/registry/governance-dependency-map.json`.

If governance-facing evidence-plane files change, check the upstream governance dependency map and update the local mirror, AI work router, AI table of contents, README, validator, and tests when affected. The mirror is downstream enforcement only; it cannot override Semantic Substrate governance, mutate canon, promote runtime evidence to authority, store raw legal payloads, or authorize production automation.

See:

- `docs/RUNTIME_BOUNDARY.md`
- `docs/LOCAL_DEV.md`
- `docs/RUNTIME_HANDOFF.md`
- `docs/CANONICAL_ROUTE_MAPPING.md`
- `docs/NON_SYNTHETIC_DATA_READINESS_CHECKLIST.md`
- `docs/NEXT_CONNECTORS.md`

---

## Relationship to Law Firm OS Semantic Substrate repository

This repo should be understood as a runtime/application layer connected to the **Law Firm OS Semantic Substrate** (canonical machine name `LawFirm-os-semantic-substrate`) contract repository (for example a checkout named `LawFirm-os-semantic-substrate` on disk).

The Law Firm OS Semantic Substrate repository is the governing source of truth for:

- terminology
- governance concepts
- exception categories
- agent policy
- semantic layer design
- roadmap alignment

This repo should implement, test, or simulate those concepts without redefining them.

## AI Strategy and Context Quality Runtime Evidence

- Exception Lake records context defects, reviewer corrections, calibration evidence, drift evidence, and pressure vectors as runtime evidence only.
- It does not mutate Semantic Substrate canon.
- Legal Context Bundle outcomes and context-quality events are evidence, not authority.
- Shannon/entropy metrics must be treated as measurement evidence, not legal truth.
- Future richer context-quality event surfaces must wait for Semantic Substrate schemas and Exception Lake adoption.
