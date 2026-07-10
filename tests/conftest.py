from collections import deque

import pytest
from langchain_core.messages import AIMessage

from agent.config import Settings
from agent.executor import ExecResult
from agent.golden import TrioStore
from agent.reports import ReportsRepo
from agent.tracing import Tracer


class ScriptedLLM:
    def __init__(self, script: dict):
        self._script = {k: list(v) if isinstance(v, list) else [v] for k, v in script.items()}

    def invoke(self, prompt, **_kwargs):
        text = prompt if isinstance(prompt, str) else str(prompt)
        for marker, responses in self._script.items():
            if marker in text:
                content = responses.pop(0) if len(responses) > 1 else responses[0]
                return AIMessage(content=content)
        raise AssertionError(f"ScriptedLLM: no response scripted for prompt: {text[:200]}")


class FakeExecutor:
    def __init__(self, results: list[ExecResult]):
        self._results = deque(results)
        self.calls: list[str] = []

    def run(self, sql: str) -> ExecResult:
        self.calls.append(sql)
        return self._results.popleft()


@pytest.fixture
def settings():
    return Settings()


@pytest.fixture
def tracer(tmp_path):
    return Tracer(str(tmp_path / "traces"))


@pytest.fixture
def repo(tmp_path):
    return ReportsRepo(str(tmp_path / "reports.db"))


@pytest.fixture
def trio_store():
    return TrioStore("golden")
