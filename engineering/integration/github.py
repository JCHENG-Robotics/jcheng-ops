"""Minimal read-only GitHub REST client for integration observation.

Only ``GET`` requests are issued.  The token is read from the Owner-controlled
file used by the rest of Engineering Ops and is never written to a report or a
log.  A missing token, a rate limit or an HTTP error is surfaced as
:class:`GitHubUnavailable` so the caller can mark the affected facts
``unknown`` instead of guessing.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Iterable

from .. import workspace


class GitHubUnavailable(RuntimeError):
    """The API could not provide a trustworthy answer."""

    def __init__(self, message: str, *, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


@dataclass
class Page:
    items: list[dict[str, Any]]
    truncated: bool
    pages: int


def _next_link(header: str | None) -> str | None:
    if not header:
        return None
    for part in header.split(","):
        section = part.strip()
        if 'rel="next"' not in section:
            continue
        if section.startswith("<") and ">" in section:
            return section[1 : section.index(">")]
    return None


class GitHubClient:
    def __init__(self, token: str | None = None, *, timeout: int = 20, max_pages: int = 10) -> None:
        self.token = token
        self.timeout = timeout
        self.max_pages = max_pages
        self._cache: dict[str, Any] = {}

    @classmethod
    def from_environment(cls, **kwargs: Any) -> "GitHubClient":
        return cls(token=workspace.load_github_token(), **kwargs)

    def _request(self, path: str, params: dict[str, Any] | None = None) -> tuple[Any, str | None]:
        if not self.token:
            raise GitHubUnavailable(
                "no GitHub token at ~/.config/jcheng/github-token; cannot observe remote PR state"
            )
        query = f"?{urllib.parse.urlencode(params)}" if params else ""
        # A Link ``next`` URL is absolute; use it unchanged.
        url = path if path.startswith("http") else workspace.GITHUB_API + path + query
        request = urllib.request.Request(
            url,
            headers={
                "Authorization": f"Bearer {self.token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "jcheng-engineering-ops-ig",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                payload = json.load(response)
                return payload, response.headers.get("Link")
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return None, None
            raise GitHubUnavailable(
                f"GitHub API {path} returned HTTP {exc.code}", status=exc.code
            ) from exc
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise GitHubUnavailable(f"GitHub API {path} failed: {exc}") from exc

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        key = path + ("?" + urllib.parse.urlencode(sorted((params or {}).items())) if params else "")
        if key in self._cache:
            return self._cache[key]
        payload, _ = self._request(path, params)
        self._cache[key] = payload
        return payload

    def paginate(self, path: str, params: dict[str, Any] | None = None) -> Page:
        items: list[dict[str, Any]] = []
        page: dict[str, Any] = dict(params or {})
        page.setdefault("per_page", 100)
        next_path: str | None = path
        pages = 0
        truncated = False
        while next_path:
            if pages >= self.max_pages:
                truncated = True
                break
            payload, link = self._request(next_path, page if pages == 0 else None)
            pages += 1
            if not isinstance(payload, list):
                raise GitHubUnavailable(f"GitHub API {next_path} returned a non-list payload")
            items.extend(item for item in payload if isinstance(item, dict))
            next_path = _next_link(link)
        return Page(items=items, truncated=truncated, pages=pages)

    # Repository facts -------------------------------------------------
    def default_branch(self, repo: str) -> tuple[str | None, str | None]:
        payload = self.get(f"/repos/{repo}")
        if not isinstance(payload, dict):
            return None, None
        branch = str(payload.get("default_branch") or "") or None
        return branch, payload.get("pushed_at")

    # Pull requests ----------------------------------------------------
    def list_pulls(self, repo: str, *, state: str = "open") -> Page:
        return self.paginate(f"/repos/{repo}/pulls", {"state": state, "sort": "updated", "direction": "desc"})

    def get_pull(self, repo: str, number: int) -> dict[str, Any] | None:
        payload = self.get(f"/repos/{repo}/pulls/{number}")
        return payload if isinstance(payload, dict) else None

    def pull_files(self, repo: str, number: int) -> Page:
        return self.paginate(f"/repos/{repo}/pulls/{number}/files")

    def pull_commits(self, repo: str, number: int) -> Page:
        return self.paginate(f"/repos/{repo}/pulls/{number}/commits")

    def reviews(self, repo: str, number: int) -> Page:
        return self.paginate(f"/repos/{repo}/pulls/{number}/reviews")

    def review_comments(self, repo: str, number: int) -> Page:
        return self.paginate(f"/repos/{repo}/pulls/{number}/comments")

    def compare(self, repo: str, base: str, head: str) -> dict[str, Any] | None:
        payload = self.get(f"/repos/{repo}/compare/{base}...{head}")
        return payload if isinstance(payload, dict) else None

    # Checks -----------------------------------------------------------
    def check_runs(self, repo: str, sha: str) -> Page:
        # The check-runs endpoint returns an object, not a bare list.
        payload = self.get(f"/repos/{repo}/commits/{sha}/check-runs", {"per_page": 100})
        if not isinstance(payload, dict):
            raise GitHubUnavailable(f"GitHub API check-runs for {repo}@{sha} returned an invalid payload")
        items = [item for item in payload.get("check_runs", []) if isinstance(item, dict)]
        total = int(payload.get("total_count") or len(items))
        return Page(items=items, truncated=total > len(items), pages=1)

    def combined_status(self, repo: str, sha: str) -> dict[str, Any] | None:
        payload = self.get(f"/repos/{repo}/commits/{sha}/status")
        return payload if isinstance(payload, dict) else None

    # Branch protection ------------------------------------------------
    def branch_protection(self, repo: str, branch: str) -> dict[str, Any] | None:
        return self.get(f"/repos/{repo}/branches/{branch}/protection")


def summarize_checks(check_runs: Iterable[dict[str, Any]], status: dict[str, Any] | None) -> list[dict[str, Any]]:
    checks: list[dict[str, Any]] = []
    for run in check_runs:
        checks.append(
            {
                "name": run.get("name"),
                "status": run.get("status"),
                "conclusion": run.get("conclusion"),
                "app": (run.get("app") or {}).get("slug"),
                "sha": (run.get("head_sha") or None),
            }
        )
    if status:
        for entry in status.get("statuses", []) or []:
            state = str(entry.get("state") or "").lower()
            if state == "pending":
                check_status, conclusion = "pending", None
            elif state in ("failure", "error"):
                check_status, conclusion = "completed", "failure"
            elif state == "success":
                check_status, conclusion = "completed", "success"
            else:
                check_status, conclusion = "completed", state or None
            checks.append(
                {
                    "name": entry.get("context"),
                    "status": check_status,
                    "conclusion": conclusion,
                    "app": "commit-status",
                    "sha": None,
                }
            )
    return sorted(checks, key=lambda item: (str(item.get("name")), str(item.get("conclusion"))))


def required_checks(protection: dict[str, Any] | None) -> tuple[list[str], int | None]:
    if not isinstance(protection, dict):
        return [], None
    checks = protection.get("required_status_checks") or {}
    contexts = checks.get("contexts") or []
    reviews = protection.get("required_pull_request_reviews") or {}
    approvals = reviews.get("required_approving_review_count")
    return sorted({str(item) for item in contexts}), int(approvals) if approvals is not None else None


def review_summary(reviews: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Reduce reviews to the latest state per user.

    Only ``APPROVED`` and ``CHANGES_REQUESTED`` count; ``COMMENTED`` and
    ``PENDING`` do not.  A later review by the same user replaces an earlier
    one, matching GitHub's review-decision semantics.
    """
    latest: dict[str, dict[str, Any]] = {}
    for review in reviews:
        user = (review.get("user") or {}).get("login")
        state = str(review.get("state") or "").upper()
        submitted = review.get("submitted_at") or ""
        if not user or state not in ("APPROVED", "CHANGES_REQUESTED", "DISMISSED"):
            continue
        current = latest.get(user)
        if current is None or str(current.get("submitted_at") or "") <= str(submitted):
            latest[user] = {"state": state, "submitted_at": submitted, "user": user}
    approvals = sorted(user for user, item in latest.items() if item["state"] == "APPROVED")
    changes = sorted(user for user, item in latest.items() if item["state"] == "CHANGES_REQUESTED")
    if changes:
        decision = "changes_requested"
    elif approvals:
        decision = "approved"
    elif latest:
        decision = "review_required"
    else:
        decision = "review_required"
    latest_review_at = max((str(item["submitted_at"]) for item in latest.values()), default=None)
    return {
        "decision": decision,
        "approvals": len(approvals),
        "changes_requested": len(changes),
        "approved_by": approvals,
        "changes_requested_by": changes,
        "latest_review_at": latest_review_at,
    }
