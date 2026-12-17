from __future__ import annotations

import re
import unicodedata


_APOSTROPHES = str.maketrans(
    {
        "\u2019": "'",
        "\u2018": "'",
        "\u02bc": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2013": "-",
        "\u2014": "-",
        "\u2026": "...",
        "\u00a0": " ",
    }
)

_ABBREVIATION = re.compile(
    r"(?:^|[\s(])(?:art|articles?|n|no|nos|m|mme|mlle|dr|me|cf|ex|e\.g|i\.e|etc|vs|"
    r"st|ste|societe|société|sarl|sa|tva|ttc|ht|rc|cnss|mf|rib|pts?|n°)\s*\.?$",
    re.IGNORECASE,
)

_TERMINAL = re.compile(r"[.!?;:)\]}\"']$|\|\s*$")


def normalize_whitespace(value: str) -> str:
    value = value.replace("\x00", " ").replace("\r\n", "\n").replace("\r", "\n")
    return "\n".join(
        re.sub(r"[^\S\n]+", " ", line).strip() for line in value.split("\n")
    ).strip()


def fold_text(value: str) -> str:
    """Case- and accent-insensitive form used for matching only.

    The original text is never replaced with this form when stored as evidence.
    """
    value = normalize_whitespace(value).translate(_APOSTROPHES).casefold()
    value = value.replace("œ", "oe").replace("æ", "ae")
    normalized = unicodedata.normalize("NFKD", value)
    return "".join(char for char in normalized if not unicodedata.combining(char))


def normalized_key(value: str) -> str:
    folded = fold_text(value)
    cleaned = re.sub(r"[^a-z0-9]+", " ", folded)
    return " ".join(cleaned.split())


def text_similarity_key(value: str) -> str:
    """Key used to consolidate repeated clauses while keeping accents/apostrophes."""
    normalized = normalize_whitespace(value)
    quoted = normalized.replace("'", "'")
    return normalized_key(quoted)


def has_terminal_punctuation(value: str) -> bool:
    return bool(_TERMINAL.search(value.strip()))


def split_sentences(text: str) -> list[str]:
    """Split prose into sentences while preserving exact source slices.

    French and English procurement abbreviations, requirement codes, decimal
    numbers and initials are protected from false sentence boundaries.
    """
    stripped = text.strip()
    if not stripped:
        return []
    boundaries: list[int] = []
    length = len(stripped)
    for index, char in enumerate(stripped):
        if char not in ".!?":
            continue
        end = index + 1
        while end < length and stripped[end] in "\"')]}":
            end += 1
        if end >= length or not stripped[end].isspace():
            continue
        prefix = stripped[: index + 1]
        if char == ".":
            if _ABBREVIATION.search(prefix):
                continue
            if index > 0 and stripped[index - 1].isdigit() and end < length and stripped[end].isdigit():
                continue
            # Requirement codes such as "A1." or "T2." followed by a space.
            if re.search(r"(?:^|[\s•\-*])[A-Z]\d\.$", prefix):
                continue
            # Single-letter initials or list markers such as "a." or "1."
            if re.search(r"(?:^|\s)[A-Za-z]\.$", prefix) and len(prefix) < 12:
                continue
        boundaries.append(end)
    slices: list[str] = []
    start = 0
    for boundary in boundaries:
        piece = stripped[start:boundary].strip()
        if piece:
            slices.append(piece)
        start = boundary
    tail = stripped[start:].strip()
    if tail:
        slices.append(tail)
    return slices


def extract_lot_identifiers(*values: str | None) -> set[str]:
    identifiers: set[str] = set()
    for value in values:
        if not value:
            continue
        folded = fold_text(value)
        for match in re.finditer(
            r"\blots?\s*(?:n\s*[°o]?\s*|no\.?\s*|numero\s+)?([0-9]+|[ivxlcdm]+)\b",
            folded,
        ):
            identifiers.add(match.group(1))
    return identifiers


def looks_like_blank_template(text: str) -> bool:
    folded = fold_text(text)
    if re.search(r"_{3,}|\.{5,}|\[\s*\]|\(\s*\)", text):
        if not re.search(
            r"\b(?:doit|doivent|devra|devront|must|shall|est tenu|sont tenus|"
            r"est interdit|ne doit|ne peuvent|doit etre)\b",
            folded,
        ):
            return True
    if re.search(
        r"\b(?:a completer|a remplir|modele|template|blank annex|annexe vierge)\b",
        folded,
    ) and not re.search(
        r"\b(?:doit|doivent|devra|devront|must|shall|fournir|fournira|presenter|"
        r"presentera|soumettre|soumettra|remettre|remettra)\b",
        folded,
    ):
        return True
    return False
