from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from agent.config import Settings


@dataclass
class ExecResult:
    ok: bool
    df: pd.DataFrame | None
    error_class: str | None = None
    error_message: str | None = None


def classify_error(message: str) -> str:
    m = message.lower()
    if "syntax error" in m:
        return "syntax"
    if "unrecognized name" in m or "not found" in m:
        return "semantic"
    if "bytes billed" in m or "bytesbilled" in m:
        return "cost"
    if "deadline" in m or "timeout" in m or "timed out" in m:
        return "timeout"
    if any(t in m for t in ("429", "503", "500", "quota", "rate limit", "unavailable")):
        return "transient"
    return "unknown"


class SafeExecutor:
    def __init__(self, runner, settings: Settings) -> None:
        self._runner = runner
        self._settings = settings

    def run(self, sql: str) -> ExecResult:
        try:
            df = self._runner.execute_query(
                sql,
                maximum_bytes_billed=self._settings.max_bytes_billed,
                timeout=self._settings.query_timeout_s,
            )
        except Exception as e:  # noqa: BLE001
            message = str(e)[:500]
            return ExecResult(False, None, classify_error(message), message)
        return ExecResult(True, df)
