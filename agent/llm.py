from __future__ import annotations

from langchain_google_genai import ChatGoogleGenerativeAI

from agent.config import Settings


def build_llm(settings: Settings):
    primary = ChatGoogleGenerativeAI(
        model=settings.model,
        temperature=0,
        max_retries=2,
        google_api_key=settings.google_api_key or None,
    )
    fallback = ChatGoogleGenerativeAI(
        model=settings.fallback_model,
        temperature=0,
        max_retries=2,
        google_api_key=settings.google_api_key or None,
    )
    return primary.with_fallbacks([fallback])
