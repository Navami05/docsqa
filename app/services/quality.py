def reject_reason(
    text: str, min_chars: int = 80, min_alpha_ratio: float = 0.5
) -> str | None:
    """Return why a chunk should be skipped, or None if it is usable."""
    stripped = text.strip()
    if len(stripped) < min_chars:
        return "too short"

    compact = "".join(stripped.split())  # drop all whitespace
    if not compact:
        return "empty"

    letters = sum(ch.isalpha() for ch in compact)
    if letters / len(compact) < min_alpha_ratio:
        return "mostly symbols or digits"
    return None