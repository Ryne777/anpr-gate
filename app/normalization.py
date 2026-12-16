_CYRILLIC_TO_LATIN = str.maketrans({
    "А": "A",
    "В": "B",
    "Е": "E",
    "К": "K",
    "М": "M",
    "Н": "H",
    "О": "O",
    "Р": "P",
    "С": "C",
    "Т": "T",
    "У": "Y",
    "Х": "X",
})

_ALLOWED = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789")


def normalize_plate(text: str) -> str:
    upper = text.upper().translate(_CYRILLIC_TO_LATIN)
    return "".join(ch for ch in upper if ch in _ALLOWED)
