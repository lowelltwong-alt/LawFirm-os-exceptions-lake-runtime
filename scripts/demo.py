#!/usr/bin/env python3
"""One-command walkthrough of the Exceptions Lake runtime.

Run from a fresh clone::

    python -m pip install -e .
    python scripts/demo.py

The demo fetches the pinned contract checkout if needed, then pushes four
synthetic events through the real admission pipeline and shows what the
runtime stored, what it refused, and why. Everything is synthetic and local:
no network calls beyond the one-time contract fetch, no model calls, and all
runtime data goes to a temporary directory that is deleted afterwards.

It exits non-zero if any step behaves differently from what it claims, so CI
can run it as a smoke test.
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
EXAMPLE_EVENT = REPO_ROOT / "examples" / "synthetic_exception_event.json"
CONTRACT_REPO_ENV_VAR = "EXCEPTIONS_LAKE_CONTRACT_REPO_PATH"

for _path in (REPO_ROOT / "scripts", REPO_ROOT / "src"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))


def _heading(number: int, title: str) -> None:
    print(f"\n[{number}] {title}")


def _line(label: str, value: Any) -> None:
    print(f"    {label:<22} {value}")


def _why(result: dict[str, Any]) -> str:
    policy = result.get("policy_result") or {}
    if policy.get("allowed") is False:
        return f"policy gate: {policy.get('reason')}"
    validation = result.get("validation_result") or {}
    errors = validation.get("errors") or []
    if errors:
        return f"contract validation: {errors[-1]}"
    return "accepted"


def run_demo(keep_dir: Path | None = None) -> int:
    import bootstrap_contracts

    print("Exceptions Lake runtime demo (synthetic data only)")
    print("=" * 54)

    _heading(0, "Resolve the pinned contract checkout")
    try:
        # The runtime fails closed unless the contract checkout HEAD equals the
        # SHA in contracts.lock.json, so the demo always uses the pinned cache
        # unless the caller explicitly chose a checkout.
        if os.environ.get(CONTRACT_REPO_ENV_VAR):
            contract_root = bootstrap_contracts.ensure_contract_checkout(REPO_ROOT)
        else:
            contract_root = bootstrap_contracts.ensure_contract_checkout(
                REPO_ROOT, force_pinned_cache=True
            )
    except bootstrap_contracts.ContractBootstrapError as exc:
        print(f"    FAILED: {exc}", file=sys.stderr)
        return 2
    os.environ[CONTRACT_REPO_ENV_VAR] = str(contract_root)
    _line("contract checkout", contract_root)

    # Imported after the env var is set: the runtime loads its controlled
    # vocabulary from the contract checkout at import time and fails closed.
    from exceptions_lake_runtime import api
    from exceptions_lake_runtime.config import RuntimeConfig

    failures: list[str] = []

    def expect(condition: bool, message: str) -> None:
        if not condition:
            failures.append(message)
            print(f"    UNEXPECTED: {message}")

    with tempfile.TemporaryDirectory(prefix="exceptions-lake-demo-") as temp_dir:
        data_dir = keep_dir or Path(temp_dir) / "runtime_data"
        config = RuntimeConfig.from_env(runtime_data_dir=data_dir)
        good_event = json.loads(EXAMPLE_EVENT.read_text(encoding="utf-8"))

        _heading(1, "Health check: is the contract pin verified?")
        health = api.health(config)
        _line("runtime status", health.get("runtime_status"))
        _line("pinned contract SHA", health.get("locked_contract_sha"))
        expect(health.get("ok") is True, f"health not ok: {health.get('detail')}")

        _heading(2, "Ingest a valid synthetic exception event")
        result = api.ingest_synthetic_event(
            api.build_synthetic_envelope(good_event), config
        )
        _line("event", f"{good_event['exception_id']} ({good_event['event_class']})")
        _line("accepted / stored", f"{result['accepted']} / {result['stored']}")
        expect(result["accepted"] and result["stored"], "valid event was not stored")

        _heading(3, "Try an event with an invented route_id")
        invented = copy.deepcopy(good_event)
        invented["exception_id"] = "EXC-900002"
        invented["route"]["route_id"] = "route.made_up.v9"
        result = api.ingest_synthetic_event(
            api.build_synthetic_envelope(invented), config
        )
        _line("accepted / stored", f"{result['accepted']} / {result['stored']}")
        _line("refused by", _why(result))
        expect(not result["stored"], "invented route_id was stored")

        _heading(4, "Try an envelope flagged as real client data")
        real_data = api.build_synthetic_envelope(copy.deepcopy(good_event))
        real_data["data_flags"]["real_client_data"] = True
        result = api.ingest_synthetic_event(real_data, config)
        _line("accepted / stored", f"{result['accepted']} / {result['stored']}")
        _line("refused by", _why(result))
        expect(not result["stored"], "real-client-data envelope was stored")
        expect(
            result.get("validation_result") is None,
            "policy denial should short-circuit before contract validation",
        )

        _heading(5, "Try an event that attempts to mutate canon directly")
        mutation = copy.deepcopy(good_event)
        mutation["exception_id"] = "EXC-900003"
        mutation["canonical_mutation_control"]["direct_mutation_attempted"] = True
        result = api.ingest_synthetic_event(
            api.build_synthetic_envelope(mutation), config
        )
        _line("accepted / stored", f"{result['accepted']} / {result['stored']}")
        _line("refused by", _why(result))
        expect(not result["stored"], "direct canon mutation attempt was stored")

        _heading(6, "What did the lake keep?")
        events = api.list_events(config)
        audit_lines = [
            json.loads(line)
            for line in config.audit_log_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        _line("events stored", len(events))
        _line("audit records", len(audit_lines))
        for record in audit_lines:
            reason = record.get("details", {}).get("reason")
            print(f"      - {record['event_id']}: {record['result']} ({reason})")
        expect(len(events) == 1, f"expected 1 stored event, found {len(events)}")
        expect(
            len(audit_lines) == 4,
            f"expected 4 audit records, found {len(audit_lines)}",
        )

        _heading(7, "Build a pressure-vector candidate from stored evidence")
        candidate = api.build_pressure_candidate(config)
        vector = candidate["pressure_vector"]
        _line("candidate status", candidate["candidate_status"])
        _line("vector class", vector["vector_class"])
        _line("derived from", ", ".join(vector["derived_from_exception_ids"]))
        _line("review status", vector["review_status"])
        expect(
            vector["mutation_boundary"]["no_direct_canonical_mutation"] is True,
            "pressure candidate lost its mutation boundary",
        )

        if keep_dir is not None:
            print(f"\nRuntime data kept at {data_dir}")

    print("\n" + "=" * 54)
    if failures:
        print(f"Demo FAILED: {len(failures)} unexpected result(s).")
        return 1
    print(
        "Demo passed: 1 event stored, 3 refused, every decision audited, "
        "and nothing was written to the contract repository."
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--keep",
        metavar="DIR",
        help="write runtime data to DIR and keep it for inspection",
    )
    args = parser.parse_args(argv)
    keep_dir = Path(args.keep).expanduser().resolve() if args.keep else None
    return run_demo(keep_dir)


if __name__ == "__main__":
    raise SystemExit(main())
