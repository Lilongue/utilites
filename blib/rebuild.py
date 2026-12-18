"""Полная перестройка производного каталога.

``rebuild`` сначала строит новый каталог в памяти через
:func:`blib.catalog.collect_books`, а затем сохраняет один и тот же список в
``files`` и ``library.log``. Таблицы ``books`` и ``book_files`` не
затрагиваются: перестройка не создаёт книги и не удаляет связи.
"""

from __future__ import annotations

from blib import db
from blib.catalog import collect_books
from blib.db import FileRecord
from blib.library import Book, save_log


def rebuild(root) -> list[Book]:
    """Построить каталог по диску и сохранить его в базу и ``library.log``.

    Возвращает новый каталог в памяти — тот же список, который записан в
    ``files`` и экспортирован в лог. Повторный вызов заменяет ``files``, поэтому
    дублей не появляется.
    """
    books = collect_books(root)
    records = [
        FileRecord(path=book.path, name=book.name, kind=book.kind)
        for book in books
    ]
    with db.write_transaction(root) as conn:
        db.replace_files(conn, records)
    save_log(root, books)
    return books
