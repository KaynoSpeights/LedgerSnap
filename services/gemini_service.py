import json
import logging
import os
import re
import time


logger = logging.getLogger(__name__)

RETRYABLE_STATUSES = {429, 502, 503, 504}
RETRY_DELAYS_SECONDS = (1, 2)


def generate_text(model, contents, feature, sensitive_values=None):
    try:
        from google import genai

        client = genai.Client()
    except Exception as exc:
        _log_failure(feature, exc, None, sensitive_values)
        raise _user_error(None) from exc

    for attempt in range(3):
        try:
            response = client.models.generate_content(model=model, contents=contents)
            text = response.text
            break
        except Exception as exc:
            status = _status_code(exc)
            _log_failure(feature, exc, status, sensitive_values)
            if status not in RETRYABLE_STATUSES:
                raise _user_error(status) from exc
            if attempt == 2:
                raise _user_error(status, retries_exhausted=True) from exc
            delay = RETRY_DELAYS_SECONDS[attempt]
            logger.info(
                "Retrying Gemini %s request after %s seconds (attempt %s of 3)",
                feature,
                delay,
                attempt + 2,
            )
            time.sleep(delay)

    if not isinstance(text, str) or not text.strip():
        logger.warning("Gemini %s request returned an empty response", feature)
        raise RuntimeError("Gemini returned an empty response. Please try again.")
    return text.strip()


def _status_code(exc):
    status = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    if status is None:
        status = getattr(getattr(exc, "response", None), "status_code", None)
    try:
        return int(status)
    except (TypeError, ValueError):
        return None


def _log_failure(feature, exc, status, sensitive_values):
    message = str(getattr(exc, "message", None) or exc)
    api_key = os.getenv("GEMINI_API_KEY")
    if api_key:
        message = message.replace(api_key, "[REDACTED]")
    for value in sensitive_values or ():
        if value:
            message = message.replace(str(value), "[REDACTED]")
    logger.warning(
        "Gemini %s request failed (%s, status=%s): %s",
        feature,
        type(exc).__name__,
        status,
        message[:1000],
    )


def _user_error(status, retries_exhausted=False):
    if status in (401, 403):
        return RuntimeError("Gemini authentication failed. Verify GEMINI_API_KEY.")
    if status in RETRYABLE_STATUSES:
        if retries_exhausted:
            if status == 429:
                return RuntimeError(
                    "Gemini is rate-limiting requests. Please wait a moment and try again; your financial records are unchanged."
                )
            return RuntimeError(
                "Gemini is temporarily unavailable after several attempts. Please try again shortly; your financial records are unchanged."
            )
        if status == 429:
            return RuntimeError(
                "Gemini rate limit reached. Try again shortly; your financial records are unchanged."
            )
    if status == 404:
        return RuntimeError(
            "The configured Gemini model was not found. Check GEMINI_MODEL."
        )
    if status in (400, 422):
        return RuntimeError(
            "Gemini rejected this request. Check GEMINI_MODEL and try a different prompt."
        )
    return RuntimeError(
        "Gemini could not complete this request. Check GEMINI_API_KEY, GEMINI_MODEL, and your network connection."
    )


def parse_json_response(text):
    candidate = text.strip()
    if candidate.startswith("```"):
        candidate = re.sub(r"^```(?:json)?\s*|\s*```$", "", candidate, flags=re.IGNORECASE)
    return json.loads(candidate)
