import sys
from collections import Counter
from pathlib import Path

from app.config import settings
from app.services.chunking import chunk_text
from app.services.extract import extract_pages
from app.services.quality import reject_reason


def main(path: str) -> None:
    kept, dropped = 0, []
    for page, text in extract_pages(Path(path)):
        for piece in chunk_text(text, settings.chunk_size, settings.chunk_overlap):
            reason = reject_reason(
                piece, settings.min_chunk_chars, settings.min_alpha_ratio
            )
            if reason:
                dropped.append((page, reason, piece))
            else:
                kept += 1

    print(f"kept {kept}, dropped {len(dropped)}")
    print(dict(Counter(reason for _, reason, _ in dropped)))
    for page, reason, piece in dropped[:15]:
        print(f"- page {page} [{reason}] {piece[:70]!r}")


if __name__ == "__main__":
    main(sys.argv[1])