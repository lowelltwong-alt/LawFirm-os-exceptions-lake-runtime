#!/usr/bin/env python3
"""Fetch the pinned Semantic Substrate contract checkout for a fresh clone.

This runtime consumes contracts from a separate, public repository and refuses
to run against anything that is not a real git checkout at the commit pinned
in ``contracts.lock.json``. That is deliberate, but it used to mean a fresh
clone could not run a single test until a sibling checkout was set up by hand.

This script closes that gap without weakening the rule:

- it never copies contract files into this repository's history;
- it fetches exactly the commit named by ``contract_sha`` in the lock file;
- it verifies ``git rev-parse HEAD`` equals that SHA before reporting success;
- it writes only to the git-ignored ``.contracts/`` cache directory.

Resolution order used by :func:`ensure_contract_checkout`:

1. ``EXCEPTIONS_LAKE_CONTRACT_REPO_PATH`` when set (never overridden).
2. ``<repo>/<contract_repo>`` (the GitHub Actions checkout layout).
3. ``<repo>/../<contract_repo>`` (the sibling-checkout developer layout).
4. ``<repo>/.contracts/<contract_repo>`` fetched on demand at the pinned SHA.

Usage::

    python scripts/bootstrap_contracts.py          # print the resolved path
    python scripts/bootstrap_contracts.py --force  # always use the pinned cache
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
LOCK_PATH = REPO_ROOT / "contracts.lock.json"
CACHE_DIRNAME = ".contracts"
CONTRACT_REPO_ENV_VAR = "EXCEPTIONS_LAKE_CONTRACT_REPO_PATH"
CONTRACT_SOURCE_ENV_VAR = "CONTRACT_ONTOLOGY_REPOSITORY"
DEFAULT_CONTRACT_SOURCE = "lowelltwong-alt/LawFirm-os-semantic-substrate"
REQUIRED_MARKER = Path("registry") / "runtime-reason-codes-registry.json"


class ContractBootstrapError(RuntimeError):
    """Raised when the pinned contract checkout cannot be resolved or fetched."""


def read_contract_pin(lock_path: Path = LOCK_PATH) -> tuple[str, str]:
    """Return ``(contract_repo, contract_sha)`` from the lock file."""
    try:
        lock = json.loads(lock_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ContractBootstrapError(f"Cannot read {lock_path}: {exc}") from exc
    contract_repo = lock.get("contract_repo")
    contract_sha = lock.get("contract_sha")
    if not isinstance(contract_repo, str) or not contract_repo.strip():
        raise ContractBootstrapError(f"{lock_path} is missing contract_repo")
    if not isinstance(contract_sha, str) or len(contract_sha.strip()) != 40:
        raise ContractBootstrapError(
            f"{lock_path} contract_sha must be a full 40-character git SHA"
        )
    if Path(contract_repo).name != contract_repo or contract_repo in {".", ".."}:
        raise ContractBootstrapError(
            f"{lock_path} contract_repo must be a bare directory name"
        )
    return contract_repo.strip(), contract_sha.strip().lower()


def contract_source_url() -> str:
    """Return the clone URL for the contract repository.

    ``CONTRACT_ONTOLOGY_REPOSITORY`` is the same ``owner/name`` override the CI
    workflow uses, so forks can point at their own substrate fork.
    """
    source = os.environ.get(CONTRACT_SOURCE_ENV_VAR, "").strip()
    source = source or DEFAULT_CONTRACT_SOURCE
    if "://" in source or source.startswith("git@"):
        return source
    return f"https://github.com/{source}.git"


def _git(args: list[str], cwd: Path) -> str:
    try:
        completed = subprocess.run(
            ["git", *args],
            cwd=cwd,
            check=True,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError as exc:
        raise ContractBootstrapError("git is required but was not found") from exc
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or exc.stdout or "").strip()
        raise ContractBootstrapError(
            f"git {' '.join(args)} failed in {cwd}: {detail}"
        ) from exc
    return completed.stdout.strip()


def _is_own_git_checkout(path: Path) -> bool:
    """True when ``path`` is the top level of its own git checkout."""
    if not (path / ".git").exists():
        return False
    try:
        top_level = _git(["rev-parse", "--show-toplevel"], path)
    except ContractBootstrapError:
        return False
    return Path(top_level).resolve() == path.resolve()


def _looks_like_contract_checkout(path: Path) -> bool:
    return (
        path.is_dir()
        and (path / REQUIRED_MARKER).is_file()
        and _is_own_git_checkout(path)
    )


def checkout_head(path: Path) -> str | None:
    if not _is_own_git_checkout(path):
        return None
    try:
        return _git(["rev-parse", "HEAD"], path).lower()
    except ContractBootstrapError:
        return None


def fetch_pinned_checkout(
    target: Path, contract_sha: str, source_url: str | None = None
) -> Path:
    """Create or repair ``target`` as a checkout of exactly ``contract_sha``."""
    if checkout_head(target) == contract_sha and (target / REQUIRED_MARKER).is_file():
        return target

    source_url = source_url or contract_source_url()
    if target.exists() and not _is_own_git_checkout(target):
        if any(target.iterdir()):
            raise ContractBootstrapError(
                f"{target} exists but is not a git checkout; remove it and retry"
            )
    target.mkdir(parents=True, exist_ok=True)
    try:
        if not _is_own_git_checkout(target):
            _git(["init", "--quiet"], target)
            _git(["remote", "add", "origin", source_url], target)
        else:
            _git(["remote", "set-url", "origin", source_url], target)
        # Contract docs use deep paths; this keeps Windows checkouts working.
        _git(["config", "core.longpaths", "true"], target)
        _git(["fetch", "--quiet", "--depth", "1", "origin", contract_sha], target)
        _git(["checkout", "--quiet", "--detach", "--force", "FETCH_HEAD"], target)
    except ContractBootstrapError as exc:
        raise ContractBootstrapError(
            f"Could not fetch pinned contract commit {contract_sha} from "
            f"{source_url}. Check network access, or clone the contract "
            f"repository yourself and set {CONTRACT_REPO_ENV_VAR} to it. "
            f"Detail: {exc}"
        ) from exc

    head = checkout_head(target)
    if head != contract_sha:
        raise ContractBootstrapError(
            f"Fetched contract checkout is at {head}, expected pinned {contract_sha}"
        )
    if not (target / REQUIRED_MARKER).is_file():
        raise ContractBootstrapError(
            f"Pinned contract checkout is missing {REQUIRED_MARKER.as_posix()}"
        )
    return target


def ensure_contract_checkout(
    repo_root: Path = REPO_ROOT,
    *,
    force_pinned_cache: bool = False,
    environ: dict[str, str] | None = None,
) -> Path:
    """Return a usable contract checkout, fetching the pinned commit if needed.

    ``force_pinned_cache`` skips the sibling layouts and always returns the
    ``.contracts/`` checkout at the pinned SHA. The demo uses it because the
    runtime, unlike the test fixtures, fails closed unless the checkout HEAD
    equals the pinned SHA.
    """
    env = os.environ if environ is None else environ
    contract_repo, contract_sha = read_contract_pin(repo_root / "contracts.lock.json")

    if not force_pinned_cache:
        override = env.get(CONTRACT_REPO_ENV_VAR, "").strip()
        if override:
            resolved = Path(override).expanduser().resolve()
            if not resolved.is_dir():
                raise ContractBootstrapError(
                    f"{CONTRACT_REPO_ENV_VAR} points to a missing directory: {resolved}"
                )
            return resolved
        for candidate in (repo_root / contract_repo, repo_root.parent / contract_repo):
            if _looks_like_contract_checkout(candidate):
                return candidate.resolve()

    cache_target = repo_root / CACHE_DIRNAME / contract_repo
    return fetch_pinned_checkout(cache_target, contract_sha).resolve()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--force",
        action="store_true",
        help="ignore sibling checkouts and use the pinned .contracts/ cache",
    )
    parser.add_argument(
        "--clean",
        action="store_true",
        help="delete the .contracts/ cache before resolving",
    )
    args = parser.parse_args(argv)

    try:
        if args.clean:
            shutil.rmtree(REPO_ROOT / CACHE_DIRNAME, ignore_errors=True)
        path = ensure_contract_checkout(force_pinned_cache=args.force)
    except ContractBootstrapError as exc:
        print(f"bootstrap_contracts: FAILED: {exc}", file=sys.stderr)
        return 1
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
