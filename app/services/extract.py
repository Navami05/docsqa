from pathlib import Path

from pypdf import PdfReader


def extract_pages(path: Path) -> list[tuple[int | None, str]]:
    """Return [(page_number, text), ...]. Page number is None for plain text."""
    ext = path.suffix.lower()

    if ext == ".pdf":
        reader = PdfReader(str(path))
        if reader.is_encrypted:
            raise ValueError("Encrypted PDFs are not supported.")
        return [
            (number, page.extract_text() or "")
            for number, page in enumerate(reader.pages, start=1)
        ]

    # .txt and .md
    return [(None, path.read_text(encoding="utf-8", errors="replace"))]