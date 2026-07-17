#!/usr/bin/env python3
"""Small, dependency-free pre-publication audit for Relay source files.

This is intentionally a guardrail rather than a replacement for secret
scanning, code review, or a vulnerability-management programme.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REQUIRED_FILES = (
    "LICENSE",
    "SECURITY.md",
    "CONTRIBUTING.md",
    ".github/workflows/ci.yml",
)
PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("private-key block", re.compile(r"-----BEGIN(?: [A-Z]+)? PRIVATE KEY-----")),
    ("OpenAI-style API key", re.compile(r"\bsk-(?!ant-)[A-Za-z0-9_-]{20,}\b")),
    ("Anthropic API key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}\b")),
    ("GitHub token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,})\b")),
    ("GitLab token", re.compile(r"\bglpat-[A-Za-z0-9_-]{20,}\b")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
)


def source_files() -> list[Path]:
    """List versionable files, including unstaged work before the first commit."""
    result = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "git ls-files failed")
    return [ROOT / line for line in result.stdout.splitlines() if line]


def main() -> int:
    findings: list[str] = []
    for required in REQUIRED_FILES:
        if not (ROOT / required).is_file():
            findings.append(f"missing required release file: {required}")

    for path in source_files():
        if not path.is_file() or path.stat().st_size > 1_000_000:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        relative = path.relative_to(ROOT)
        user_home_marker = "/" + "Users" + "/"
        if user_home_marker in text:
            findings.append(f"machine-specific /Users path: {relative}")
        for label, pattern in PATTERNS:
            if pattern.search(text):
                findings.append(f"possible {label}: {relative}")

    if findings:
        print("Release audit failed:", file=sys.stderr)
        for finding in findings:
            print(f"- {finding}", file=sys.stderr)
        return 1
    print("Release audit passed: no required-file, machine-path, or obvious-secret finding.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
