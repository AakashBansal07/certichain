"""Input validation and sanitising."""
import datetime
import re

from .errors import ApiError, invalid_file, missing_field

_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
_HASH = re.compile(r"^(0x)?[0-9a-fA-F]{64}$")
PDF_MAGIC = b"%PDF-"


def clean_text(value, field, max_len=120):
    value = _CONTROL.sub("", (value or "")).strip()
    if not value:
        raise missing_field(field)
    if len(value) > max_len:
        raise ApiError("MISSING_FIELD", f"'{field}' must be {max_len} characters or fewer.", 400)
    return value


def clean_year(value):
    try:
        year = int(str(value).strip())
    except (TypeError, ValueError):
        raise ApiError("MISSING_FIELD", "'graduationYear' must be a number.", 400)
    latest = datetime.date.today().year + 1
    if not 1950 <= year <= latest:
        raise ApiError("MISSING_FIELD", f"'graduationYear' must be between 1950 and {latest}.", 400)
    return year


def clean_hash(value):
    if not value or not _HASH.match(value):
        raise ApiError("BAD_REQUEST", "A document hash is 64 hexadecimal characters.", 400)
    return value.lower().removeprefix("0x")


def require_file(request):
    f = request.files.get("file")
    if f is None or not f.filename:
        raise invalid_file("Attach a PDF file.")
    return f
