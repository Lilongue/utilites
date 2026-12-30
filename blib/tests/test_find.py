"""Поиск по базе и открытие результата (шаги 4–5)."""

import os

from blib import db
from blib.db import KIND_FILE, KIND_FOLDER
from blib.find import (
    FIND_LIMIT,
    KIND_BOOK,
    Result,
    format_result,
    open_target,
    search,
)

SEP = os.sep


def _seed(root, *, files=(), books=(), links=()):
    """Наполнить базу в root файлами, книгами и связями «книга ↔ файл»."""
    with db.write_transaction(root) as conn:
        for record in files:
            db.add_file(conn, record)
        for book in books:
            conn.execute(
                "INSERT INTO books(id, title, author, year, section, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    book["id"],
                    book["title"],
                    book.get("author", ""),
                    book.get("year"),
                    book.get("section", ""),
                    "2026-01-01T00:00:00Z",
                    "2026-01-01T00:00:00Z",
                ),
            )
        for book_id, path in links:
            conn.execute(
                "INSERT INTO book_files(book_id, path) VALUES (?, ?)", (book_id, path)
            )


def test_search_finds_by_name_substring(tmp_path):
    """find находит файл по части имени без учёта регистра."""
    _seed(
        tmp_path,
        files=[
            db.FileRecord(f"IT{SEP}Сети{SEP}Основы.pdf", "Основы.pdf"),
            db.FileRecord(f"Художка{SEP}Дюна.pdf", "Дюна.pdf"),
        ],
    )

    results, total = search(tmp_path, "дюна")

    assert total == 1
    assert [result.name for result in results] == ["Дюна.pdf"]


def test_search_finds_by_path_substring(tmp_path):
    """find находит по части пути (разделу)."""
    _seed(
        tmp_path,
        files=[
            db.FileRecord(f"IT{SEP}Безопасность{SEP}Книга.pdf", "Книга.pdf"),
            db.FileRecord(f"Художка{SEP}Роман.pdf", "Роман.pdf"),
        ],
    )

    results, total = search(tmp_path, "безопас")

    assert total == 1
    assert [result.name for result in results] == ["Книга.pdf"]


def test_search_matches_transliterated_query(tmp_path):
    """Кириллический запрос находит латинское имя и наоборот."""
    _seed(
        tmp_path,
        files=[
            db.FileRecord("kniga_avtor.pdf", "kniga_avtor.pdf"),
            db.FileRecord("книга.pdf", "книга.pdf"),
        ],
    )

    _, cyrillic_total = search(tmp_path, "книга")
    _, latin_total = search(tmp_path, "kniga")

    assert cyrillic_total == 2
    assert latin_total == 2


def test_search_finds_book_by_title_and_author(tmp_path):
    """find ищет книги по названию и автору."""
    _seed(
        tmp_path,
        books=[{"id": 1, "title": "Дюна", "author": "Герберт", "section": "Художка"}],
    )

    results, total = search(tmp_path, "герберт")

    assert total == 1
    assert results[0].name == "Дюна"
    assert results[0].author == "Герберт"
    assert results[0].kind == KIND_BOOK


def test_search_fills_file_author_from_linked_book(tmp_path):
    """У файла, связанного с книгой, в результате стоит автор книги."""
    _seed(
        tmp_path,
        files=[db.FileRecord("Дюна.pdf", "Дюна.pdf")],
        books=[{"id": 1, "title": "Дюна", "author": "Герберт", "section": "Художка"}],
        links=[(1, "Дюна.pdf")],
    )

    results, total = search(tmp_path, "дюна")

    assert total == 1
    assert results[0].name == "Дюна.pdf"
    assert results[0].author == "Герберт"
    assert results[0].kind == KIND_FILE


def test_search_ranks_by_name_then_path(tmp_path):
    """Результаты упорядочены по имени, затем по пути, без учёта регистра."""
    _seed(
        tmp_path,
        files=[
            db.FileRecord(f"B{SEP}z.pdf", "z.pdf"),
            db.FileRecord(f"A{SEP}b.pdf", "b.pdf"),
            db.FileRecord(f"A{SEP}a.pdf", "a.pdf"),
        ],
    )

    results, _ = search(tmp_path, ".pdf")

    assert [result.path for result in results] == [
        f"A{SEP}a.pdf",
        f"A{SEP}b.pdf",
        f"B{SEP}z.pdf",
    ]


def test_search_limits_results(tmp_path):
    """Выдача обрезана до FIND_LIMIT, а total — полное число совпадений."""
    files = [
        db.FileRecord(f"book_{index}.pdf", f"book_{index}.pdf")
        for index in range(FIND_LIMIT + 5)
    ]
    _seed(tmp_path, files=files)

    results, total = search(tmp_path, "book")

    assert len(results) == FIND_LIMIT
    assert total == FIND_LIMIT + 5


def test_search_empty_query_returns_nothing(tmp_path):
    """Пустой запрос (или пробелы) даёт пустой результат."""
    _seed(tmp_path, files=[db.FileRecord("a.pdf", "a.pdf")])

    results, total = search(tmp_path, "   ")

    assert results == []
    assert total == 0


def test_format_result_name_author_section():
    """Строка результата: номер, имя, автор, раздел в скобках."""
    result = Result(name="Дюна", author="Герберт", section="Художка")

    assert format_result(1, result) == "   1. Дюна — Герберт [Художка]"


def test_format_result_folder_book_gets_slash():
    """У папки-книги имя в строке кончается на «/»."""
    result = Result(name="Комикс", section="Комиксы", kind=KIND_FOLDER)

    assert format_result(1, result) == "   1. Комикс/ [Комиксы]"


def test_open_target_opens_file(tmp_path):
    """open_target вызывает открыватель с абсолютным путём файла."""
    opened = []

    message = open_target(
        tmp_path,
        Result(name="a.pdf", path="a.pdf", kind=KIND_FILE),
        opener=opened.append,
    )

    assert message is None
    assert opened == [os.fspath(tmp_path / "a.pdf")]


def test_open_target_opens_folder(tmp_path):
    """open_target открывает папку-книгу тем же открывателем."""
    opened = []

    message = open_target(
        tmp_path,
        Result(name="Комикс", path="Комиксы", kind=KIND_FOLDER),
        opener=opened.append,
    )

    assert message is None
    assert opened == [os.fspath(tmp_path / "Комиксы")]


def test_open_target_book_without_file_messages(tmp_path):
    """Книга без файла даёт сообщение и не вызывает открыватель."""
    opened = []

    message = open_target(
        tmp_path, Result(name="Дюна", kind=KIND_BOOK), opener=opened.append
    )

    assert message == "книга без файла: Дюна"
    assert opened == []


def test_open_target_reports_oserror(tmp_path):
    """Ошибка открытия (нет ассоциации) — сообщение, а не исключение."""

    def broken(path):
        raise OSError("нет ассоциации")

    message = open_target(
        tmp_path, Result(name="a.pdf", path="a.pdf"), opener=broken
    )

    assert message == "не удалось открыть a.pdf: нет ассоциации"
