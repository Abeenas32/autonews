"""URL slugs for category names."""

import unicodedata


def slugify(name: str) -> str:
    """Lowercase, with anything that is not a letter, mark or digit turned into "-".

    Marks matter: Devanagari vowel signs are marks, and dropping them would mangle
    Nepali names. Returns "" when nothing usable is left.
    """
    normalized = unicodedata.normalize("NFC", name).lower()
    kept = (char if unicodedata.category(char)[0] in "LMN" else " " for char in normalized)
    return "-".join("".join(kept).split())
