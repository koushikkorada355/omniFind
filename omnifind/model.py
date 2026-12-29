"""The only LLM in this project: Meta Muse Ember 1.1.

Official Meta API (verified against GET https://api.meta.ai/v1/models,
which lists ``muse-ember-1.1`` with ``owned_by: meta``):

    POST https://api.meta.ai/v1/chat/completions
    Authorization: Bearer $MUSE_API_KEY
    {"model": "muse-ember-1.1", "messages": [...]}

There is no other model, no provider switch and no fallback. If the key
is missing the app fails fast instead of silently calling another model.

Note: ``api.muse.ai`` is NOT the Meta API host. It returns
``404 Path '/hatch/v1/chat/completions' was not found`` for every path.
The correct host is ``api.meta.ai``.
"""

import os

MODEL_ID = "muse-ember-1.1"
BASE_URL = "https://api.meta.ai/v1"


def get_model():
    """Return Muse Ember 1.1 via ADK's direct OpenAI-compatible client.

    Uses the ``openai`` SDK transport only (Meta's API is
    OpenAI-compatible); the model itself is Meta's, not OpenAI's.
    """
    api_key = os.getenv("MUSE_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("MUSE_API_KEY is required (Meta API key for muse-ember-1.1)")

    base_url = os.getenv("MUSE_BASE_URL", BASE_URL).strip().rstrip("/")
    if base_url != BASE_URL:
        raise RuntimeError(f"MUSE_BASE_URL must be {BASE_URL}, got: {base_url}")

    from google.adk.integrations.openai import OpenAILlm

    # max_tokens must be generous: Muse Ember spends tokens on reasoning
    # before visible content (verified: a trivial prompt used ~150
    # reasoning tokens). 4096 (ADK default) is safe; 8192 gives headroom.
    return OpenAILlm(
        model=MODEL_ID,
        api_key=api_key,
        base_url=base_url,
        max_tokens=8192,
    )
