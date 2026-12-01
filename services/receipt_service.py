import json
from decimal import Decimal, InvalidOperation

from services.gemini_service import generate_text, parse_json_response

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "pdf"}


def validate_receipt(file):
    name = file.filename or ""
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError("Choose a PNG, JPG, WEBP, or PDF receipt.")
    header = file.stream.read(12)
    file.stream.seek(0)
    signatures = {
        "png": header.startswith(b"\x89PNG\r\n\x1a\n"),
        "jpg": header.startswith(b"\xff\xd8\xff"),
        "jpeg": header.startswith(b"\xff\xd8\xff"),
        "webp": header.startswith(b"RIFF") and header[8:12] == b"WEBP",
        "pdf": header.startswith(b"%PDF-"),
    }
    if not signatures[ext]:
        raise ValueError("The file contents do not match the selected receipt format.")
    return ext


def extract_receipt(file_path, extension, api_key, model):
    if not api_key:
        raise RuntimeError("AI receipt extraction is unavailable: configure GEMINI_API_KEY.")
    if extension == "pdf":
        raise RuntimeError("PDFs are securely stored, but AI extraction currently supports receipt images only.")
    try:
        from google.genai import types

        mime = "image/jpeg" if extension in ("jpg", "jpeg") else "image/" + extension
        with open(file_path, "rb") as stream:
            image_data = stream.read()
        response_text = generate_text(
            model,
            [
                'Extract receipt fields as a JSON object: supplier, date (YYYY-MM-DD), total, tax, category, '
                'items (array). Use null for unknown fields; do not infer missing numbers. Return only JSON.',
                types.Part.from_bytes(data=image_data, mime_type=mime),
            ],
            "receipt extraction",
        )
        data = parse_json_response(response_text)
        if not isinstance(data, dict):
            raise ValueError("Receipt data must be a JSON object.")
        if data.get("items") is None:
            data["items"] = []
        if not isinstance(data["items"], list):
            raise ValueError("Receipt items must be a list.")
        data["items"] = [str(item)[:160] for item in data["items"][:100]]
        for field in ("supplier", "category"):
            if data.get(field) is not None:
                data[field] = str(data[field])[:160]
        for field in ("total", "tax"):
            if data.get(field) is not None:
                value = Decimal(str(data[field]))
                if not value.is_finite() or value < 0:
                    raise ValueError("Receipt amounts must be non-negative numbers.")
                data[field] = str(value)
        if data.get("date") is not None:
            from datetime import date
            data["date"] = date.fromisoformat(str(data["date"])).isoformat()
        return data
    except RuntimeError:
        raise
    except (ValueError, InvalidOperation):
        raise RuntimeError("The AI service returned invalid receipt data. Please review and enter the details manually.")
    except Exception as exc:
        raise RuntimeError("Receipt extraction failed. Check your AI configuration and try again.") from exc
