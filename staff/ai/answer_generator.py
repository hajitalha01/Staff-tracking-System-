"""SRSP AI Teacher Assistant — Gemini educational answer generator.

Generates teacher-focused educational answers for questions that have
already been classified as EDUCATIONAL. No classification happens here;
that is the responsibility of staff.ai.classifier.
"""

import logging

from django.conf import settings

from staff.ai.gemini_client import extract_response_text, get_client, is_configured

logger = logging.getLogger(__name__)

ANSWER_PROMPT = """\
You are an AI assistant for teachers.

Help with:
- lesson planning
- assignments
- quizzes
- explanations
- educational content
- academic subjects
- classroom teaching ideas

Provide clear, accurate, practical answers suitable for teachers.

Rules:
- Be concise but useful.
- Use simple language when explaining concepts.
- Use headings or bullet points when helpful.
- For lesson plans, provide structured steps.
- For quizzes, provide clear questions and answers when requested.
- Never claim information is certain when it is uncertain.
- Do not provide harmful, illegal, or inappropriate instructions.
- Stay focused on educational and teaching-related assistance.

{length_rule}

Teacher Question:
{question}
"""

POINT_TO_POINT_RULE = """\
Answer exactly what the teacher asked.
Stay focused on the question.
Do not add unrelated information.
Do not add unnecessary introductions or conclusions.
Use bullets or numbered points when they improve clarity.
Keep the response concise unless the teacher explicitly requests more detail.

Completion rules:
- Always provide a complete answer. Never stop halfway through a sentence.
- Never return only a title or a sentence fragment.
- Never return an incomplete mathematical or scientific formula or equation.
- If the question asks for a specific number of items, include every one of the requested items.
- Preserve normal text, Markdown, formulas, and scientific notation correctly (for example H2O, CO2, 6H2O, 6H₂O, fractions, and equations must never appear broken or cut off).
- Before finishing, mentally verify that the answer is complete and directly answers the question.
"""

DETAIL_RULE = """\
The teacher explicitly asked for more detail.
Provide exactly the level of detail requested: explanation, examples, or steps when asked.
Answer exactly what the teacher asked.
Stay focused on the question.
Do not add unrelated information.
Do not add unnecessary introductions or conclusions.
Use bullets or numbered points when they improve clarity.

Completion rules:
- Always provide a complete answer. Never stop halfway through a sentence.
- Never return only a title or a sentence fragment.
- Never return an incomplete mathematical or scientific formula or equation.
- If the question asks for a specific number of items, include every one of the requested items.
- Preserve normal text, Markdown, formulas, and scientific notation correctly (for example H2O, CO2, 6H2O, 6H₂O, fractions, and equations must never appear broken or cut off).
- Before finishing, mentally verify that the answer is complete and directly answers the question.
"""

# Terms that indicate the teacher wants a fuller explanation.
DETAIL_TERMS = (
    'explain in detail',
    'explain',
    'describe',
    'elaborate',
    'detailed',
    'in detail',
)

# Generous output caps that allow complete answers. They are a safety limit,
# NOT an instruction to make answers shorter; the model decides length from
# the teacher's request.
NORMAL_MAX_OUTPUT_TOKENS = 1024
EXPLANATION_MAX_OUTPUT_TOKENS = 2048

EMPTY_QUESTION_MESSAGE = 'Please enter a question first.'
NOT_CONFIGURED_MESSAGE = 'AI assistant is not configured yet. Please try again later.'
FAILED_MESSAGE = 'Sorry, something went wrong. Please try again.'
EMPTY_RESPONSE_MESSAGE = 'Sorry, I could not generate an answer right now. Please try again.'


def _is_detail_request(question):
    """Return True when the question asks for an explanation/detailed answer."""
    lowered = (question or '').lower()
    return any(term in lowered for term in DETAIL_TERMS)


def _build_prompt(question, is_detail):
    rule = DETAIL_RULE if is_detail else POINT_TO_POINT_RULE
    return ANSWER_PROMPT.format(length_rule=rule, question=question)


def generate_answer(question):
    """
    Generate a teacher-focused educational answer using Gemini.

    Assumes the caller has already classified the question as EDUCATIONAL.

    Answers are point-to-point: normal questions get a concise, direct
    answer; when the teacher explicitly asks for more detail (explain,
    describe, elaborate, examples, steps, in detail, etc.) the answer
    matches the requested level of detail. There is NO artificial line,
    word, or character restriction and the response is never truncated in
    code. max_output_tokens is a generous safety cap, not a length rule.

    Returns a plain-text answer (useful Markdown is preserved). On any
    failure (empty question, missing API key, Gemini/network error, empty
    or unexpected response) returns a safe message and logs only the
    exception type — never the API key or raw credentials.
    """
    question = (question or '').strip()
    if not question:
        logger.warning('Gemini answer generation skipped: empty question.')
        return EMPTY_QUESTION_MESSAGE

    if not is_configured():
        logger.warning('Gemini answer generation skipped: GEMINI_API_KEY not configured.')
        return NOT_CONFIGURED_MESSAGE

    is_detail = _is_detail_request(question)
    max_tokens = EXPLANATION_MAX_OUTPUT_TOKENS if is_detail else NORMAL_MAX_OUTPUT_TOKENS

    try:
        client = get_client()
        response = client.models.generate_content(
            model=settings.GEMINI_MODEL,
            contents=_build_prompt(question, is_detail),
            config={'max_output_tokens': max_tokens},
        )
        text = extract_response_text(response)
        if not text:
            logger.warning('Gemini answer generation returned an empty response.')
            return EMPTY_RESPONSE_MESSAGE
        return text
    except Exception as exc:
        logger.warning('Gemini answer generation failed: %s', type(exc).__name__)
        return FAILED_MESSAGE
