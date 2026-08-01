"""SRSP AI Teacher Assistant — Gemini client.

Connection layer only. This module initializes the Gemini client, lists the
configured API credentials (GEMINI_API_KEY_1..GEMINI_API_KEY_6), and provides
a minimal connection test.

Classification, answering, and ChatHistory persistence are NOT implemented
here; they will be added in a later phase.
"""

from django.conf import settings
from google.genai import Client

CONNECTION_TEST_PROMPT = 'Reply with exactly: GEMINI_CONNECTION_OK'

# Provider statuses that indicate a temporary availability problem.
_ELIGIBLE_STATUSES = {
    'RESOURCE_EXHAUSTED',
    'UNAVAILABLE',
    'INTERNAL',
    'DEADLINE_EXCEEDED',
    'TOO_MANY_REQUESTS',
}

# Message keywords that indicate a temporary availability problem. Used only
# for classification; these are never logged or shown to the teacher.
_ELIGIBLE_MESSAGE_KEYWORDS = (
    'resource_exhausted',
    'rate limit',
    'quota exceeded',
    'too many requests',
    'timed out',
    'connection reset',
    'connection refused',
    'connection error',
    'network error',
)

# Transport/network exception class names that indicate a temporary problem.
_ELIGIBLE_TYPE_NAMES = {
    'ConnectError',
    'ConnectTimeout',
    'ReadTimeout',
    'ReadError',
    'PoolTimeout',
    'NetworkError',
    'RemoteProtocolError',
    'TransportError',
    'ProxyError',
    'Timeout',
}


def is_configured():
    """Return True when a Gemini API key is present in configuration."""
    return bool((settings.GEMINI_API_KEY or '').strip())


def get_client(api_key=None):
    """
    Return a configured Gemini client, or None when no API key is set.

    When `api_key` is provided it is used directly; otherwise the legacy
    GEMINI_API_KEY setting is used. The caller never sees the key.
    """
    key = (api_key or settings.GEMINI_API_KEY or '').strip()
    if not key:
        return None
    return Client(api_key=key)


def credential_slots():
    """
    Return the ordered list of configured Gemini credentials.

    Each item is a (slot, api_key) tuple where `slot` is a safe label:
    '0' for the legacy GEMINI_API_KEY and '1'..'6' for
    GEMINI_API_KEY_1..GEMINI_API_KEY_6. Empty/unconfigured variables are
    skipped, preserving the configured order, so every populated variable
    is detected. Keys are never printed, logged, or exposed.
    """
    slots = []
    legacy = (settings.GEMINI_API_KEY or '').strip()
    if legacy:
        slots.append(('0', legacy))
    for index in range(1, 7):
        key = (getattr(settings, 'GEMINI_API_KEY_%d' % index, '') or '').strip()
        if key:
            slots.append((str(index), key))
    return slots


def has_any_credential():
    """Return True when at least one Gemini credential is configured."""
    return bool(credential_slots())


def error_category(exc):
    """
    Return a safe, short category for an exception.

    Never includes the exception message, the API key, or raw response
    details, so it is always safe to log.
    """
    code = getattr(exc, 'code', None)
    if isinstance(code, int):
        return 'HTTP_%d' % code
    return type(exc).__name__


def is_failover_eligible(exc):
    """
    Return True only for temporary provider availability errors.

    Eligible: 429 RESOURCE_EXHAUSTED, quota/rate-limit, transient 5xx,
    and temporary network/connection/timeout failures.

    Non-eligible (never fail over): malformed prompts, invalid arguments,
    application bugs, and programming errors.
    """
    code = getattr(exc, 'code', None)
    if isinstance(code, int):
        if code == 429 or 500 <= code <= 599:
            return True

    status = getattr(exc, 'status', None)
    if status and str(status).upper() in _ELIGIBLE_STATUSES:
        return True

    if isinstance(exc, (ConnectionError, TimeoutError, OSError)):
        return True

    if type(exc).__name__ in _ELIGIBLE_TYPE_NAMES:
        return True

    message = getattr(exc, 'message', None) or str(exc)
    lowered = (message or '').lower()
    return any(keyword in lowered for keyword in _ELIGIBLE_MESSAGE_KEYWORDS)


def extract_response_text(response):
    """
    Return only the teacher-facing text from a generate_content response.

    Internal reasoning/thought parts are excluded so metadata such as
    "thought..." never reaches the teacher. Returns '' when there is no
    usable user-facing text. The API key is never part of the response.
    """
    if response is None:
        return ''
    try:
        parts = response.candidates[0].content.parts
    except Exception:
        return ''
    chunks = []
    for part in parts:
        if getattr(part, 'thought', False):
            continue
        text = getattr(part, 'text', None)
        if text:
            chunks.append(text)
    return ''.join(chunks).strip()


def test_connection():
    """
    Send a minimal prompt to Gemini to verify the connection.

    Returns a dict:
        {'ok': True, 'response': '<model text>'} on success
        {'ok': False, 'error': '<safe error message>'} on failure

    The API key is never included in the returned message.
    """
    if not is_configured():
        return {'ok': False, 'error': 'GEMINI_API_KEY is not configured.'}

    client = get_client()
    try:
        response = client.models.generate_content(
            model=settings.GEMINI_MODEL,
            contents=CONNECTION_TEST_PROMPT,
        )
        text = (response.text or '').strip()
        return {'ok': True, 'response': text}
    except Exception as exc:
        return {
            'ok': False,
            'error': 'Gemini request failed: %s' % type(exc).__name__,
        }
