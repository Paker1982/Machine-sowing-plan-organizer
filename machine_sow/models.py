from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CheckIssue:
    issue_type: str
    count: int
    message: str
