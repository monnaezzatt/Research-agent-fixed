"""
utils/llm_client.py
-------------------

Gemini-based LLM client, using Google's current `google-genai` SDK
(the old `google-generativeai` package was fully deprecated by Google
in Nov 2025 and no longer receives updates or bug fixes).

AnalysisAgent and ReportGenerator call:

```
LLMClient.complete(system_prompt, user_prompt)
```

and never need to know which model is underneath.
"""

from typing import Optional

from google import genai
from google.genai import types

import config
from logger import get_logger

logger = get_logger(__name__)


class LLMClient:
    """Thin wrapper around Google Gemini (via the google-genai SDK)."""

    def __init__(self, provider: Optional[str] = None):
        if not config.GEMINI_API_KEY:
            raise EnvironmentError(
                "GEMINI_API_KEY is not set. Add it to your .env file."
            )

        self.client = genai.Client(api_key=config.GEMINI_API_KEY)
        self.model_name = config.GEMINI_MODEL

        logger.info(
            f"LLMClient initialized with Gemini model='{self.model_name}'"
        )

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        """
        Send a prompt to Gemini and return plain text.
        """
        try:
            response = self.client.models.generate_content(
                model=self.model_name,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    temperature=config.LLM_TEMPERATURE,
                    max_output_tokens=config.LLM_MAX_TOKENS,
                ),
            )

            text = (response.text or "").strip()
            if not text:
                # Some responses (e.g. safety blocks, truncation) come back
                # with no .text; surface that clearly instead of silently
                # returning an empty string that later fails JSON parsing.
                finish_reason = None
                if getattr(response, "candidates", None):
                    finish_reason = getattr(response.candidates[0], "finish_reason", None)
                logger.error(
                    f"Gemini returned no text (finish_reason={finish_reason})."
                )
            return text

        except Exception as e:
            logger.error(f"Gemini completion failed: {e}")
            raise
