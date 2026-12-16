"""A file's text and the encoding it is in — one rule for whoever reads the project's files: the
editor and its search (routers/fs.py), and the hands lent to an assistant (hands.py)."""

ENCODINGS = ("utf-8", "cp1252", "latin-1")
ENCODING_NAMES = {"utf-8": "UTF-8", "cp1252": "Windows-1252", "latin-1": "ISO-8859-1"}


def decode(raw: bytes) -> tuple[str | None, str]:
    """UTF-8; else, with no NUL byte (a binary file has them), Windows' Latin — what Excel and
    older Windows programs save in Portuguese — or ISO-8859-1. The line breaks as they are in the
    file. (None, "") for a binary file."""
    try:
        return raw.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        if b"\x00" in raw[:8192]:
            return None, ""
    try:
        return raw.decode("cp1252"), "cp1252"
    except UnicodeDecodeError:
        return raw.decode("latin-1"), "latin-1"


def searchable(raw: bytes) -> str | None:
    """The text a search looks in — None for a binary file, also one whose first NUL comes late
    (a PDF, a JPEG): what would be found there is noise."""
    text, encoding = decode(raw)
    return None if text is None or (encoding != "utf-8" and b"\x00" in raw) else text
