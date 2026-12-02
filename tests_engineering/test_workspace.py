from __future__ import annotations

from pathlib import Path

from engineering import workspace


def test_metadata_reads_branch_and_remote_ref(repo_factory) -> None:
    repo = repo_factory()
    info = workspace.metadata(repo)
    assert info["branch"] == "main"
    assert info["head"]
    assert info["upstream"] == "origin/main"
    assert info["ahead"] == 0
    assert info["behind"] == 0


def test_archive_reads_a_frozen_commit(repo_factory, tmp_path: Path) -> None:
    repo = repo_factory(files={"README.md": "# one\n"})
    first = workspace.git_text(repo, "rev-parse", "HEAD")
    (repo / "later.txt").write_text("later\n", encoding="utf-8")
    workspace.git(repo, "add", "later.txt")
    workspace.git(repo, "commit", "-m", "later")
    target = tmp_path / "snapshot"
    workspace.archive_to(repo, first, target)
    assert (target / "README.md").is_file()
    assert not (target / "later.txt").exists()
    assert workspace.file_exists_at(repo, first, "README.md")
    assert not workspace.file_exists_at(repo, first, "later.txt")


def test_github_slug_parsing() -> None:
    assert workspace.github_slug("git@github.com:ORG/repo.git") == ("ORG", "repo")
    assert workspace.github_slug("https://github.com/ORG/repo") == ("ORG", "repo")
    assert workspace.github_slug("ssh://git@github.com/ORG/repo.git") == ("ORG", "repo")
    assert workspace.github_slug("git@example.com:ORG/repo.git") is None
