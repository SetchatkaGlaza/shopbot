import pytest

from app.utils import normalize_phone, plural, rub, to_kop


@pytest.mark.parametrize("raw,expected", [
    ("+7 900 123-45-67", "+7 900 123-45-67"),
    ("89001234567", "+7 900 123-45-67"),
    ("9001234567", "+7 900 123-45-67"),
    ("12345", None),
])
def test_normalize_phone(raw, expected):
    assert normalize_phone(raw) == expected


def test_rub_and_kop():
    assert rub(449000) == "4\u00a0490\u00a0₽"
    assert to_kop("4490.50") == 449050
    assert to_kop(300) == 30000


@pytest.mark.parametrize("n,word", [(1, "заказ"), (3, "заказа"), (5, "заказов"), (11, "заказов"), (21, "заказ")])
def test_plural(n, word):
    assert plural(n, "заказ", "заказа", "заказов") == word
