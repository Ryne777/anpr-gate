import pytest
from app.normalization import normalize_plate


@pytest.mark.parametrize("raw, expected", [
    ("а123вс77", "A123BC77"),
    ("А 123 ВС 77", "A123BC77"),
    ("о123ор77", "O123OP77"),
    ("a123bc77", "A123BC77"),
    ("А123ВС77!", "A123BC77"),
    ("АБВ", "AB"),
    ("", ""),
])
def test_normalize_plate(raw, expected):
    assert normalize_plate(raw) == expected
