from __future__ import annotations

import re

import pandas as pd

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?<![\w.])\+?\d[\d\s().-]{6,}\d(?![\w.])")


def _mask_email(match: re.Match) -> str:
    return f"{match.group(0)[0]}***@***"


def _mask_phone(match: re.Match) -> str:
    digits = re.sub(r"\D", "", match.group(0))
    return f"***-***-{digits[-4:]}"


def scrub_text(text: str) -> tuple[str, int]:
    hits = 0

    def email_sub(m: re.Match) -> str:
        nonlocal hits
        hits += 1
        return _mask_email(m)

    def phone_sub(m: re.Match) -> str:
        nonlocal hits
        hits += 1
        return _mask_phone(m)

    clean = EMAIL_RE.sub(email_sub, text)
    clean = PHONE_RE.sub(phone_sub, clean)
    return clean, hits


def mask_dataframe(
    df: pd.DataFrame, blocked_columns: set[str]
) -> tuple[pd.DataFrame, list[str]]:
    notes: list[str] = []
    out = df.copy()

    dropped = [c for c in out.columns if c.lower() in blocked_columns]
    if dropped:
        out = out.drop(columns=dropped)
        notes.append(f"dropped restricted PII column(s): {', '.join(sorted(dropped))}")

    cell_hits = 0
    for col in out.columns:
        if pd.api.types.is_object_dtype(out[col]) or pd.api.types.is_string_dtype(out[col]):
            def cell(v):
                nonlocal cell_hits
                if isinstance(v, str):
                    clean, n = scrub_text(v)
                    cell_hits += n
                    return clean
                return v

            out[col] = out[col].map(cell)
    if cell_hits:
        notes.append(f"masked {cell_hits} PII value(s) found inside result cells")

    return out, notes
