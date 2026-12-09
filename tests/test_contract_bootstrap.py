"""Offline tests for the fresh-clone contract bootstrap.

These use a throwaway local git repository as the "contract repository", so
they never touch the network and never depend on the real substrate checkout.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from scripts import bootstrap_contracts as bc
from scripts import run_full_pytest

CONTRACT_REPO_NAME = "LawFirm-os-semantic-substrate"


def _git(args: list[str], cwd: Path) -> str:
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        check=True,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
    ).stdout.strip()


def _commit_all(repo: Path, message: str) -> str:
    _git(["add", "."], repo)
    _git(
        [
            "-c",
            "user.name=Synthetic Test",
            "-c",
            "user.email=synthetic-test@example.invalid",
            "commit",
            "--quiet",
            "-m",
            message,
        ],
        repo,
    )
    return _git(["rev-parse", "HEAD"], repo)


@pytest.fixture
def upstream(tmp_path: Path) -> tuple[Path, str, str]:
    """A fake contract repository with two commits: (path, old_sha, new_sha)."""
    repo = tmp_path / "upstream"
    (repo / "registry").mkdir(parents=True)
    marker = repo / bc.REQUIRED_MARKER
    marker.write_text('{"vocabularies": {}, "rev": 1}\n', encoding="utf-8")
    _git(["init", "--quiet"], repo)
    # Allow fetching an exact, non-tip commit the way GitHub does.
    _git(["config", "uploadpack.allowAnySHA1InWant", "true"], repo)
    old_sha = _commit_all(repo, "first contract surface")
    marker.write_text('{"vocabularies": {}, "rev": 2}\n', encoding="utf-8")
    new_sha = _commit_all(repo, "second contract surface")
    return repo, old_sha, new_sha


def _runtime_root(tmp_path: Path, contract_sha: str) -> Path:
    root = tmp_path / "workspace" / "runtime"
    root.mkdir(parents=True)
    (root / "contracts.lock.json").write_text(
        json.dumps(
            {
                "contract_repo": CONTRACT_REPO_NAME,
                "contract_ref_type": "git_sha",
                "contract_sha": contract_sha,
            }
        ),
        encoding="utf-8",
    )
    return root


def test_fresh_clone_fetches_exactly_the_pinned_commit(
    tmp_path: Path, upstream: tuple[Path, str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    source, old_sha, new_sha = upstream
    root = _runtime_root(tmp_path, old_sha)
    monkeypatch.setenv(bc.CONTRACT_SOURCE_ENV_VAR, source.as_uri())

    resolved = bc.ensure_contract_checkout(root, environ={})

    assert resolved == (root / bc.CACHE_DIRNAME / CONTRACT_REPO_NAME).resolve()
    # Pinned to the older commit even though the upstream tip has moved on.
    assert bc.checkout_head(resolved) == old_sha != new_sha
    assert '"rev": 1' in (resolved / bc.REQUIRED_MARKER).read_text(encoding="utf-8")


def test_bootstrap_is_idempotent_and_needs_no_network_once_cached(
    tmp_path: Path, upstream: tuple[Path, str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    source, old_sha, _ = upstream
    root = _runtime_root(tmp_path, old_sha)
    monkeypatch.setenv(bc.CONTRACT_SOURCE_ENV_VAR, source.as_uri())
    first = bc.ensure_contract_checkout(root, environ={})

    # An unreachable source proves the second call does not fetch again.
    monkeypatch.setenv(
        bc.CONTRACT_SOURCE_ENV_VAR, (tmp_path / "does-not-exist").as_uri()
    )
    second = bc.ensure_contract_checkout(root, environ={})

    assert first == second
    assert bc.checkout_head(second) == old_sha


def test_cache_follows_the_lock_when_the_pin_moves(
    tmp_path: Path, upstream: tuple[Path, str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    source, old_sha, new_sha = upstream
    root = _runtime_root(tmp_path, old_sha)
    monkeypatch.setenv(bc.CONTRACT_SOURCE_ENV_VAR, source.as_uri())
    bc.ensure_contract_checkout(root, environ={})

    lock_path = root / "contracts.lock.json"
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    lock["contract_sha"] = new_sha
    lock_path.write_text(json.dumps(lock), encoding="utf-8")
    resolved = bc.ensure_contract_checkout(root, environ={})

    assert bc.checkout_head(resolved) == new_sha


def test_explicit_env_path_always_wins_and_is_never_fetched(
    tmp_path: Path, upstream: tuple[Path, str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    source, old_sha, _ = upstream
    root = _runtime_root(tmp_path, old_sha)
    monkeypatch.setenv(
        bc.CONTRACT_SOURCE_ENV_VAR, (tmp_path / "does-not-exist").as_uri()
    )

    resolved = bc.ensure_contract_checkout(
        root, environ={bc.CONTRACT_REPO_ENV_VAR: str(source)}
    )

    assert resolved == source.resolve()
    assert not (root / bc.CACHE_DIRNAME).exists()


def test_explicit_env_path_that_is_missing_fails_closed(
    tmp_path: Path, upstream: tuple[Path, str, str]
) -> None:
    _, old_sha, _ = upstream
    root = _runtime_root(tmp_path, old_sha)

    with pytest.raises(bc.ContractBootstrapError, match="missing directory"):
        bc.ensure_contract_checkout(
            root, environ={bc.CONTRACT_REPO_ENV_VAR: str(tmp_path / "nope")}
        )
    assert not (root / bc.CACHE_DIRNAME).exists()


def test_sibling_checkout_is_preferred_over_fetching(
    tmp_path: Path, upstream: tuple[Path, str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    source, old_sha, _ = upstream
    root = _runtime_root(tmp_path, old_sha)
    sibling = root.parent / CONTRACT_REPO_NAME
    _git(["clone", "--quiet", str(source), str(sibling)], tmp_path)
    monkeypatch.setenv(
        bc.CONTRACT_SOURCE_ENV_VAR, (tmp_path / "does-not-exist").as_uri()
    )

    assert bc.ensure_contract_checkout(root, environ={}) == sibling.resolve()
    assert not (root / bc.CACHE_DIRNAME).exists()


def test_plain_directory_without_git_metadata_is_not_a_contract_checkout(
    tmp_path: Path, upstream: tuple[Path, str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    source, old_sha, _ = upstream
    root = _runtime_root(tmp_path, old_sha)
    # A ZIP-style extraction: right files, no .git. It must be ignored.
    archive = root.parent / CONTRACT_REPO_NAME
    (archive / "registry").mkdir(parents=True)
    (archive / bc.REQUIRED_MARKER).write_text("{}", encoding="utf-8")
    monkeypatch.setenv(bc.CONTRACT_SOURCE_ENV_VAR, source.as_uri())

    resolved = bc.ensure_contract_checkout(root, environ={})

    assert resolved == (root / bc.CACHE_DIRNAME / CONTRACT_REPO_NAME).resolve()


def test_unreachable_source_fails_with_actionable_message(
    tmp_path: Path, upstream: tuple[Path, str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _, old_sha, _ = upstream
    root = _runtime_root(tmp_path, old_sha)
    monkeypatch.setenv(
        bc.CONTRACT_SOURCE_ENV_VAR, (tmp_path / "does-not-exist").as_uri()
    )

    with pytest.raises(bc.ContractBootstrapError) as excinfo:
        bc.ensure_contract_checkout(root, environ={})

    assert bc.CONTRACT_REPO_ENV_VAR in str(excinfo.value)
    assert old_sha in str(excinfo.value)


@pytest.mark.parametrize(
    "lock",
    [
        {"contract_repo": CONTRACT_REPO_NAME, "contract_sha": "abc1234"},
        {"contract_repo": "../escape", "contract_sha": "a" * 40},
        {"contract_sha": "a" * 40},
    ],
)
def test_malformed_lock_is_rejected_before_any_fetch(
    tmp_path: Path, lock: dict
) -> None:
    lock_path = tmp_path / "contracts.lock.json"
    lock_path.write_text(json.dumps(lock), encoding="utf-8")

    with pytest.raises(bc.ContractBootstrapError):
        bc.read_contract_pin(lock_path)


def test_default_source_matches_ci_workflow() -> None:
    workflow = (bc.REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(
        encoding="utf-8"
    )

    assert f"CONTRACT_ONTOLOGY_REPOSITORY: {bc.DEFAULT_CONTRACT_SOURCE}" in workflow


def test_pytest_wrapper_resolves_a_contract_checkout_for_this_repo() -> None:
    resolved = run_full_pytest.resolve_contract_repo_path()

    assert (resolved / bc.REQUIRED_MARKER).is_file()
    assert (resolved / ".git").exists()


def test_cache_directory_is_git_ignored() -> None:
    ignored = (bc.REPO_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()

    assert f"{bc.CACHE_DIRNAME}/" in ignored
