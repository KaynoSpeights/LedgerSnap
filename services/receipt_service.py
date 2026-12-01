import base64
import json
import os
from decimal import Decimal, InvalidOperation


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
        raise RuntimeError("AI receipt extraction is unavailable: configure OPENAI_API_KEY.")
    if extension == "pdf":
        raise RuntimeError("PDFs are securely stored, but AI extraction currently supports receipt images only.")
    try:
        from openai import OpenAI
        mime = "image/jpeg" if extension in ("jpg", "jpeg") else "image/" + extension
        with open(file_path, "rb") as stream:
            encoded = base64.b64encode(stream.read()).decode("ascii")
        response = OpenAI(api_key=api_key).chat.completions.create(
            model=model,
            response_format={"type": "json_object"},
            messages=[{
                "role": "user",
                "content": [
                    {"type": "text", "text": 'Extract receipt fields as JSON: supplier, date (YYYY-MM-DD), total, tax, category, items (array). Use null for unknowns; do not infer missing numbers.'},
                    {"type": "image_url", "image_url": {"url": "data:" + mime + ";base64," + encoded}},
                ],
            }],
            max_tokens=700,
        )
        data = json.loads(response.choices[0].message.content or "{}")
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
