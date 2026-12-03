"""Deterministic JSON/Markdown output for Integration Governance."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..reporting import write_markdown
from ..util import write_json
from .model import IntegrationRun
from .reporting import render


def write_run(out_dir: Path, command: str, run: IntegrationRun) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    payload = run.to_dict()
    extras = run.__dict__.get("_extras")
    if isinstance(extras, dict):
        payload.update(extras)
    json_path = out_dir / f"integration-{command}.json"
    markdown_path = out_dir / f"integration-{command}.md"
    write_json(json_path, payload)
    write_markdown(markdown_path, render(run, command))
    paths = {"json": json_path, "markdown": markdown_path}
    if command == "scan":
        # A scan snapshot is the replayable input for later commands and tests.
        snapshot_path = out_dir / "integration-snapshot.json"
        write_json(snapshot_path, payload)
        paths["snapshot"] = snapshot_path
    return paths


def write_close_report(out_dir: Path, run: IntegrationRun, close_states: list[dict[str, Any]]) -> Path:
    path = out_dir / "integration-close.json"
    write_json(path, {"schema_version": "integration-close.v1", "run_id": run.run_id, "states": close_states})
    markdown = ["# Integration closure", "", f"> Run `{run.run_id}`", ""]
    markdown.append("| PR | Merged | Finding remediated | Independently verified | Debt closed |")
    markdown.append("| --- | --- | --- | --- | --- |")
    for state in close_states:
        markdown.append(
            "| {pr} | {merged} | {remediated} | {verified} | {debt} |".format(
                pr=state["pr"],
                merged=state["pr_merged"],
                remediated=state["finding_remediated"],
                verified=state["independently_verified"],
                debt=state["debt_closed"],
            )
        )
    markdown.extend(
        [
            "",
            "> These four states are independent. PR merge does not close a finding, and a finding "
            "does not close technical debt without the existing debt lifecycle.",
            "",
        ]
    )
    write_markdown(out_dir / "integration-close.md", "\n".join(markdown))
    return path
