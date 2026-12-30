"""База библиотеки: схема v1, типизированные записи, автокопия.

База — один файл SQLite в папке библиотеки: ``<корень>/_booklibrary/library.db``.
Папка начинается с ``_``, поэтому сбор каталога её не обходит. Версия схемы
хранится в ``PRAGMA user_version``; при несовпадении база не открывается —
лучше честная ошибка, чем тихая порча данных.

Два слоя данных (целевая картина этапа 1): ``books`` — ценные записи владельца
(только вручную), ``files`` — производный каталог с диска. Связь «книга ↔
файл» — по пути в ``book_files``; у книги может быть 0..N файлов, файл — не
более чем у одной книги. ``rebuild`` пишет только ``files``.

Перед изменением непустой базы делается автоматическая копия
``_booklibrary/backups/library-op-<UTC>.db``; храним последние
:data:`OP_BACKUP_KEEP`. Первое создание базы (пустой файл) копию не делает.
"""

from __future__ import annotations

import shutil
import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

DB_DIR_NAME = "_booklibrary"
DB_FILE_NAME = "library.db"
BACKUPS_DIR_NAME = "backups"

# Имена автоматических копий: library-op-<UTC>.db.
OP_BACKUP_PREFIX = "library-op-"
OP_BACKUP_KEEP = 5

# Вид записи в files: книжный файл или папка-книга (маркер .book).
KIND_FILE = "file"
KIND_FOLDER = "folder"

SCHEMA_VERSION = 1

_SCHEMA_SQL = """\
BEGIN;
CREATE TABLE books(
  id INTEGER PRIMARY KEY,
  title TEXT NOT NULL,
  author TEXT NOT NULL DEFAULT '',
  year INTEGER,
  section TEXT NOT NULL DEFAULT '',   -- только для книги без файла
  created_at TEXT NOT NULL,           -- ISO-8601
  updated_at TEXT NOT NULL            -- ISO-8601
);
CREATE TABLE book_files(
  book_id INTEGER NOT NULL REFERENCES books(id) ON DELETE CASCADE,
  path TEXT NOT NULL,                 -- относительно корня; без FK на files
  PRIMARY KEY (book_id, path),
  UNIQUE(path)
);
CREATE TABLE files(
  path TEXT PRIMARY KEY,              -- относительно корня (сегменты = темы/раздел)
  name TEXT NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('file','folder'))
);
PRAGMA user_version = 1;
COMMIT;
"""


class DatabaseError(Exception):
    """Базу библиотеки не удалось открыть или она несовместима."""


class SchemaVersionError(DatabaseError):
    """Версия схемы базы не совпадает с ожидаемой."""


@dataclass(frozen=True)
class FileRecord:
    """Запись ``files`` — производный элемент каталога с диска."""

    path: str
    name: str
    kind: str = KIND_FILE


@dataclass(frozen=True)
class BookRecord:
    """Запись ``books`` — ценная книга из ручных данных."""

    id: int
    title: str
    author: str = ""
    year: int | None = None
    section: str = ""
    created_at: str = ""
    updated_at: str = ""


@dataclass(frozen=True)
class Counts:
    """Число записей для команды ``status``."""

    files: int
    books: int


def db_path(root) -> Path:
    """Путь к базе библиотеки в корне."""
    return Path(root) / DB_DIR_NAME / DB_FILE_NAME


def backups_dir(root) -> Path:
    """Папка копий базы в корне."""
    return Path(root) / DB_DIR_NAME / BACKUPS_DIR_NAME


def schema_version(conn: sqlite3.Connection) -> int:
    """Версия схемы из ``PRAGMA user_version``."""
    return conn.execute("PRAGMA user_version").fetchone()[0]


def _table_names(conn: sqlite3.Connection) -> list[str]:
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name"
    ).fetchall()
    return [row[0] for row in rows]


def _ensure_schema(conn: sqlite3.Connection) -> None:
    """Создать схему v1 в новой пустой базе; чужую версию — не трогать."""
    version = schema_version(conn)
    if version == SCHEMA_VERSION:
        return
    if version != 0:
        raise SchemaVersionError(
            f"версия схемы базы {version}, а blib работает со схемой {SCHEMA_VERSION}"
        )
    if _table_names(conn):
        raise SchemaVersionError(
            "в базе есть таблицы, но версия схемы не задана (user_version = 0)"
        )
    try:
        conn.executescript(_SCHEMA_SQL)
    except sqlite3.Error:
        conn.rollback()
        raise


def open_db(root) -> sqlite3.Connection:
    """Открыть базу библиотеки; при первом обращении создать папку и схему v1."""
    path = db_path(root)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(path)
    except (OSError, sqlite3.Error) as error:
        raise DatabaseError(f"не удалось открыть базу {path}: {error}") from error
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        _ensure_schema(conn)
    except sqlite3.Error as error:
        conn.close()
        raise DatabaseError(f"не удалось открыть базу {path}: {error}") from error
    except BaseException:
        conn.close()
        raise
    return conn


def counts(conn: sqlite3.Connection) -> Counts:
    """Число файлов и книг в базе."""
    files = conn.execute("SELECT COUNT(*) FROM files").fetchone()[0]
    books = conn.execute("SELECT COUNT(*) FROM books").fetchone()[0]
    return Counts(files=files, books=books)


def read_files(conn: sqlite3.Connection) -> list[FileRecord]:
    """Все записи ``files`` в стабильном порядке путей."""
    rows = conn.execute(
        "SELECT path, name, kind FROM files ORDER BY path"
    ).fetchall()
    return [FileRecord(path, name, kind) for path, name, kind in rows]


def read_books(conn: sqlite3.Connection) -> list[BookRecord]:
    """Все записи ``books`` по возрастанию id."""
    rows = conn.execute(
        "SELECT id, title, author, year, section, created_at, updated_at "
        "FROM books ORDER BY id"
    ).fetchall()
    return [
        BookRecord(
            id=book_id,
            title=title,
            author=author,
            year=year,
            section=section,
            created_at=created_at,
            updated_at=updated_at,
        )
        for book_id, title, author, year, section, created_at, updated_at in rows
    ]


def read_book_files(conn: sqlite3.Connection) -> list[tuple[int, str]]:
    """Все связи «книга ↔ файл» как ``(book_id, path)`` в стабильном порядке."""
    rows = conn.execute(
        "SELECT book_id, path FROM book_files ORDER BY book_id, path"
    ).fetchall()
    return [(book_id, path) for book_id, path in rows]


def add_file(conn: sqlite3.Connection, record: FileRecord) -> None:
    """Добавить одну запись ``files``."""
    conn.execute(
        "INSERT INTO files(path, name, kind) VALUES (?, ?, ?)",
        (record.path, record.name, record.kind),
    )


def replace_files(
    conn: sqlite3.Connection, records: Iterable[FileRecord]
) -> None:
    """Заменить ``files`` записями из построенного в памяти каталога.

    Старые строки удаляются, новые пишутся построчно. Другие таблицы не
    затрагиваются; транзакцию и автокопию обеспечивает :func:`write_transaction`.
    """
    conn.execute("DELETE FROM files")
    for record in records:
        add_file(conn, record)


def _has_data(conn: sqlite3.Connection) -> bool:
    for table in ("books", "book_files", "files"):
        if conn.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone() is not None:
            return True
    return False


def _prune_op_backups(folder: Path) -> None:
    """Оставить :data:`OP_BACKUP_KEEP` последних автоматических копий."""
    backups = sorted(folder.glob(f"{OP_BACKUP_PREFIX}*.db"))
    for old in backups[:-OP_BACKUP_KEEP]:
        old.unlink()


def make_op_backup(root) -> Path:
    """Сделать автоматическую копию базы перед изменением.

    Копия кладётся в ``_booklibrary/backups/library-op-<UTC>.db``; старые
    автоматические копии сверх :data:`OP_BACKUP_KEEP` удаляются.
    """
    source = db_path(root)
    folder = backups_dir(root)
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    target = folder / f"{OP_BACKUP_PREFIX}{stamp}.db"
    counter = 1
    while target.exists():
        target = folder / f"{OP_BACKUP_PREFIX}{stamp}-{counter}.db"
        counter += 1
    shutil.copy2(source, target)
    _prune_op_backups(folder)
    return target


@contextmanager
def write_transaction(root) -> Iterator[sqlite3.Connection]:
    """Запись в базу одной транзакцией; перед ней — автокопия непустой базы.

    Пустая только что созданная база копии не требует. При ошибке транзакция
    откатывается, копия (если делалась) остаётся.
    """
    conn = open_db(root)
    try:
        if _has_data(conn):
            make_op_backup(root)
        conn.execute("BEGIN")
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()
