"""Транслитерация рус↔лат для поиска."""

from blib.translit import to_cyrillic, to_latin, variants


def test_to_latin_transliterates_cyrillic():
    """to_latin переводит кириллицу в латиницу."""
    assert to_latin("книга") == "kniga"
    assert to_latin("дюна") == "dyuna"
    assert to_latin("автор") == "avtor"


def test_to_latin_drops_soft_and_hard_signs():
    """to_latin опускает ъ и ь."""
    assert to_latin("подъезд") == "podezd"
    assert to_latin("мышь") == "mysh"


def test_to_latin_folds_case():
    """to_latin приводит регистр к нижнему."""
    assert to_latin("КНИГА") == "kniga"
    assert to_latin("Kniga") == "kniga"


def test_to_latin_keeps_latin_digits_and_signs():
    """to_latin оставляет латиницу, цифры и знаки как есть."""
    assert to_latin("kniga_2.pdf") == "kniga_2.pdf"


def test_to_cyrillic_reverses_latin():
    """to_cyrillic переводит латиницу в кириллицу."""
    assert to_cyrillic("kniga") == "книга"
    assert to_cyrillic("dyuna") == "дюна"


def test_to_cyrillic_matches_longest_sequence_first():
    """Сочетания разбираются по самой длинной известной последовательности."""
    assert to_cyrillic("shch") == "щ"
    assert to_cyrillic("sh") == "ш"
    assert to_cyrillic("zh") == "ж"


def test_variants_include_both_alphabets():
    """variants возвращает исходный запрос и оба транслитерированных варианта."""
    assert variants("книга") == ("книга", "kniga")
    assert variants("kniga") == ("kniga", "книга")


def test_variants_dedup_and_casefold():
    """variants убирает повторы и приводит к нижнему регистру."""
    assert variants("Книга") == ("книга", "kniga")


def test_variants_empty_text():
    """variants пустой строки пуст."""
    assert variants("") == ()
