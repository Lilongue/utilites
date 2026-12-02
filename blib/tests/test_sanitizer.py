from blib.sanitizer import clean_filename, clean_stem


def test_semicolon_is_forbidden():
    assert clean_stem("a;b") == "a b"


def test_semicolon_in_filename():
    assert clean_filename("Том;1.pdf") == "Том 1.pdf"


def test_comma_is_kept():
    assert clean_filename("Smith, John.fb2") == "Smith, John.fb2"


def test_emoji_is_replaced_with_space():
    assert clean_stem("Book ★ Title") == "Book Title"


def test_typographic_dash_becomes_hyphen():
    assert clean_stem("a—b") == "a-b"


def test_normal_name_is_unchanged():
    assert clean_filename("Обычное имя.pdf") == "Обычное имя.pdf"
