import re


def normalize(text: str) -> str:
    text = text.replace("\r\n", "\n")
    text = re.sub(r"[ \t]+", " ", text)      # collapse runs of spaces/tabs
    text = re.sub(r"\n{3,}", "\n\n", text)   # at most one blank line
    return text.strip()


def chunk_text(text: str, chunk_size: int = 800, overlap: int = 150) -> list[str]:
    """Split text into overlapping chunks, preferring to cut at natural boundaries."""
    if chunk_size <= 0 or not 0 <= overlap < chunk_size:
        raise ValueError("Need chunk_size > 0 and 0 <= overlap < chunk_size.")

    text = normalize(text)
    chunks: list[str] = []
    start, n = 0, len(text)

    while start < n:
        end = min(start + chunk_size, n)

        if end < n:
            # Look for a paragraph break, sentence end, or space in the last 20%.
            window_start = start + int(chunk_size * 0.8)
            cut = max(
                text.rfind("\n\n", window_start, end),
                text.rfind(". ", window_start, end),
                text.rfind(" ", window_start, end),
            )
            if cut != -1:
                end = cut + 1

        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)

        if end >= n:
            break
        start = max(end - overlap, start + 1)

    return chunks