"""Fetch a real GitHub PR's metadata and per-file diffs via the REST API.

Mirrors the SSRF/validation discipline from app.routers.ingestion.validate_github_url:
only exact https://github.com/<owner>/<repo>/pull/<number> URLs are accepted.
"""

import re
from dataclasses import dataclass, field
from typing import Optional
from urllib.parse import urlparse

import httpx
from fastapi import HTTPException

PR_URL_PATTERN = re.compile(
    r"^https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)/pull/(\d+)/?$"
)

MAX_FILES = 40
MAX_PATCH_CHARS_PER_FILE = 4000
MAX_TOTAL_PATCH_CHARS = 60000


@dataclass
class PRFile:
    filename: str
    status: str
    additions: int
    deletions: int
    patch: str


@dataclass
class PRDiff:
    owner: str
    repo: str
    number: int
    title: str
    body: str
    base_sha: str
    head_sha: str
    files: list[PRFile] = field(default_factory=list)
    truncated: bool = False


def validate_pr_url(url: str) -> tuple[str, str, int]:
    match = PR_URL_PATTERN.match(url)
    if not match:
        raise HTTPException(
            status_code=400,
            detail="URL must be a public https://github.com/<owner>/<repo>/pull/<number> URL",
        )
    parsed = urlparse(url)
    if parsed.hostname != "github.com" or parsed.username or parsed.password:
        raise HTTPException(
            status_code=400,
            detail="URL must be a public https://github.com/<owner>/<repo>/pull/<number> URL",
        )
    owner, repo, number = match.group(1), match.group(2), int(match.group(3))
    return owner, repo, number


async def fetch_pr_diff(owner: str, repo: str, number: int, token: Optional[str]) -> PRDiff:
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    async with httpx.AsyncClient(timeout=15.0) as client:
        pr_resp = await client.get(
            f"https://api.github.com/repos/{owner}/{repo}/pulls/{number}", headers=headers
        )
        if pr_resp.status_code == 404:
            raise HTTPException(status_code=404, detail="Pull request not found")
        pr_resp.raise_for_status()
        pr_data = pr_resp.json()

        files: list[PRFile] = []
        total_chars = 0
        truncated = False
        page = 1
        while len(files) < MAX_FILES:
            files_resp = await client.get(
                f"https://api.github.com/repos/{owner}/{repo}/pulls/{number}/files",
                headers=headers,
                params={"per_page": 100, "page": page},
            )
            files_resp.raise_for_status()
            batch = files_resp.json()
            if not batch:
                break
            for f in batch:
                if len(files) >= MAX_FILES:
                    truncated = True
                    break
                patch = f.get("patch", "") or ""
                if len(patch) > MAX_PATCH_CHARS_PER_FILE:
                    patch = patch[:MAX_PATCH_CHARS_PER_FILE] + "\n… (truncated)"
                    truncated = True
                if total_chars + len(patch) > MAX_TOTAL_PATCH_CHARS:
                    truncated = True
                    break
                total_chars += len(patch)
                files.append(
                    PRFile(
                        filename=f["filename"],
                        status=f["status"],
                        additions=f["additions"],
                        deletions=f["deletions"],
                        patch=patch,
                    )
                )
            if len(batch) < 100:
                break
            page += 1

    return PRDiff(
        owner=owner,
        repo=repo,
        number=number,
        title=pr_data["title"],
        body=pr_data.get("body") or "",
        base_sha=pr_data["base"]["sha"],
        head_sha=pr_data["head"]["sha"],
        files=files,
        truncated=truncated,
    )
