from __future__ import annotations

import json
import time
import uuid
from pathlib import Path


class Tracer:
    def __init__(self, traces_dir: str) -> None:
        self._dir = Path(traces_dir)
        self._dir.mkdir(parents=True, exist_ok=True)
        self.trace_id: str | None = None

    def start_turn(self, user_id: str) -> str:
        self.trace_id = uuid.uuid4().hex[:12]
        self.event("turn_start", user_id=user_id)
        return self.trace_id

    def event(self, name: str, **fields) -> None:
        record = {"ts": round(time.time(), 3), "trace_id": self.trace_id, "event": name, **fields}
        path = self._dir / f"{time.strftime('%Y%m%d')}.jsonl"
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, default=str) + "\n")
