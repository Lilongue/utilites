import os
from pathlib import Path

import pytest

from blib.catalog import Catalog, Series, collect_books, collect_catalog, extended_path
from blib.library import KIND_FILE, KIND_FOLDER

SEP = os.sep


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    author_dir = tmp_path / "01_Тема" / "Автор 1"
    author_dir.mkdir(parents=True)
    (tmp_path / "02_Тема").mkdir()

    for relative in (
        "at_root.fb2",
        "notes.txt",
        "image.png",
        "archive.zip",
        "library.log",
        "01_Тема/Автор 1/Book One.pdf",
        "01_Тема/Автор 1/cover.jpg",
        "01_Тема/Автор 1/archive.zip",
        "02_Тема/Book Two.PDF",
        "02_Тема/Book Three.epub",
        "02_Тема/readme.md",
    ):
        path = tmp_path.joinpath(*relative.split("/"))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x", encoding="utf-8")
    return tmp_path


def test_collect_books_returns_only_books_in_stable_order(tree):
    """Каталог содержит только поддерживаемые расширения и упорядочен стабильно."""
    books = collect_books(tree)

    assert [
        (book.id, book.name, book.patterns, book.path, book.author) for book in books
    ] == [
        (1, "archive.zip", ["archive"], "archive.zip", ""),
        (2, "at_root.fb2", ["at", "root"], "at_root.fb2", ""),
        (3, "notes.txt", ["notes"], "notes.txt", ""),
        (
            4,
            "archive.zip",
            ["archive"],
            f"01_Тема{SEP}Автор 1{SEP}archive.zip",
            "",
        ),
        (
            5,
            "Book One.pdf",
            ["Book", "One"],
            f"01_Тема{SEP}Автор 1{SEP}Book One.pdf",
            "",
        ),
        (6, "Book Three.epub", ["Book", "Three"], f"02_Тема{SEP}Book Three.epub", ""),
        (7, "Book Two.PDF", ["Book", "Two"], f"02_Тема{SEP}Book Two.PDF", ""),
    ]


def test_collect_books_is_deterministic(tree):
    """Повторный сбор того же дерева даёт одинаковый каталог."""
    assert collect_books(tree) == collect_books(tree)


def test_collect_books_accepts_string_path(tree):
    """Принимает корень библиотеки строкой, а не только Path."""
    assert len(collect_books(str(tree))) == 7


def test_collect_books_on_empty_directory(tmp_path):
    """Для пустого каталога возвращает пустой список."""
    assert collect_books(tmp_path) == []


def test_library_log_is_not_collected(tree):
    """Файл library.log не попадает в каталог книг."""
    assert all(book.name != "library.log" for book in collect_books(tree))


def test_service_folders_are_skipped(tmp_path):
    """Служебные папки _new и _logs пропускаются, обычная папка Books обходится."""
    (tmp_path / "Books").mkdir()
    (tmp_path / "Books" / "In Library.pdf").write_text("x", encoding="utf-8")
    (tmp_path / "_new").mkdir()
    (tmp_path / "_new" / "Fresh.pdf").write_text("x", encoding="utf-8")
    (tmp_path / "_logs").mkdir()
    (tmp_path / "_logs" / "report.pdf").write_text("x", encoding="utf-8")

    assert [book.name for book in collect_books(tmp_path)] == ["In Library.pdf"]


def test_booklibrary_folder_is_not_collected(tmp_path):
    """Служебная папка _booklibrary не обходится при сборе каталога."""
    (tmp_path / "Book.pdf").write_text("x", encoding="utf-8")
    (tmp_path / "_booklibrary" / "backups").mkdir(parents=True)
    (tmp_path / "_booklibrary" / "library.db").write_text("x", encoding="utf-8")
    (tmp_path / "_booklibrary" / "inside.pdf").write_text("x", encoding="utf-8")

    assert [book.name for book in collect_books(tmp_path)] == ["Book.pdf"]


def test_folder_with_marker_is_one_book(tmp_path):
    """Папка с маркером .book попадает в каталог одной книгой-папкой."""
    comic = tmp_path / "Комиксы" / "Carrie"
    comic.mkdir(parents=True)
    (comic / ".book").write_text("", encoding="utf-8")
    (comic / "01.jpg").write_text("x", encoding="utf-8")
    (comic / "02.jpg").write_text("x", encoding="utf-8")

    [book] = collect_books(tmp_path)

    assert book.name == "Carrie"
    assert book.path == f"Комиксы{SEP}Carrie"
    assert book.patterns == ["Carrie"]
    assert book.kind == KIND_FOLDER


def test_folder_book_is_not_descended_into(tmp_path):
    """Вложенные файлы папки-книги не обходятся и книгой не считаются."""
    outer = tmp_path / "Outer"
    (outer / "inner").mkdir(parents=True)
    (outer / ".book").write_text("", encoding="utf-8")
    (outer / "inner" / "Book.pdf").write_text("x", encoding="utf-8")

    [book] = collect_books(tmp_path)

    assert book.name == "Outer"
    assert book.kind == KIND_FOLDER


def test_folder_book_name_keeps_dots_in_patterns(tmp_path):
    """Точка в имени папки-книги разделяет паттерны и не считается расширением."""
    folder = tmp_path / "Book.DigitalGraphics"
    folder.mkdir()
    (folder / ".book").write_text("", encoding="utf-8")
    (folder / "Index.html").write_text("x", encoding="utf-8")

    [book] = collect_books(tmp_path)

    assert book.name == "Book.DigitalGraphics"
    assert book.patterns == ["Book", "DigitalGraphics"]


def test_marker_in_library_root_is_ignored(tmp_path):
    """Маркер .book в корне библиотеки не превращает корень в книгу."""
    (tmp_path / ".book").write_text("", encoding="utf-8")
    (tmp_path / "Book.pdf").write_text("x", encoding="utf-8")

    [book] = collect_books(tmp_path)

    assert book.name == "Book.pdf"
    assert book.kind == KIND_FILE


def test_service_folder_with_marker_is_skipped(tmp_path):
    """Папка-книга внутри служебной _new не попадает в каталог."""
    comic = tmp_path / "_new" / "Comic"
    comic.mkdir(parents=True)
    (comic / ".book").write_text("", encoding="utf-8")
    (comic / "01.jpg").write_text("x", encoding="utf-8")

    assert collect_books(tmp_path) == []


def test_folder_book_and_files_side_by_side(tmp_path):
    """Файл и папка-книга рядом получают соответственно виды file и folder."""
    (tmp_path / "Book.pdf").write_text("x", encoding="utf-8")
    comic = tmp_path / "Comic"
    comic.mkdir()
    (comic / ".book").write_text("", encoding="utf-8")

    assert [(book.name, book.kind) for book in collect_books(tmp_path)] == [
        ("Book.pdf", KIND_FILE),
        ("Comic", KIND_FOLDER),
    ]


def test_folder_without_marker_is_not_one_book(tmp_path):
    """Папка с PDF без маркера — не книга-папка: каждый PDF — отдельная книга."""
    folder = tmp_path / "Куча"
    folder.mkdir()
    for i in range(18):
        (folder / f"Книга {i}.pdf").write_text("x", encoding="utf-8")

    catalog = collect_catalog(tmp_path)

    assert len(catalog.books) == 18
    assert all(book.kind == KIND_FILE for book in catalog.books)
    assert catalog.series == []


def test_series_is_collected_with_name_and_path(tmp_path):
    """Папка с маркером .series попадает в список серий с именем и путём."""
    series = tmp_path / "Фантастика" / "Дюна"
    series.mkdir(parents=True)
    (series / ".series").write_text("", encoding="utf-8")
    (series / "Том 1.pdf").write_text("x", encoding="utf-8")
    (series / "Том 2.pdf").write_text("x", encoding="utf-8")

    catalog = collect_catalog(tmp_path)

    assert catalog.series == [Series("Дюна", f"Фантастика{SEP}Дюна")]
    assert [(book.name, book.kind) for book in catalog.books] == [
        ("Том 1.pdf", KIND_FILE),
        ("Том 2.pdf", KIND_FILE),
    ]


def test_series_does_not_stop_descent(tmp_path):
    """Маркер .series не останавливает обход: книги внутри находятся как обычно."""
    series = tmp_path / "Серия"
    series.mkdir()
    (series / ".series").write_text("", encoding="utf-8")
    (series / "Том 1.pdf").write_text("x", encoding="utf-8")
    volume = series / "Том 2"
    volume.mkdir()
    (volume / ".book").write_text("", encoding="utf-8")
    (volume / "page.png").write_text("x", encoding="utf-8")

    catalog = collect_catalog(tmp_path)

    assert [book.name for book in catalog.books] == ["Том 1.pdf", "Том 2"]
    assert catalog.series == [Series("Серия", "Серия")]


def test_book_marker_wins_over_series_marker(tmp_path):
    """Папка с .book и .series — книга-папка, а .series игнорируется."""
    folder = tmp_path / "Книга"
    folder.mkdir()
    (folder / ".book").write_text("", encoding="utf-8")
    (folder / ".series").write_text("", encoding="utf-8")
    (folder / "01.jpg").write_text("x", encoding="utf-8")

    catalog = collect_catalog(tmp_path)

    assert [(book.name, book.kind) for book in catalog.books] == [
        ("Книга", KIND_FOLDER)
    ]
    assert catalog.series == []


def test_collect_books_matches_catalog_books(tmp_path):
    """collect_books возвращает те же книги, что и collect_catalog."""
    (tmp_path / "Book.pdf").write_text("x", encoding="utf-8")
    series = tmp_path / "Серия"
    series.mkdir()
    (series / ".series").write_text("", encoding="utf-8")
    (series / "Том.pdf").write_text("x", encoding="utf-8")

    assert collect_books(tmp_path) == collect_catalog(tmp_path).books


def test_extended_path_for_local_dir(tmp_path):
    """Локальный путь получает длинный Windows-префикс, а вне Windows не меняется."""
    result = extended_path(tmp_path)

    if os.name == "nt":
        assert result == "\\\\?\\" + str(tmp_path)
    else:
        assert result == str(tmp_path)


def test_extended_path_for_unc_share():
    """На Windows UNC-путь переводится в длинный путь; вне Windows тест пропускается."""
    if os.name != "nt":
        pytest.skip("префикс \\\\?\\ актуален только для Windows")

    assert extended_path(r"\\server\share\lib") == r"\\?\UNC\server\share\lib"


def test_extended_path_is_idempotent(tmp_path):
    """Повторное применение расширенного префикса не меняет путь."""
    once = extended_path(tmp_path)

    assert extended_path(once) == once
