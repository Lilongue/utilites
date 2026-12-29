"""Перестройка каталога: из памяти в ``files`` и ``library.log``."""

import os

import pytest

from blib import db
from blib.catalog import collect_books
from blib.db import FileRecord, backups_dir, open_db, read_books, read_files
from blib.library import KIND_FILE, KIND_FOLDER, Book, load_log, log_path
from blib.rebuild import rebuild

SEP = os.sep


def _stored_files(root) -> list[FileRecord]:
    """Прочитать ``files`` из базы библиотеки."""
    conn = open_db(root)
    try:
        return read_files(conn)
    finally:
        conn.close()


def test_rebuild_saves_in_memory_catalog_to_db_and_log(tmp_path, monkeypatch):
    """Один и тот же построенный в памяти каталог попадает в базу и лог."""
    books = [
        Book(1, "A.pdf", ["A"], f"Тема{SEP}A.pdf", ""),
        Book(2, "Том", ["Том"], f"Комиксы{SEP}Том", "", KIND_FOLDER),
    ]
    calls = []

    def fake_collect(root):
        calls.append(root)
        return books

    monkeypatch.setattr("blib.rebuild.collect_books", fake_collect)

    result = rebuild(tmp_path)

    assert result is books
    assert calls == [tmp_path]
    assert load_log(tmp_path) == books
    assert set(_stored_files(tmp_path)) == {
        FileRecord(f"Тема{SEP}A.pdf", "A.pdf", KIND_FILE),
        FileRecord(f"Комиксы{SEP}Том", "Том", KIND_FOLDER),
    }


def test_rebuild_writes_disk_catalog_and_overwrites_stale_log(tmp_path):
    """rebuild собирает книги с диска и заменяет устаревший library.log."""
    (tmp_path / "Тема").mkdir()
    (tmp_path / "Тема" / "A.pdf").write_text("x", encoding="utf-8")
    folder_book = tmp_path / "Комиксы" / "Том"
    folder_book.mkdir(parents=True)
    (folder_book / ".book").write_text("", encoding="utf-8")
    (folder_book / "page.png").write_text("x", encoding="utf-8")
    (folder_book / "inside.pdf").write_text("x", encoding="utf-8")
    (tmp_path / "cover.jpg").write_text("x", encoding="utf-8")
    log_path(tmp_path).write_text("старый лог\n", encoding="utf-8")

    books = rebuild(tmp_path)

    assert books == collect_books(tmp_path)
    assert [(book.name, book.kind) for book in books] == [
        ("Том", KIND_FOLDER),
        ("A.pdf", KIND_FILE),
    ]
    assert set(_stored_files(tmp_path)) == {
        FileRecord(f"Тема{SEP}A.pdf", "A.pdf", KIND_FILE),
        FileRecord(f"Комиксы{SEP}Том", "Том", KIND_FOLDER),
    }
    assert load_log(tmp_path) == books


def test_repeated_rebuild_is_idempotent(tmp_path):
    """Повторный rebuild даёт те же строки и тот же лог, без дублей."""
    (tmp_path / "A.pdf").write_text("x", encoding="utf-8")
    (tmp_path / "B.fb2").write_text("x", encoding="utf-8")

    first = rebuild(tmp_path)
    first_log = log_path(tmp_path).read_bytes()
    first_files = _stored_files(tmp_path)
    second = rebuild(tmp_path)

    assert second == first
    assert log_path(tmp_path).read_bytes() == first_log
    assert _stored_files(tmp_path) == first_files
    assert len(second) == 2
    assert len(_stored_files(tmp_path)) == 2
    assert len(list(backups_dir(tmp_path).glob("library-op-*.db"))) == 1


def test_rebuild_preserves_books_and_links(tmp_path):
    """rebuild заменяет только files, сохраняя books и book_files."""
    (tmp_path / "New.pdf").write_text("x", encoding="utf-8")
    with db.write_transaction(tmp_path) as conn:
        db.add_file(conn, FileRecord("Old.pdf", "Old.pdf"))
        conn.execute(
            "INSERT INTO books(id, title, author, year, section, created_at, updated_at) "
            "VALUES (1, 'Книга', 'Автор', 2001, '', '2026-01-01', '2026-01-02')"
        )
        conn.execute(
            "INSERT INTO book_files(book_id, path) VALUES (1, 'Old.pdf')"
        )

    conn = open_db(tmp_path)
    try:
        books_before = read_books(conn)
        links_before = conn.execute(
            "SELECT book_id, path FROM book_files ORDER BY book_id, path"
        ).fetchall()
    finally:
        conn.close()

    rebuild(tmp_path)

    conn = open_db(tmp_path)
    try:
        assert read_books(conn) == books_before
        assert conn.execute(
            "SELECT book_id, path FROM book_files ORDER BY book_id, path"
        ).fetchall() == links_before
    finally:
        conn.close()
    assert _stored_files(tmp_path) == [FileRecord("New.pdf", "New.pdf")]


def test_rebuild_on_empty_root_clears_files_and_log(tmp_path):
    """Если на диске книг нет, rebuild оставляет пустые files и library.log."""
    with db.write_transaction(tmp_path) as conn:
        db.add_file(conn, FileRecord("Old.pdf", "Old.pdf"))
    log_path(tmp_path).write_text("1;Old.pdf;Old;Old.pdf;\n", encoding="utf-8")

    assert rebuild(tmp_path) == []
    assert _stored_files(tmp_path) == []
    assert load_log(tmp_path) == []
    assert log_path(tmp_path).read_text(encoding="utf-8") == ""


def test_rebuild_exports_escaped_names(tmp_path):
    """Имя с разделителями полей попадает в лог по правилам ADR-002."""
    (tmp_path / "A;B,C.pdf").write_text("x", encoding="utf-8")

    books = rebuild(tmp_path)

    assert load_log(tmp_path) == books
    assert r"A\;B\,C.pdf" in log_path(tmp_path).read_text(encoding="utf-8")


def test_rebuild_reports_log_error_after_database_save(tmp_path, monkeypatch):
    """Ошибка экспорта лога поднимается наверх, а база уже содержит каталог."""
    (tmp_path / "A.pdf").write_text("x", encoding="utf-8")

    def broken_save(root, books):
        raise OSError("нет места")

    monkeypatch.setattr("blib.rebuild.save_log", broken_save)

    with pytest.raises(OSError, match="нет места"):
        rebuild(tmp_path)

    assert _stored_files(tmp_path) == [FileRecord("A.pdf", "A.pdf")]


def test_rebuild_preserves_path_spelling(tmp_path):
    """Пути сохраняют регистр имён, полученных с диска."""
    (tmp_path / "My Books").mkdir()
    (tmp_path / "My Books" / "Book.PDF").write_text("x", encoding="utf-8")

    rebuilt = rebuild(tmp_path)

    assert [book.path for book in rebuilt] == [f"My Books{SEP}Book.PDF"]
    assert [record.path for record in _stored_files(tmp_path)] == [
        f"My Books{SEP}Book.PDF"
    ]


def test_rebuild_picks_up_folder_book_marker_added(tmp_path):
    """Добавление маркера .book превращает папку в одну книгу при повторном rebuild."""
    folder = tmp_path / "Комикс"
    folder.mkdir()
    (folder / "01.jpg").write_text("x", encoding="utf-8")
    (folder / "02.jpg").write_text("x", encoding="utf-8")

    first = rebuild(tmp_path)

    assert first == []  # картинки — не книги, маркера ещё нет

    (folder / ".book").write_text("", encoding="utf-8")
    second = rebuild(tmp_path)

    assert [(book.name, book.kind) for book in second] == [("Комикс", KIND_FOLDER)]
    assert set(_stored_files(tmp_path)) == {
        FileRecord("Комикс", "Комикс", KIND_FOLDER),
    }


def test_rebuild_drops_folder_book_when_marker_removed(tmp_path):
    """Снятие маркера .book убирает книгу-папку; картинки книгой не становятся."""
    folder = tmp_path / "Комикс"
    folder.mkdir()
    (folder / ".book").write_text("", encoding="utf-8")
    (folder / "01.jpg").write_text("x", encoding="utf-8")

    first = rebuild(tmp_path)

    assert [(book.name, book.kind) for book in first] == [("Комикс", KIND_FOLDER)]

    (folder / ".book").unlink()
    second = rebuild(tmp_path)

    assert second == []  # картинки — не книги
    assert _stored_files(tmp_path) == []
