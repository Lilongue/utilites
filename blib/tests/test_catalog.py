import os
from pathlib import Path

import pytest

from blib.catalog import collect_books, extended_path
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
    assert collect_books(tree) == collect_books(tree)


def test_collect_books_accepts_string_path(tree):
    assert len(collect_books(str(tree))) == 7


def test_collect_books_on_empty_directory(tmp_path):
    assert collect_books(tmp_path) == []


def test_library_log_is_not_collected(tree):
    assert all(book.name != "library.log" for book in collect_books(tree))


def test_service_folders_are_skipped(tmp_path):
    (tmp_path / "Books").mkdir()
    (tmp_path / "Books" / "In Library.pdf").write_text("x", encoding="utf-8")
    (tmp_path / "_new").mkdir()
    (tmp_path / "_new" / "Fresh.pdf").write_text("x", encoding="utf-8")
    (tmp_path / "_logs").mkdir()
    (tmp_path / "_logs" / "report.pdf").write_text("x", encoding="utf-8")

    assert [book.name for book in collect_books(tmp_path)] == ["In Library.pdf"]


def test_booklibrary_folder_is_not_collected(tmp_path):
    (tmp_path / "Book.pdf").write_text("x", encoding="utf-8")
    (tmp_path / "_booklibrary" / "backups").mkdir(parents=True)
    (tmp_path / "_booklibrary" / "library.db").write_text("x", encoding="utf-8")
    (tmp_path / "_booklibrary" / "inside.pdf").write_text("x", encoding="utf-8")

    assert [book.name for book in collect_books(tmp_path)] == ["Book.pdf"]


def test_folder_with_marker_is_one_book(tmp_path):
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
    outer = tmp_path / "Outer"
    (outer / "inner").mkdir(parents=True)
    (outer / ".book").write_text("", encoding="utf-8")
    (outer / "inner" / "Book.pdf").write_text("x", encoding="utf-8")

    [book] = collect_books(tmp_path)

    assert book.name == "Outer"
    assert book.kind == KIND_FOLDER


def test_folder_book_name_keeps_dots_in_patterns(tmp_path):
    folder = tmp_path / "Book.DigitalGraphics"
    folder.mkdir()
    (folder / ".book").write_text("", encoding="utf-8")
    (folder / "Index.html").write_text("x", encoding="utf-8")

    [book] = collect_books(tmp_path)

    assert book.name == "Book.DigitalGraphics"
    assert book.patterns == ["Book", "DigitalGraphics"]


def test_marker_in_library_root_is_ignored(tmp_path):
    (tmp_path / ".book").write_text("", encoding="utf-8")
    (tmp_path / "Book.pdf").write_text("x", encoding="utf-8")

    [book] = collect_books(tmp_path)

    assert book.name == "Book.pdf"
    assert book.kind == KIND_FILE


def test_service_folder_with_marker_is_skipped(tmp_path):
    comic = tmp_path / "_new" / "Comic"
    comic.mkdir(parents=True)
    (comic / ".book").write_text("", encoding="utf-8")
    (comic / "01.jpg").write_text("x", encoding="utf-8")

    assert collect_books(tmp_path) == []


def test_folder_book_and_files_side_by_side(tmp_path):
    (tmp_path / "Book.pdf").write_text("x", encoding="utf-8")
    comic = tmp_path / "Comic"
    comic.mkdir()
    (comic / ".book").write_text("", encoding="utf-8")

    assert [(book.name, book.kind) for book in collect_books(tmp_path)] == [
        ("Book.pdf", KIND_FILE),
        ("Comic", KIND_FOLDER),
    ]


def test_extended_path_for_local_dir(tmp_path):
    result = extended_path(tmp_path)

    if os.name == "nt":
        assert result == "\\\\?\\" + str(tmp_path)
    else:
        assert result == str(tmp_path)


def test_extended_path_for_unc_share():
    if os.name != "nt":
        pytest.skip("префикс \\\\?\\ актуален только для Windows")

    assert extended_path(r"\\server\share\lib") == r"\\?\UNC\server\share\lib"


def test_extended_path_is_idempotent(tmp_path):
    once = extended_path(tmp_path)

    assert extended_path(once) == once
