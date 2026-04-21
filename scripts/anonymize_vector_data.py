#!/usr/bin/env python3
"""
One-shot corpus anonymization for vectorDataOne–Four:
- URLs, emails, IPv4 → placeholders
- Department / GitHub org strings → placeholders
- Author names → placeholders
- Dollar amounts → multiplied by 0.91 (9% decrease from original)

Run from repo root: python scripts/anonymize_vector_data.py
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VECTOR_DIRS = [ROOT / f"vectorData{n}" for n in ("One", "Two", "Three", "Four")]

EMAIL_RE = re.compile(
    r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"
)
URL_RE = re.compile(r"https?://[^\s\)\]>\'\"]+")
IPV4_RE = re.compile(
    r"\b(?:(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\.){3}"
    r"(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\b"
)
# $12,345 or $1234.56 — avoid matching $ in middle of words
MONEY_RE = re.compile(r"\$([0-9][0-9,]*(?:\.[0-9]{2})?)")


def scale_money(match: re.Match) -> str:
    num = float(match.group(1).replace(",", ""))
    new = num * 0.91
    if new >= 100 or abs(new - round(new)) < 0.01:
        return f"${round(new):,}"
    return f"${new:,.2f}"


def anonymize_text(text: str) -> str:
    # Order: URLs first (may contain @ / IPs), then emails, then IPv4, then money
    text = URL_RE.sub("[URL_REDACTED]", text)
    text = EMAIL_RE.sub("[EMAIL_REDACTED]", text)
    text = IPV4_RE.sub("[IPv4_REDACTED]", text)
    text = MONEY_RE.sub(scale_money, text)

    text = re.sub(r"\bNatural Resources Canada\b", "[GOVERNMENT_DEPT]", text, flags=re.IGNORECASE)
    text = re.sub(r"\bCyberSecurity\b", "[GOVERNMENT_DEPT]", text, flags=re.IGNORECASE)
    # Filenames / paths like REQUIREMENTS_CyberSecurity, CyberSecurity_OnPrem (no word boundary before _)
    text = re.sub(r"(?i)CyberSecurity", "[GOVERNMENT_DEPT]", text)
    text = re.sub(r"\bai-engineering-lab\b", "[GITHUB_ORG]", text)

    # Names (longer first)
    text = text.replace("Xiao Fan Guan", "[AUTHOR_B]")
    text = text.replace("Dang Hoang", "[AUTHOR_A]")

    return text


def main() -> None:
    for d in VECTOR_DIRS:
        if not d.is_dir():
            continue
        for path in sorted(d.rglob("*.txt")):
            raw = path.read_text(encoding="utf-8")
            new = anonymize_text(raw)
            if new != raw:
                path.write_text(new, encoding="utf-8")
                print(f"updated: {path.relative_to(ROOT)}")
            else:
                print(f"unchanged: {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
