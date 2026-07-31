"""SRSP AI Teacher Assistant — single-call Gemini assistant service.

Makes exactly ONE Gemini generate_content request per attempted credential.
Gemini itself both classifies the question (EDUCATIONAL vs NON_EDUCATIONAL)
and returns the user-facing answer as structured JSON.

Configured credentials (GEMINI_API_KEY_1..GEMINI_API_KEY_6) are tried
sequentially. Credential 1 is tried first; later credentials are tried only
when an earlier credential fails with an eligible temporary/provider error.

No classification or answer-generation helper is called; this module is the
only place in the assistant flow that talks to the Gemini API.
"""

import json
import logging

from django.conf import settings

from staff.ai.classifier import EDUCATIONAL, NON_EDUCATIONAL, SERVICE_UNAVAILABLE
from staff.ai.gemini_client import (
    credential_slots,
    error_category,
    extract_response_text,
    get_client,
    has_any_credential,
    is_failover_eligible,
)

logger = logging.getLogger(__name__)

NON_EDUCATIONAL_RESPONSE = (
    "I'm here to help with teaching, learning, lesson plans, assignments, "
    "quizzes, and educational content. Please ask me an education-related question."
)

NOT_CONFIGURED_MESSAGE = 'AI assistant is not configured yet. Please try again later.'
SERVICE_UNAVAILABLE_MESSAGE = 'AI service is temporarily unavailable. Please try again in a moment.'

# Generous safety cap for the combined classification + answer response.
# It is a safety limit, NOT an instruction to make answers shorter.
MAX_OUTPUT_TOKENS = 1024

ONE_CALL_PROMPT = r"""\
You are an AI assistant for teachers.

First determine whether the teacher's question is educational.

Educational questions include:
- teaching
- learning
- lesson planning
- assignments
- quizzes
- exams
- explanations
- definitions
- academic subjects
- classroom teaching ideas
- educational content

Non-educational questions include unrelated requests such as:
- jokes
- weather
- entertainment
- general unrelated conversation
- unrelated personal requests

If the question is educational:
- classification must be EDUCATIONAL
- provide a complete, clean, point-to-point answer
- answer exactly what the teacher asked
- do not add unrelated information
- do not use unnecessary introductions or conclusions
- if the teacher asks for a list/count, provide the requested number of items
- if the teacher asks for a definition, provide a complete definition
- if the teacher asks to explain something, provide an appropriate explanation
- preserve formulas, scientific notation, fractions, Markdown and normal text
- write mathematical and scientific formulas in plain readable Unicode/text
- do not use LaTeX delimiters such as $, $$, \(, \), \[, \]
- do not use LaTeX commands such as \frac, \text, \rightarrow, _{{}}, or ^{{}}
- use Unicode subscripts/superscripts and symbols instead, such as CO₂, H₂O, C₆H₁₂O₆, O₂, ½, ×, ≥, ≤, and →
- never return an incomplete sentence
- never return an incomplete formula
- never return only a title or fragment
- make sure the answer directly satisfies the question

If the question is non-educational:
- classification must be NON_EDUCATIONAL
- do NOT provide an answer to the unrelated question
- return exactly this safe educational-only response:

"{non_educational_response}"

Return ONLY valid JSON with exactly these two fields:

{{
  "classification": "EDUCATIONAL" or "NON_EDUCATIONAL",
  "answer": "complete user-facing answer"
}}

Do not return Markdown code fences.
Do not return additional fields.
Do not return explanations outside the JSON.

TEACHER QUESTION:
{question}
"""


def _extract_json_object(text):
    """Parse the first '{...}' region of text as JSON, or return None."""
    start = text.find('{')
    end = text.rfind('}')
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        return json.loads(text[start:end + 1])
    except (TypeError, ValueError):
        return None


def _parse_structured_response(text):
    """
    Parse and validate Gemini's structured classification + answer response.

    The model output is treated as untrusted text. Returns:
        {'classification': 'EDUCATIONAL', 'answer': '...'} or
        {'classification': 'NON_EDUCATIONAL', 'answer': '...'}
    or None when the response is malformed, has an invalid classification,
    or has a missing/empty/non-string answer.
    """
    if not text or not isinstance(text, str):
        return None

    cleaned = text.strip()
    # Defensively strip Markdown code fences if the model adds them anyway.
    if cleaned.startswith('```'):
        lines = cleaned.splitlines()
        if lines and lines[0].strip().startswith('```'):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith('```'):
            lines = lines[:-1]
        cleaned = '\n'.join(lines).strip()

    data = _extract_json_object(cleaned)
    if not isinstance(data, dict):
        return None

    classification = data.get('classification')
    answer = data.get('answer')

    if classification not in (EDUCATIONAL, NON_EDUCATIONAL):
        return None
    if not isinstance(answer, str) or not answer.strip():
        return None

    return {'classification': classification, 'answer': answer.strip()}


def _attempt_with_credential(question, slot, api_key):
    """
    Make exactly ONE structured Gemini request using the given credential.

    Returns a (should_failover, result) tuple:
      - (True, {'classification': ..., 'answer': ...}) on success.
      - (True, None) on an eligible temporary/provider error (safe to try the
        next configured credential).
      - (False, None) on a non-eligible error or malformed/unexpected output
        (application/programming issues; do NOT fail over).
    """
    try:
        client = get_client(api_key=api_key)
        response = client.models.generate_content(
            model=settings.GEMINI_MODEL,
            contents=ONE_CALL_PROMPT.format(
                non_educational_response=NON_EDUCATIONAL_RESPONSE,
                question=question,
            ),
            config={'max_output_tokens': MAX_OUTPUT_TOKENS},
        )
    except Exception as exc:
        category = error_category(exc)
        if is_failover_eligible(exc):
            logger.warning(
                'Gemini one-call assistant credential %s failed with %s; failing over.',
                slot,
                category,
            )
            return True, None
        logger.warning(
            'Gemini one-call assistant credential %s failed with non-eligible %s; not failing over.',
            slot,
            category,
        )
        return False, None

    result = _parse_structured_response(extract_response_text(response))
    if result is None:
        logger.warning(
            'Gemini one-call assistant credential %s returned malformed or '
            'unexpected output; not failing over.',
            slot,
        )
        return False, None
    return True, result


def process_with_gemini(question):
    """
    Process a teacher question using ONE Gemini request per attempted credential.

    Configured credentials (GEMINI_API_KEY_1..GEMINI_API_KEY_6) are tried in
    order. The first credential that returns a valid structured response wins
    immediately; later credentials are attempted only after an eligible
    temporary/provider failure (429 quota/rate-limit, transient 5xx, temporary
    network error). Malformed prompts, application bugs, invalid structured
    output, and other non-provider errors never trigger failover.

    Returns:
        {'classification': 'EDUCATIONAL', 'answer': '...'} or
        {'classification': 'NON_EDUCATIONAL', 'answer': '...'}
    On failure (empty question, no configured credentials, all eligible
    attempts exhausted, non-eligible error, malformed JSON, invalid
    classification, or empty answer) returns:
        {'classification': 'SERVICE_UNAVAILABLE', 'answer': '<safe message>'}
    with a safe message and a log that never includes the API key, raw
    exception details, or stack traces.
    """
    question = (question or '').strip()
    if not question:
        logger.warning('Gemini one-call assistant skipped: empty question.')
        return {'classification': SERVICE_UNAVAILABLE, 'answer': SERVICE_UNAVAILABLE_MESSAGE}

    if not has_any_credential():
        logger.warning('Gemini one-call assistant skipped: no Gemini credentials configured.')
        return {'classification': SERVICE_UNAVAILABLE, 'answer': NOT_CONFIGURED_MESSAGE}

    for slot, api_key in credential_slots():
        should_failover, result = _attempt_with_credential(question, slot, api_key)
        if result is not None:
            return result
        if not should_failover:
            break

    logger.warning(
        'Gemini one-call assistant: all configured credentials failed with '
        'eligible provider errors.'
    )
    return {'classification': SERVICE_UNAVAILABLE, 'answer': SERVICE_UNAVAILABLE_MESSAGE}
