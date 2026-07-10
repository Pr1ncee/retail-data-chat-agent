from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

STOPWORDS = {
    "the", "a", "an", "of", "for", "in", "on", "by", "is", "are", "was", "were",
    "what", "which", "who", "how", "our", "my", "me", "show", "and", "to", "with",
    "do", "does", "did", "we", "us", "all", "per", "vs",
}


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOPWORDS}


@dataclass(frozen=True)
class Trio:
    trio_id: str
    question: str
    sql: str
    report: str
    tags: tuple[str, ...] = ()


class TrioStore:
    def __init__(self, golden_dir: str) -> None:
        self._dir = Path(golden_dir)
        self._cache: list[Trio] | None = None

    def load(self) -> list[Trio]:
        if self._cache is None:
            trios = []
            for path in sorted(self._dir.glob("*.json")):
                raw = json.loads(path.read_text(encoding="utf-8"))
                trios.append(
                    Trio(
                        trio_id=raw["trio_id"],
                        question=raw["question"],
                        sql=raw["sql"],
                        report=raw["report"],
                        tags=tuple(raw.get("tags", ())),
                    )
                )
            self._cache = trios
        return self._cache

    def retrieve(
        self, question: str, k: int = 3, floor: float = 0.08
    ) -> list[tuple[Trio, float]]:
        q = _tokens(question)
        scored: list[tuple[Trio, float]] = []
        for trio in self.load():
            t = _tokens(trio.question) | {tag.lower() for tag in trio.tags}
            union = q | t
            score = len(q & t) / len(union) if union else 0.0
            if score >= floor:
                scored.append((trio, score))
        return sorted(scored, key=lambda pair: -pair[1])[:k]
