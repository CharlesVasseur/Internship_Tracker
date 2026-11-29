"""Pure helpers for filtering opportunities by words."""

import unicodedata
from collections.abc import Sequence


def normalize_text(text: str | None) -> str:
    """Normalize text for case- and accent-insensitive matching."""
    decomposed = unicodedata.normalize("NFKD", text or "")
    unaccented = "".join(
        character
        for character in decomposed
        if not unicodedata.combining(character)
    )
    return " ".join(unaccented.casefold().split())


def parse_words(text: str | None) -> tuple[str, ...]:
    """Split comma-separated search words and preserve their first occurrence."""
    words = []
    seen = set()
    for item in normalize_text(text).split(","):
        word = normalize_text(item)
        if word and word not in seen:
            words.append(word)
            seen.add(word)
    return tuple(words)


def matches_words(
    title: str | None,
    description: str | None,
    words: Sequence[str],
) -> bool:
    """Return whether any normalized word occurs in the title or description."""
    if not words:
        return True

    normalized_title = normalize_text(title)
    normalized_description = normalize_text(description)
    return any(
        normalized_word in normalized_title
        or normalized_word in normalized_description
        for normalized_word in (normalize_text(word) for word in words)
    )


def split_by_words(
    rows: Sequence[dict],
    words: Sequence[str],
) -> tuple[list[dict], list[dict]]:
    """Partition opportunity rows by title and description word matches."""
    matching = []
    non_matching = []
    for row in rows:
        destination = (
            matching
            if matches_words(
                row["title"],
                row["description_text"],
                words,
            )
            else non_matching
        )
        destination.append(row)
    return matching, non_matching


def review_ids_to_dismiss(
    rows: Sequence[dict],
    words: Sequence[str],
) -> list[int]:
    """Return non-matching Needs review opportunity ids."""
    return [
        row["id"]
        for row in rows
        if row["state"] == "Needs review"
        and not matches_words(
            row["title"],
            row["description_text"],
            words,
        )
    ]
