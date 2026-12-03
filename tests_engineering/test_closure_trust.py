from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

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
