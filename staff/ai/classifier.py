"""SRSP AI Teacher Assistant — Gemini question classifier.

Classifies a teacher question as EDUCATIONAL or NON_EDUCATIONAL.

Server-side only: no database writes, no API endpoint. The classifier is
independently testable from Python.
"""

import logging

from django.conf import settings

from staff.ai.gemini_client import extract_response_text, get_client, is_configured

logger = logging.getLogger(__name__)

EDUCATIONAL = 'EDUCATIONAL'
NON_EDUCATIONAL = 'NON_EDUCATIONAL'
SERVICE_UNAVAILABLE = 'SERVICE_UNAVAILABLE'
CLASSIFICATION_VALUES = (EDUCATIONAL, NON_EDUCATIONAL, SERVICE_UNAVAILABLE)

CLASSIFICATION_PROMPT = """\
You are a query classifier for a teacher educational assistant.

Classify the user question.

Return ONLY one word:
EDUCATIONAL
or
NON_EDUCATIONAL

Educational includes:
- teaching
- learning
- assignments
- quizzes
- exams
- explanations
- definitions
- academic subjects
- lesson planning
- educational content

Question:
{question}
"""


def _normalize(value):
    """Normalize Gemini output to an exact classification value, if possible."""
    if value is None:
        return None
    cleaned = value.strip()
    cleaned = cleaned.strip('"').strip("'").strip('.').strip()
    return cleaned.upper()


def classify_question(question):
    """
    Classify a teacher question using Gemini.

    Returns exactly 'EDUCATIONAL', 'NON_EDUCATIONAL', or 'SERVICE_UNAVAILABLE'.

    A Gemini/API failure is NEVER treated as a genuine NON_EDUCATIONAL
    question: empty input returns NON_EDUCATIONAL (no Gemini call needed),
    while a missing/invalid API key, quota/rate-limit, network error,
    timeout, empty response, or unexpected model output returns
    'SERVICE_UNAVAILABLE'. Only a real model classification of
    NON_EDUCATIONAL is returned as NON_EDUCATIONAL. Errors are logged with
    a safe message (never the API key or raw exception details).
    """
    question = (question or '').strip()
    if not question:
        logger.warning('Gemini classification skipped: empty question.')
        return NON_EDUCATIONAL

    if not is_configured():
        logger.warning('Gemini classification skipped: GEMINI_API_KEY not configured.')
        return SERVICE_UNAVAILABLE

    try:
        client = get_client()
        response = client.models.generate_content(
            model=settings.GEMINI_MODEL,
            contents=CLASSIFICATION_PROMPT.format(question=question),
        )
        normalized = _normalize(extract_response_text(response))
        if normalized in (EDUCATIONAL, NON_EDUCATIONAL):
            return normalized
        logger.warning(
            'Gemini classification returned an unexpected response; '
            'marking the service as unavailable.'
        )
        return SERVICE_UNAVAILABLE
    except Exception as exc:
        logger.warning('Gemini classification failed: %s', type(exc).__name__)
        return SERVICE_UNAVAILABLE
