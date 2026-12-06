import pytest

from blib.names import (
    ARCHIVE_EXTENSIONS,
    BOOK_EXTENSIONS,
    FOLDER_BOOK_MARKER,
    SEP_FOR_STAT,
    extension_of,
    get_patterns,
    has_folder_book_marker,
    is_book_file,
    is_folder_book,
    patterns_for,
    patterns_for_folder,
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
        "zip",
        "rar",
        "7z",
        "cbz",
        "cbr",
    }


def test_archive_extensions_are_part_of_book_extensions():
    assert set(ARCHIVE_EXTENSIONS) <= set(BOOK_EXTENSIONS)


@pytest.mark.parametrize(
    ("filename", "expected"),
    [
        ("Book.PDF", True),
        ("book.fb2", True),
        ("notes.txt", True),
        ("cover.jpg", False),
        ("archive.zip", True),
        ("Book.fb2.zip", True),
        ("Comic.cbz", True),
        ("Collection.rar", True),
        ("noext", False),
    ],
)
def test_is_book_file(filename, expected):
    assert is_book_file(filename) is expected


def test_extension_of_is_lowercase_without_dot():
    assert extension_of("Book.PDF") == "pdf"
    assert extension_of("noext") == ""


def test_folder_book_marker_is_not_a_book_file():
    assert is_book_file(FOLDER_BOOK_MARKER) is False


def test_has_folder_book_marker_is_case_insensitive():
    assert has_folder_book_marker([".BOOK"]) is True
    assert has_folder_book_marker(["readme.md", ".book.bak"]) is False


def test_is_folder_book(tmp_path):
    (tmp_path / ".book").write_text("", encoding="utf-8")

    assert is_folder_book(tmp_path) is True
    assert is_folder_book(tmp_path / "missing") is False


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


def test_patterns_for_archive_drops_inner_book_extension():
    assert patterns_for("Faded_Vnutrennie-demony_1.fb2.zip") == [
        "Faded",
        "Vnutrennie",
        "demony",
        "1",
    ]
    assert patterns_for("Book.zip") == ["Book"]
    assert patterns_for("Comic.cbz") == ["Comic"]


def test_patterns_for_folder_keeps_dots():
    assert patterns_for_folder("Book.DigitalGraphics") == ["Book", "DigitalGraphics"]
    assert patterns_for_folder("Простая папка") == ["Простая", "папка"]
