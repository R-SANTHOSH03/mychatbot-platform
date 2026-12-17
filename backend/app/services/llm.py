"""Gemini answer generation (chat model). Server-side only."""

import logging
import time
from dataclasses import dataclass

from app.core.config import settings
from app.core.database import SessionLocal
from app.models import UsageRecord
from app.services.gemini import get_gemini_client

logger = logging.getLogger("mychatbot.llm")

RETRYABLE_CODES = {429, 500, 502, 503, 504}
BLOCK_FINISH_REASONS = {"SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII", "RECITATION", "IMAGE_SAFETY"}


class LLMError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code  # stored on the message as error_code


@dataclass
class LLMResult:
    text: str
    model: str
    finish_reason: str | None
    blocked: bool
    truncated: bool
    input_tokens: int
    output_tokens: int
    thinking_tokens: int
    total_tokens: int


def record_usage(*, organization_id: str, chatbot_id: str | None, usage_type: str, model: str | None,
                 input_tokens: int = 0, output_tokens: int = 0, thinking_tokens: int = 0,
                 total_tokens: int | None = None, conversation_id: str | None = None, estimated: bool = False) -> None:
    """Write one usage-ledger row (tokens only, no prices) in its own short transaction.

    Separate session on purpose: the tokens were consumed even if the caller's work later fails and rolls back.
    Never raises - losing a usage row must not break a chat reply or a document upload.
    """
    total = total_tokens if total_tokens is not None else input_tokens + output_tokens + thinking_tokens
    try:
        with SessionLocal() as db:
            db.add(UsageRecord(
                organization_id=organization_id, chatbot_id=chatbot_id, conversation_id=conversation_id,
                usage_type=usage_type, model=model, input_tokens=input_tokens, output_tokens=output_tokens,
                thinking_tokens=thinking_tokens, total_tokens=total, estimated=estimated,
            ))
            db.commit()
    except Exception:
        logger.exception("Could not record %s usage for organization %s", usage_type, organization_id)


def _value(enum_or_none) -> str | None:
    if enum_or_none is None:
        return None
    return str(getattr(enum_or_none, "value", enum_or_none))


def generate(*, system_instruction: str, contents: list[tuple[str, str]],
             temperature: float, max_output_tokens: int) -> LLMResult:
    """contents: [(role, text)] with role "user" or "model"."""
    from google.genai import errors, types

    client = get_gemini_client()
    config = types.GenerateContentConfig(
        system_instruction=system_instruction,
        temperature=temperature,
        max_output_tokens=max_output_tokens,
        candidate_count=1,
    )
    budget = settings.chat_thinking_budget
    if budget is not None:
        config.thinking_config = types.ThinkingConfig(thinking_budget=budget)
    payload = [types.Content(role=role, parts=[types.Part.from_text(text=text)]) for role, text in contents]

    response = None
    for attempt in range(2):  # one quick retry keeps chat latency acceptable
        try:
            response = client.models.generate_content(model=settings.CHAT_MODEL, contents=payload, config=config)
            break
        except errors.APIError as exc:
            if exc.code in RETRYABLE_CODES and attempt == 0:
                time.sleep(1.5)
                continue
            logger.error("Gemini API error %s: %s", exc.code, exc)
            raise LLMError("rate_limited" if exc.code == 429 else "ai_api_error")
        except Exception:
            if attempt == 0:
                time.sleep(1.5)
                continue
            logger.exception("Gemini request failed")
            raise LLMError("ai_unavailable")

    usage = response.usage_metadata
    input_tokens = (usage.prompt_token_count or 0) if usage else 0
    output_tokens = (usage.candidates_token_count or 0) if usage else 0
    thinking_tokens = (getattr(usage, "thoughts_token_count", None) or 0) if usage else 0
    total_tokens = ((usage.total_token_count or 0) if usage else 0) or input_tokens + output_tokens + thinking_tokens

    prompt_block = _value(getattr(response.prompt_feedback, "block_reason", None)) if response.prompt_feedback else None
    candidate = response.candidates[0] if response.candidates else None
    finish = _value(candidate.finish_reason) if candidate else None

    text = ""
    if candidate and candidate.content and candidate.content.parts:
        text = "".join(p.text for p in candidate.content.parts if getattr(p, "text", None) and not getattr(p, "thought", False))

    return LLMResult(
        text=text,
        model=getattr(response, "model_version", None) or settings.CHAT_MODEL,
        finish_reason=finish,
        blocked=bool(prompt_block) or finish in BLOCK_FINISH_REASONS,
        truncated=finish == "MAX_TOKENS",
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        thinking_tokens=thinking_tokens,
        total_tokens=total_tokens,
    )
