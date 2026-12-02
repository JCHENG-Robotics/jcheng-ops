from __future__ import annotations

from pathlib import Path

from engineering.analyzers.docs import DocsAnalyzer
from engineering.analyzers.python_flake8 import PythonFlake8Analyzer
from engineering.analyzers.shell_bash import ShellBashAnalyzer
from engineering.analyzers.typescript_tsc import TypeScriptTscAnalyzer


def test_flake8_finds_an_unused_import(repo_factory, config) -> None:
    repo = repo_factory("repo-a", files={"pkg/a.py": "import os\n", "README.md": "# a\n"})
    result = PythonFlake8Analyzer().run(
        repo_id="repo-a", repo_root=repo, commit="abc", scan_id="s", config=config
    )
    assert result.status == "complete"
    assert any(finding.rule_id == "F401" for finding in result.findings)
    finding = next(item for item in result.findings if item.rule_id == "F401")
    assert finding.file == "pkg/a.py"
    assert finding.line == 1
    assert finding.confidence == "high"


def test_flake8_unavailable_is_not_a_pass(repo_factory, config, monkeypatch) -> None:
    repo = repo_factory("repo-a", files={"pkg/a.py": "import os\n"})
    monkeypatch.setattr(
        PythonFlake8Analyzer,
        "probe",
        lambda self: (False, None, "flake8 missing for test"),
    )
    result = PythonFlake8Analyzer().run(
        repo_id="repo-a", repo_root=repo, commit="abc", scan_id="s", config=config
    )
    assert result.status == "unavailable"
    assert result.error == "flake8 missing for test"
    assert result.findings == []


def test_python_analyzer_is_not_applicable_without_python(repo_factory, config) -> None:
    repo = repo_factory("repo-a", files={"README.md": "# a\n"})
    result = PythonFlake8Analyzer().run(
        repo_id="repo-a", repo_root=repo, commit="abc", scan_id="s", config=config
    )
    assert result.status == "not_applicable"


def test_shell_syntax_error_is_reported(repo_factory, config) -> None:
    repo = repo_factory("repo-a", files={"bad.sh": "if [ x; then\n"})
    result = ShellBashAnalyzer().run(
        repo_id="repo-a", repo_root=repo, commit="abc", scan_id="s", config=config
    )
    assert result.status == "complete"
    assert any(finding.rule_id == "SH-SYNTAX" for finding in result.findings)


def test_typescript_unavailable_without_local_tsc(repo_factory, config) -> None:
    repo = repo_factory("repo-a", files={"a.ts": "const x: number = 1;\n"})
    result = TypeScriptTscAnalyzer().run(
        repo_id="repo-a", repo_root=repo, commit="abc", scan_id="s", config=config
    )
    assert result.status == "unavailable"
    assert "tsc" in (result.error or "")


def test_docs_missing_is_a_finding(repo_factory, config) -> None:
    repo = repo_factory(
        "repo-a",
        files={
            "README.md": "# a\n",
            "VERSION": "0.1.0\n",
        },
    )
    result = DocsAnalyzer().run(
        repo_id="repo-a", repo_root=repo, commit="abc", scan_id="s", config=config
    )
    assert result.status == "complete"
    assert any(finding.rule_id == "DOC-MISSING" for finding in result.findings)


def test_docs_version_drift_is_reported(repo_factory, config) -> None:
    repo = repo_factory(
        "repo-a",
        files={
            "README.md": "# a\n\n> Version: v0.4.0\n",
            "README.zh-CN.md": "# a\n",
            "ROADMAP.md": "# r\n",
            "CHANGELOG.md": "# c\n",
            "ACCEPTANCE.md": "> Status: **pass**\n",
            "VERSION": "0.5.0\n",
        },
    )
    result = DocsAnalyzer().run(
        repo_id="repo-a", repo_root=repo, commit="abc", scan_id="s", config=config
    )
    assert any(finding.rule_id == "DOC-VERSION-DRIFT" for finding in result.findings)


def test_docs_version_declaration_requires_explicit_version_line(repo_factory, config) -> None:
    repo = repo_factory(
        "repo-a",
        files={
            "README.md": "# a\n\nRequires interfaces v0.8.0 and history v0.5.0\n"
            "> Status: Experimental v0.8.0\n",
            "README.zh-CN.md": "# a\n",
            "ROADMAP.md": "# r\n",
            "CHANGELOG.md": "# c\n",
            "ACCEPTANCE.md": "> Status: **pass**\n",
            "VERSION": "0.10.0\n",
        },
    )
    result = DocsAnalyzer().run(
        repo_id="repo-a", repo_root=repo, commit="abc", scan_id="s", config=config
    )
    assert not any(finding.rule_id == "DOC-VERSION-DRIFT" for finding in result.findings)


def test_docs_explicit_version_declaration_still_reports_drift(repo_factory, config) -> None:
    repo = repo_factory(
        "repo-a",
        files={
            "README.md": "# a\n\n**Version:** v0.4.0\n",
            "README.zh-CN.md": "# a\n",
            "ROADMAP.md": "# r\n",
            "CHANGELOG.md": "# c\n",
            "ACCEPTANCE.md": "> Status: **pass**\n",
            "VERSION": "0.10.0\n",
        },
    )
    result = DocsAnalyzer().run(
        repo_id="repo-a", repo_root=repo, commit="abc", scan_id="s", config=config
    )
    assert any(finding.rule_id == "DOC-VERSION-DRIFT" for finding in result.findings)


def test_declared_version_helper_ignores_dependency_and_history() -> None:
    from engineering.docmeta import declared_version

    assert declared_version("Requires interfaces v0.8.0\nHistory v0.5.0\n") is None
    assert declared_version("> Status: pass v0.8.0\n") is None
    assert declared_version("Version: 0.3.0\n") == "0.3.0"
    assert declared_version("**Version:** v0.10.0\n") == "0.10.0"


def test_docs_version_components_are_not_prefix_matched(repo_factory, config) -> None:
    repo = repo_factory(
        "repo-a",
        files={
            "README.md": "# a\n\n> Version: v0.1.1\n",
            "README.zh-CN.md": "# a\n",
            "ROADMAP.md": "# r\n",
            "CHANGELOG.md": "# c\n",
            "ACCEPTANCE.md": "> Status: **pass**\n",
            "VERSION": "0.1.10\n",
        },
    )
    result = DocsAnalyzer().run(
        repo_id="repo-a", repo_root=repo, commit="abc", scan_id="s", config=config
    )
    assert any(finding.rule_id == "DOC-VERSION-DRIFT" for finding in result.findings)


def test_docs_version_suffix_is_compatible_with_core(repo_factory, config) -> None:
    repo = repo_factory(
        "repo-a",
        files={
            "README.md": "# a\n\n> Version: v0.3.0\n",
            "README.zh-CN.md": "# a\n",
            "ROADMAP.md": "# r\n",
            "CHANGELOG.md": "# c\n",
            "ACCEPTANCE.md": "> Status: **pass**\n",
            "VERSION": "0.3.0-dev0\n",
        },
    )
    result = DocsAnalyzer().run(
        repo_id="repo-a", repo_root=repo, commit="abc", scan_id="s", config=config
    )
    assert not any(finding.rule_id == "DOC-VERSION-DRIFT" for finding in result.findings)


def test_docs_fenced_version_examples_are_ignored(repo_factory, config) -> None:
    repo = repo_factory(
        "repo-a",
        files={
            "README.md": "# a\n\n```\nVersion: v0.5.0\n```\n",
            "README.zh-CN.md": "# a\n",
            "ROADMAP.md": "# r\n",
            "CHANGELOG.md": "# c\n",
            "ACCEPTANCE.md": "> Status: **pass**\n",
            "VERSION": "0.10.0\n",
        },
    )
    result = DocsAnalyzer().run(
        repo_id="repo-a", repo_root=repo, commit="abc", scan_id="s", config=config
    )
    assert not any(finding.rule_id == "DOC-VERSION-DRIFT" for finding in result.findings)
