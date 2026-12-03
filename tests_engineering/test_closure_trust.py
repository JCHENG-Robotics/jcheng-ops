from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
import yaml

from engineering.closure import verify_closure


def _fixture(tmp_path: Path, *, fingerprint="fp-1", target="abc123"):
    root = tmp_path / "root"
    root.mkdir(parents=True)
    (root / "evidence.txt").write_text("proof\n", encoding="utf-8")
    digest = "sha256:" + hashlib.sha256((root / "evidence.txt").read_bytes()).hexdigest()
    entry = {
        "repo": "repo-a",
        "target_commit": target,
        "scope": "finding scope",
        "kind": "reproduction",
        "evidence_path": "evidence.txt",
        "evidence_sha256": digest,
        "approval": {"reviewer": "qa", "review_id": "review-1", "decision": "approved"},
    }
    index = {fingerprint: entry}
    reference = {"note": "caller reference; trust comes from the index"}
    return root, index, reference, entry


def _verify(root, index, reference, fingerprint="fp-1", target="abc123"):
    return verify_closure(
        reference,
        fingerprint=fingerprint,
        repo="repo-a",
        target_commit=target,
        index=index,
        evidence_root=root,
    )[0]


def test_valid_trusted_index_verifies(tmp_path) -> None:
    root, index, reference, _ = _fixture(tmp_path)
    assert _verify(root, index, reference)


def test_caller_owned_root_and_review_cannot_become_trusted(tmp_path) -> None:
    caller_root = tmp_path / "caller"
    caller_root.mkdir()
    (caller_root / "evidence.txt").write_text("caller\n", encoding="utf-8")
    caller_review = {"reviewer": "self", "decision": "approved"}
    (caller_root / "review.json").write_text(json.dumps(caller_review), encoding="utf-8")
    reference = {
        "repo": "repo-a",
        "target_commit": "abc123",
        "scope": "finding scope",
        "kind": "reproduction",
        "evidence_path": "evidence.txt",
        "evidence_sha256": "sha256:" + hashlib.sha256((caller_root / "evidence.txt").read_bytes()).hexdigest(),
        "review_path": "review.json",
    }
    assert not _verify(caller_root, {}, reference)


def test_cross_finding_review_reuse_is_rejected(tmp_path) -> None:
    root, index, reference, _ = _fixture(tmp_path, fingerprint="fp-1")
    assert not _verify(root, index, reference, fingerprint="fp-2")


def test_evidence_change_with_caller_hash_but_stale_trusted_hash_is_rejected(tmp_path) -> None:
    root, index, reference, entry = _fixture(tmp_path)
    (root / "evidence.txt").write_text("tampered\n", encoding="utf-8")
    reference["evidence_sha256"] = "sha256:" + hashlib.sha256((root / "evidence.txt").read_bytes()).hexdigest()
    assert not _verify(root, index, reference)


def test_symlink_inside_root_is_rejected(tmp_path) -> None:
    root, index, reference, _ = _fixture(tmp_path)
    (root / "real.txt").write_text("proof\n", encoding="utf-8")
    (root / "evidence.txt").unlink()
    (root / "evidence.txt").symlink_to(root / "real.txt")
    assert not _verify(root, index, reference)


def test_intermediate_symlink_directory_is_rejected(tmp_path) -> None:
    root, index, reference, entry = _fixture(tmp_path)
    sub = root / "sub"
    sub.mkdir()
    (sub / "evidence.txt").write_text("proof\n", encoding="utf-8")
    link = root / "linkdir"
    link.symlink_to(sub)
    entry["evidence_path"] = "linkdir/evidence.txt"
    assert not _verify(root, index, reference)


def test_missing_target_commit_is_rejected(tmp_path) -> None:
    root, index, reference, entry = _fixture(tmp_path)
    entry["target_commit"] = ""
    assert not _verify(root, index, reference, target="")


def test_historical_reference_without_index_entry_is_rejected(tmp_path) -> None:
    root, _, _, _ = _fixture(tmp_path)
    old = {"kind": "reproduction", "target_commit": "abc123", "sha256": "sha256:" + "a" * 64}
    assert not _verify(root, {}, old)


@pytest.mark.parametrize(
    "approval",
    [
        {"reviewer": "", "review_id": "r", "decision": "approved"},
        {"reviewer": "qa", "review_id": "", "decision": "approved"},
        {"reviewer": "qa", "review_id": "r", "decision": "pending"},
    ],
)
def test_untrusted_approval_is_rejected(tmp_path, approval) -> None:
    root, index, reference, entry = _fixture(tmp_path)
    entry["approval"] = approval
    assert not _verify(root, index, reference)


def test_wrong_repo_scope_or_kind_is_rejected(tmp_path) -> None:
    for offset, (field, value) in enumerate(
        (("repo", "repo-b"), ("scope", ""), ("kind", "manual"))
    ):
        root, index, reference, entry = _fixture(tmp_path / str(offset))
        entry[field] = value
        assert not _verify(root, index, reference)


def test_empty_or_missing_index_degrades(tmp_path) -> None:
    from engineering.closure import load_trusted_index

    empty = tmp_path / "empty.yaml"
    empty.write_text("schema_version: 1\nentries: {}\n", encoding="utf-8")
    assert load_trusted_index(empty) == {}
    assert load_trusted_index(tmp_path / "missing.yaml") == {}


def test_invalid_or_unapproved_baseline_degrades() -> None:
    from engineering.closure import load_trusted_index

    assert load_trusted_index(commit="deadbeef") == {}


def test_local_index_edit_cannot_be_formal_baseline(tmp_path) -> None:
    from engineering.closure import load_trusted_index

    local = tmp_path / "closure_evidence.yaml"
    local.write_text(
        "schema_version: 1\nentries:\n  fp:\n    approval:\n      decision: approved\n",
        encoding="utf-8",
    )
    # A formal caller supplies only the commit; the local path is not used.
    assert load_trusted_index(commit="deadbeef") == {}


def _git_repo(tmp_path: Path, *, schema=1, symlink=False):
    import subprocess

    repo = tmp_path / "gitrepo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "qa@example.invalid"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "qa"], cwd=repo, check=True)
    root = repo / "engineering" / "technical_debt"
    evidence_dir = root / "closure_evidence"
    evidence_dir.mkdir(parents=True)
    (evidence_dir / "evidence.txt").write_text("proof\n", encoding="utf-8")
    if symlink:
        (evidence_dir / "link.txt").symlink_to("evidence.txt")
    digest = "sha256:" + hashlib.sha256((evidence_dir / "evidence.txt").read_bytes()).hexdigest()
    entry = {
        "repo": "repo-a",
        "target_commit": "abc123",
        "scope": "scope",
        "kind": "reproduction",
        "evidence_path": "link.txt" if symlink else "evidence.txt",
        "evidence_sha256": digest,
        "approval": {"reviewer": "qa", "review_id": "r1", "decision": "approved"},
    }
    (root / "closure_evidence.yaml").write_text(
        yaml.safe_dump({"schema_version": schema, "entries": {"fp-1": entry}}),
        encoding="utf-8",
    )
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-qm", "evidence"], cwd=repo, check=True)
    sha = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.strip()
    return repo, sha


def _git_verify(repo, sha, *, fingerprint="fp-1"):
    return verify_closure(
        {"reference": True},
        fingerprint=fingerprint,
        repo="repo-a",
        target_commit="abc123",
        trusted_commit=sha,
        repo_root=repo,
    )[0]


def test_git_baseline_valid_blob_verifies(tmp_path) -> None:
    repo, sha = _git_repo(tmp_path)
    assert _git_verify(repo, sha)


def test_workspace_index_edit_does_not_change_frozen_baseline(tmp_path) -> None:
    repo, sha = _git_repo(tmp_path)
    index = repo / "engineering/technical_debt/closure_evidence.yaml"
    index.write_text("schema_version: 1\nentries: {}\n", encoding="utf-8")
    assert _git_verify(repo, sha)


def test_git_symlink_object_is_rejected(tmp_path) -> None:
    repo, sha = _git_repo(tmp_path, symlink=True)
    assert not _git_verify(repo, sha)


def test_git_schema_version_must_be_supported(tmp_path) -> None:
    repo, sha = _git_repo(tmp_path, schema=2)
    assert not _git_verify(repo, sha)


def test_git_evidence_hash_tamper_is_rejected(tmp_path) -> None:
    repo, sha = _git_repo(tmp_path)
    root = repo / "engineering/technical_debt"
    entry_text = (root / "closure_evidence.yaml").read_text(encoding="utf-8")
    (root / "closure_evidence.yaml").write_text(
        entry_text.replace("sha256:", "sha256:0", 1), encoding="utf-8"
    )
    import subprocess

    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-qm", "tamper"], cwd=repo, check=True)
    new_sha = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.strip()
    assert not _git_verify(repo, new_sha)


def test_owner_trust_config_requires_full_approved_sha(tmp_path, monkeypatch) -> None:
    from engineering.trust import is_approved_baseline

    config = tmp_path / "trust.yaml"
    sha = "a" * 40
    config.write_text(
        f"schema_version: 1\napproved_baselines:\n- {sha}\n", encoding="utf-8"
    )
    assert is_approved_baseline(sha, config)
    assert not is_approved_baseline(sha[:7], config)
    assert not is_approved_baseline("b" * 40, config)
    monkeypatch.setenv("JCHENG_OPS_TRUST_CONFIG", str(config))
    assert is_approved_baseline(sha)


def test_missing_owner_trust_config_is_unapproved(tmp_path) -> None:
    from engineering.trust import is_approved_baseline

    assert not is_approved_baseline("a" * 40, tmp_path / "missing.yaml")
