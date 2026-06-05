# -*- coding: utf-8 -*-
"""
LLM Provider Factory
====================
Pluggable LLM layer supporting OpenRouter (default) and Google Gemini.
Both providers return a standard LangChain BaseChatModel, so the RAG
pipeline works identically regardless of which provider is active.

Usage:
    from llm_provider import create_llm
    llm = create_llm()           # uses LLM_PROVIDER env var
    llm = create_llm("gemini")   # explicit override
"""

import os
from dotenv import load_dotenv

load_dotenv()


# ---------------------------------------------------------------------------
# OpenRouter — Free-tier model fallback chain
# ---------------------------------------------------------------------------
OPENROUTER_MODELS = [
    "google/gemma-4-31b-it:free",
    "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
    "meta-llama/llama-3.3-70b-instruct:free",
    "google/gemma-3-27b-it:free",
    "qwen/qwen-2.5-7b-instruct:free",
    "meta-llama/llama-3.1-8b-instruct:free",
    "deepseek/deepseek-r1:free",
]


def _create_openrouter_llm():
    """Create a LangChain chat model with built-in failover across free OpenRouter models."""
    from langchain_openai import ChatOpenAI

    api_key = os.environ.get("OPENROUTER_API_KEY", "")
    if not api_key:
        print("[ERROR] OPENROUTER_API_KEY not set in .env")
        return None

    candidates = []
    for model_name in OPENROUTER_MODELS:
        candidate = ChatOpenAI(
            model=model_name,
            api_key=api_key,
            base_url="https://openrouter.ai/api/v1",
            temperature=0.2,
            timeout=10.0,
            max_retries=0,
        )
        candidates.append(candidate)

    if not candidates:
        return None

    # Chain the first model with fallbacks to other models in the list
    llm = candidates[0]
    if len(candidates) > 1:
        llm = llm.with_fallbacks(candidates[1:])

    # Quick health check
    try:
        llm.invoke("Say hi")
        print("  [OK] Successfully initialized OpenRouter model fallback chain")
        return llm
    except Exception as e:
        print(f"  [ERROR] All OpenRouter fallback models failed the health check: {e}")
        return None


# ---------------------------------------------------------------------------
# Google Gemini
# ---------------------------------------------------------------------------
def _create_gemini_llm():
    """Create a Gemini LLM via langchain-google-genai."""
    from langchain_google_genai import ChatGoogleGenerativeAI

    api_key = os.environ.get("GEMINI_API_KEY", "")
    if not api_key:
        print("[ERROR] GEMINI_API_KEY not set in .env")
        return None

    try:
        llm = ChatGoogleGenerativeAI(
            model="gemini-2.0-flash",
            google_api_key=api_key,
            temperature=0.2,
        )
        # Quick health-check
        llm.invoke("Say hi")
        print("  [OK] Using Gemini model: gemini-2.0-flash")
        return llm
    except Exception as e:
        print(f"  [ERROR] Gemini init failed: {e}")
        return None


# ---------------------------------------------------------------------------
# Public factory
# ---------------------------------------------------------------------------
def create_llm(provider: str = None):
    """
    Create and return a LangChain chat model.

    Args:
        provider: "openrouter" or "gemini". If None, reads LLM_PROVIDER
                  from environment (default: "openrouter").

    Returns:
        A LangChain BaseChatModel instance, or None if all attempts fail.
    """
    if provider is None:
        provider = os.environ.get("LLM_PROVIDER", "openrouter").lower().strip()

    print(f"[LLM] Initializing provider: {provider}")

    if provider == "gemini":
        return _create_gemini_llm()
    elif provider == "openrouter":
        return _create_openrouter_llm()
    else:
        print(f"[ERROR] Unknown LLM_PROVIDER '{provider}'. Use 'openrouter' or 'gemini'.")
        return None
