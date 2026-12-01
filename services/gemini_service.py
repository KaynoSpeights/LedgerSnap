import json
import logging
import re


logger = logging.getLogger(__name__)


def generate_text(model, contents, feature):
    try:
        from google import genai

        client = genai.Client()
        response = client.models.generate_content(model=model, contents=contents)
        text = response.text
    except Exception as exc:
        status = getattr(exc, "code", None) or getattr(exc, "status_code", None)
        logger.warning(
            "Gemini %s request failed (%s, status=%s)",
            feature,
            type(exc).__name__,
            status,
        )
        if status == 429:
            raise RuntimeError(
                "Gemini rate limit reached. Try again shortly; your financial records are unchanged."
            ) from exc
        if status in (401, 403):
            raise RuntimeError(
                "Gemini authentication failed. Verify GEMINI_API_KEY."
            ) from exc
        raise RuntimeError(
            "Gemini could not complete this request. Check GEMINI_API_KEY, GEMINI_MODEL, and your network connection."
        ) from exc

    if not isinstance(text, str) or not text.strip():
        logger.warning("Gemini %s request returned an empty response", feature)
        raise RuntimeError("Gemini returned an empty response. Please try again.")
    return text.strip()


def parse_json_response(text):
    candidate = text.strip()
    if candidate.startswith("```"):
        candidate = re.sub(r"^```(?:json)?\s*|\s*```$", "", candidate, flags=re.IGNORECASE)
    return json.loads(candidate)
