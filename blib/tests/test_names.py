import pytest

from blib.names import (
    ARCHIVE_EXTENSIONS,
    BOOK_EXTENSIONS,
    FOLDER_BOOK_MARKER,
    SEP_FOR_STAT,
    SERIES_MARKER,
    extension_of,
    get_patterns,
    has_folder_book_marker,
    has_series_marker,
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
    """Имя разбивается на паттерны по разделителям, пустые части отбрасываются."""
    assert get_patterns(stem, SEP_FOR_STAT) == expected


def test_get_patterns_default_delimiters():
    """По умолчанию разделителями служат подчёркивание, дефис, точка, пробел и слэш."""
    assert get_patterns("a_b-c.d e/f") == ("a", "b", "c", "d", "e", "f")


def test_book_extensions_list():
    """Набор книжных расширений соответствует согласованному списку."""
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
    """Все расширения архивов входят в список книжных расширений."""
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
    """Файл считается книгой по расширению без учёта регистра."""
    assert is_book_file(filename) is expected


def test_extension_of_is_lowercase_without_dot():
    """Расширение возвращается в нижнем регистре и без ведущей точки."""
    assert extension_of("Book.PDF") == "pdf"
    assert extension_of("noext") == ""


def test_folder_book_marker_is_not_a_book_file():
    """Сам маркер .book не считается книжным файлом."""
    assert is_book_file(FOLDER_BOOK_MARKER) is False


def test_has_folder_book_marker_is_case_insensitive():
    """Наличие .book определяется без учёта регистра и только по точному имени."""
    assert has_folder_book_marker([".BOOK"]) is True
    assert has_folder_book_marker(["readme.md", ".book.bak"]) is False


def test_series_marker_is_not_a_book_file():
    """Сам маркер .series не считается книжным файлом."""
    assert is_book_file(SERIES_MARKER) is False


def test_has_series_marker_is_case_insensitive():
    """Наличие .series определяется без учёта регистра и только по точному имени."""
    assert has_series_marker([".SERIES"]) is True
    assert has_series_marker(["readme.md", ".series.bak"]) is False


def test_is_folder_book(tmp_path):
    """Папка с .book — книга-папка, отсутствующая папка — нет."""
    (tmp_path / ".book").write_text("", encoding="utf-8")

    assert is_folder_book(tmp_path) is True
    assert is_folder_book(tmp_path / "missing") is False


def test_patterns_for_splits_name():
    """Паттерны файла строятся из имени без расширения."""
    assert patterns_for("High_energy_PMT_2012.pdf") == [
        "High",
        "energy",
        "PMT",
        "2012",
    ]


def test_patterns_for_falls_back_to_stem():
    """Без разделителей паттерном становится всё имя файла без расширения."""
    assert patterns_for("Book.pdf") == ["Book"]
    assert patterns_for("noext") == ["noext"]


def test_patterns_for_empty_stem():
    """Файл с именем .pdf получает паттерн pdf."""
    assert patterns_for(".pdf") == ["pdf"]


def test_patterns_for_archive_drops_inner_book_extension():
    """У архива с книжным расширением внутри внутреннее расширение не становится паттерном."""
    assert patterns_for("Faded_Vnutrennie-demony_1.fb2.zip") == [
        "Faded",
        "Vnutrennie",
        "demony",
        "1",
    ]
    assert patterns_for("Book.zip") == ["Book"]
    assert patterns_for("Comic.cbz") == ["Comic"]


def test_patterns_for_folder_keeps_dots():
    """У папки-книги точка разделяет слова и не отбрасывается как расширение."""
    assert patterns_for_folder("Book.DigitalGraphics") == ["Book", "DigitalGraphics"]
    assert patterns_for_folder("Простая папка") == ["Простая", "папка"]
