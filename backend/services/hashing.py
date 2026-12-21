"""Streaming SHA-256 + PDF check. The file is never loaded into memory in one piece."""
import hashlib

from utils.errors import invalid_file
from utils.validators import PDF_MAGIC

CHUNK = 64 * 1024


def hash_pdf(stream) -> tuple[str, int]:
    """Return (hex digest, size in bytes). Rewinds the stream afterwards.

    Raises INVALID_FILE unless the content starts with the %PDF- magic bytes.
    """
    stream.seek(0)
    digest = hashlib.sha256()
    size = 0
    first = True
    while True:
        chunk = stream.read(CHUNK)
        if not chunk:
            break
        if first:
            if not chunk.startswith(PDF_MAGIC):
                raise invalid_file("That file is not a PDF.")
            first = False
        digest.update(chunk)
        size += len(chunk)
    if size == 0:
        raise invalid_file("That file is empty.")
    stream.seek(0)
    return digest.hexdigest(), size
