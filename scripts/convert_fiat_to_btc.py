#!/usr/bin/env python3
"""
Convert dollar amounts in vectorData*.txt to approximate BTC for documentation.

Reference rates (edit for your snapshot; not live FX):
  BTC_USD — USD per 1 BTC (spot-style reference)
  CAD_USD — USD value of 1 CAD

Run from repo root: python scripts/convert_fiat_to_btc.py

Order: CAD-labelled amounts first, then remaining $ amounts as USD.
Idempotent: will not match strings that already contain ' BTC'.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VECTOR_DIRS = [ROOT / f"vectorData{n}" for n in ("One", "Two", "Three", "Four")]

# Reference snapshot — update dates/rates if you need a different story.
BTC_USD = 98_500.0  # USD per 1 BTC
CAD_USD = 0.72  # 1 CAD in USD (illustrative)


def _parse_num(s: str) -> float:
    return float(s.replace(",", ""))


def _fmt_btc(btc: float) -> str:
    if btc >= 1:
        return f"≈{btc:.4f} BTC"
    if btc >= 0.01:
        return f"≈{btc:.6f} BTC"
    return f"≈{btc:.8f} BTC"


def cad_to_btc(m: re.Match) -> str:
    n = _parse_num(m.group(2))
    usd = n * CAD_USD
    btc = usd / BTC_USD
    # Leading ~ on fiat meant “approximate”; output uses ≈ already — omit ~ to avoid ~≈
    return _fmt_btc(btc)


def usd_to_btc(m: re.Match) -> str:
    n = _parse_num(m.group(2))
    btc = n / BTC_USD
    return _fmt_btc(btc)


# Optional ~ before $ ; CAD must follow amount (whitespace) then CAD
CAD_DOLLAR = re.compile(
    r"(~)?\$([0-9][0-9,]*(?:\.[0-9]{2})?)\s*CAD\b",
    re.IGNORECASE,
)
# Remaining $123,456 — not already converted to BTC
USD_DOLLAR = re.compile(r"(~)?\$([0-9][0-9,]*(?:\.[0-9]{2})?)")


def convert_text(text: str) -> str:
    if " BTC" in text and "$" not in text:
        return text
    text = CAD_DOLLAR.sub(cad_to_btc, text)
    text = USD_DOLLAR.sub(usd_to_btc, text)
    return text


def main() -> None:
    for d in VECTOR_DIRS:
        if not d.is_dir():
            continue
        for path in sorted(d.rglob("*.txt")):
            raw = path.read_text(encoding="utf-8")
            if "$" not in raw:
                print(f"skip (no $): {path.relative_to(ROOT)}")
                continue
            new = convert_text(raw)
            if new != raw:
                path.write_text(new, encoding="utf-8")
                print(f"updated: {path.relative_to(ROOT)}")
            else:
                print(f"unchanged: {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
