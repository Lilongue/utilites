import pytest

from blib.names import (
    BOOK_EXTENSIONS,
    SEP_FOR_STAT,
    extension_of,
    get_patterns,
    is_book_file,
    patterns_for,
)


@pytest.mark.parametrize(
    ("stem", "expected"),
    [
        (
            "High_energy_PMT_2012_TPMO0007E03",
            ("High", "energy", "PMT", "2012", "TPMO0007E03"),
        ),
        ("X-Ray imaging_2008", ("X", "Ray", "imaging", "2008")),
        ("Лев Толстой. Война и мир", ("Лев", "Толстой", "Война", "и", "мир")),
        ("a--b", ("a", "b")),
        ("_-. ", ()),
        ("Book", ()),
        ("", ()),
    ],
)
def test_get_patterns(stem, expected):
    assert get_patterns(stem, SEP_FOR_STAT) == expected


def test_get_patterns_default_delimiters():
    assert get_patterns("a_b-c.d e/f") == ("a", "b", "c", "d", "e", "f")


def test_book_extensions_list():
    assert set(BOOK_EXTENSIONS) == {
        "pdf",
        "djvu",
        "doc",
        "chm",
        "docx",
        "rtf",
        "txt",
        "fb2",
        "djv",
        "epub",
    }


@pytest.mark.parametrize(
    ("filename", "expected"),
    [
        ("Book.PDF", True),
        ("book.fb2", True),
        ("notes.txt", True),
        ("cover.jpg", False),
        ("archive.zip", False),
        ("noext", False),
    ],
)
def test_is_book_file(filename, expected):
    assert is_book_file(filename) is expected


def test_extension_of_is_lowercase_without_dot():
    assert extension_of("Book.PDF") == "pdf"
    assert extension_of("noext") == ""


def test_patterns_for_splits_name():
    assert patterns_for("High_energy_PMT_2012.pdf") == [
        "High",
        "energy",
        "PMT",
        "2012",
    ]


def test_patterns_for_falls_back_to_stem():
    assert patterns_for("Book.pdf") == ["Book"]
    assert patterns_for("noext") == ["noext"]


def test_patterns_for_empty_stem():
    assert patterns_for(".pdf") == ["pdf"]
