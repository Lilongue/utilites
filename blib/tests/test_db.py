"""База библиотеки: схема v1, версия схемы, типизированные записи, автокопия."""

import sqlite3

import pytest

from blib import db
from blib.db import (
    BookRecord,
    Counts,
    DatabaseError,
    FileRecord,
    SchemaVersionError,
    add_file,
    backups_dir,
    counts,
    db_path,
    open_db,
    read_books,
    read_files,
    replace_files,
    schema_version,
    write_transaction,
)


def test_db_path_is_under_booklibrary(tmp_path):
    """База библиотеки расположена в подпапке _booklibrary."""
    assert db_path(tmp_path) == tmp_path / "_booklibrary" / "library.db"


def test_open_creates_schema_v1(tmp_path):
    """Первое открытие создаёт пустую базу со схемой v1 и тремя таблицами."""
    conn = open_db(tmp_path)
    try:
        assert db_path(tmp_path).exists()
        assert schema_version(conn) == 1
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        assert tables == {"books", "book_files", "files"}
        assert counts(conn) == Counts(files=0, books=0)
    finally:
        conn.close()


def test_schema_columns_match_v1(tmp_path):
    """Таблицы books, book_files и files имеют колонки схемы v1."""
    conn = open_db(tmp_path)
    try:
        columns = {
            table: [row[1] for row in conn.execute(f"PRAGMA table_info({table})")]
            for table in ("books", "book_files", "files")
        }
        assert columns["books"] == [
            "id",
            "title",
            "author",
            "year",
            "section",
            "created_at",
            "updated_at",
        ]
        assert columns["book_files"] == ["book_id", "path"]
        assert columns["files"] == ["path", "name", "kind"]
    finally:
        conn.close()


def test_reopen_keeps_data(tmp_path):
    """Повторное открытие базы сохраняет ранее записанные файлы."""
    with write_transaction(tmp_path) as conn:
        add_file(conn, FileRecord("A.pdf", "A.pdf"))

    conn = open_db(tmp_path)
    try:
        assert schema_version(conn) == 1
        assert read_files(conn) == [FileRecord("A.pdf", "A.pdf")]
    finally:
        conn.close()


def test_replace_files_replaces_all_rows(tmp_path):
    """replace_files удаляет старые строки и записывает новый список."""
    with write_transaction(tmp_path) as conn:
        add_file(conn, FileRecord("Old.pdf", "Old.pdf"))
        replace_files(
            conn,
            [
                FileRecord("Тема/A.pdf", "A.pdf"),
                FileRecord("Комиксы/Том", "Том", db.KIND_FOLDER),
            ],
        )

    conn = open_db(tmp_path)
    try:
        assert read_files(conn) == [
            FileRecord("Комиксы/Том", "Том", db.KIND_FOLDER),
            FileRecord("Тема/A.pdf", "A.pdf"),
        ]
    finally:
        conn.close()


def test_wrong_schema_version_is_refused(tmp_path):
    """База с чужой версией user_version не открывается."""
    conn = open_db(tmp_path)
    conn.execute("PRAGMA user_version = 2")
    conn.commit()
    conn.close()

    with pytest.raises(SchemaVersionError, match="2.*1"):
        open_db(tmp_path)


def test_tables_without_version_are_refused(tmp_path):
    """База с таблицами, но без user_version отклоняется."""
    path = db_path(tmp_path)
    path.parent.mkdir(parents=True)
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE someone_else(x)")
    conn.commit()
    conn.close()

    with pytest.raises(SchemaVersionError, match="user_version"):
        open_db(tmp_path)


def test_broken_file_is_reported(tmp_path):
    """Повреждённый файл базы приводит к понятной ошибке открытия."""
    path = db_path(tmp_path)
    path.parent.mkdir(parents=True)
    path.write_text("не база", encoding="utf-8")

    with pytest.raises(DatabaseError, match="не удалось открыть базу"):
        open_db(tmp_path)


def test_foreign_key_cascade_removes_links(tmp_path):
    """Удаление книги каскадно удаляет её связи с файлами."""
    conn = open_db(tmp_path)
    try:
        conn.execute(
            "INSERT INTO books(id, title, created_at, updated_at) "
            "VALUES (1, 'Книга', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')"
        )
        conn.execute("INSERT INTO book_files(book_id, path) VALUES (1, 'A.pdf')")
        conn.execute("DELETE FROM books WHERE id = 1")
        assert conn.execute("SELECT COUNT(*) FROM book_files").fetchone()[0] == 0
    finally:
        conn.close()


def test_file_kind_is_checked(tmp_path):
    """База не принимает файл с неподдерживаемым kind."""
    conn = open_db(tmp_path)
    try:
        with pytest.raises(sqlite3.IntegrityError):
            add_file(conn, FileRecord("A.pdf", "A.pdf", kind="video"))
    finally:
        conn.close()


def test_typed_records_round_trip(tmp_path):
    """FileRecord и BookRecord читаются обратно без потери полей."""
    with write_transaction(tmp_path) as conn:
        add_file(conn, FileRecord("Тема/Книга.pdf", "Книга.pdf", db.KIND_FILE))
        conn.execute(
            "INSERT INTO books(id, title, author, year, created_at, updated_at) "
            "VALUES (1, 'Книга', 'Автор', 2001, "
            "'2026-01-01T00:00:00Z', '2026-01-02T00:00:00Z')"
        )

    conn = open_db(tmp_path)
    try:
        assert read_files(conn) == [
            FileRecord("Тема/Книга.pdf", "Книга.pdf", db.KIND_FILE)
        ]
        assert read_books(conn) == [
            BookRecord(
                id=1,
                title="Книга",
                author="Автор",
                year=2001,
                created_at="2026-01-01T00:00:00Z",
                updated_at="2026-01-02T00:00:00Z",
            )
        ]
    finally:
        conn.close()


def test_failed_write_rolls_back(tmp_path):
    """Исключение внутри транзакции откатывает все её изменения."""
    with pytest.raises(RuntimeError):
        with write_transaction(tmp_path) as conn:
            add_file(conn, FileRecord("A.pdf", "A.pdf"))
            raise RuntimeError("сбой")

    conn = open_db(tmp_path)
    try:
        assert read_files(conn) == []
    finally:
        conn.close()


def test_no_backup_before_first_write(tmp_path):
    """Перед первой записью в новую базу автокопия не создаётся."""
    with write_transaction(tmp_path) as conn:
        add_file(conn, FileRecord("A.pdf", "A.pdf"))

    assert list(backups_dir(tmp_path).glob("library-op-*.db")) == []


def test_backup_before_write_to_nonempty_db(tmp_path):
    """Перед записью в непустую базу создаётся копия её прежнего состояния."""
    with write_transaction(tmp_path) as conn:
        add_file(conn, FileRecord("A.pdf", "A.pdf"))

    with write_transaction(tmp_path) as conn:
        add_file(conn, FileRecord("B.pdf", "B.pdf"))

    backups = list(backups_dir(tmp_path).glob("library-op-*.db"))
    assert len(backups) == 1
    backup = sqlite3.connect(backups[0])
    try:
        paths = [row[0] for row in backup.execute("SELECT path FROM files")]
    finally:
        backup.close()
    assert paths == ["A.pdf"]


def test_op_backups_keep_last_five(tmp_path):
    """Хранятся только пять последних операционных автокопий."""
    with write_transaction(tmp_path) as conn:
        add_file(conn, FileRecord("0.pdf", "0.pdf"))
    for index in range(1, 8):
        with write_transaction(tmp_path) as conn:
            add_file(conn, FileRecord(f"{index}.pdf", f"{index}.pdf"))

    backups = list(backups_dir(tmp_path).glob("library-op-*.db"))
    assert len(backups) == db.OP_BACKUP_KEEP
