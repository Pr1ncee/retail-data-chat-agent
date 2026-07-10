from agent.config import Settings
from agent.llm import build_llm


def test_build_llm_wraps_primary_with_fallback():
    llm = build_llm(Settings(google_api_key="offline-test-key"))
    assert llm.runnable.model.endswith("gemini-2.5-flash")
    assert len(llm.fallbacks) == 1
    assert llm.fallbacks[0].model.endswith("gemini-2.5-flash-lite")
