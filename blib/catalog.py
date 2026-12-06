"""Сбор каталога: обход корня библиотеки и список книг.

Повторяет логику старого ``runner.collect_library``: корень обходится
рекурсивно, каждый книжный файл становится книгой. В каталог попадают только
книжные расширения, пути хранятся относительно корня, а обход отсортирован —
поэтому id и порядок строк в ``library.log`` не зависят от порядка файловой
системы. Служебные папки (например, ``_new`` и ``_logs``) начинаются с
подчёркивания и в каталог не попадают: книги из ``_new`` — ещё не часть
библиотеки, а отчёты в ``_logs`` книг не содержат.
"""

from __future__ import annotations

import os

from blib.library import Book
from blib.names import is_book_file, patterns_for


def extended_path(path) -> str:
    """Windows: префикс ``\\\\?\\`` для длинных путей и ``\\\\?\\UNC\\`` для сетевых."""
    value = os.fspath(path)
    if os.name != "nt" or value.startswith("\\\\?\\"):
        return value
    if value.startswith("\\\\"):  # UNC: \\server\share → \\?\UNC\server\share
        return "\\\\?\\UNC\\" + value[2:]
    return "\\\\?\\" + os.path.abspath(value)


def _sort_key(name: str) -> tuple[str, str]:
    """Регистронезависимая сортировка с устойчивым порядком при равенстве."""
    return name.lower(), name


def collect_books(root) -> list[Book]:
    """Собрать книги из корня библиотеки.

    Возвращает список :class:`Book` с id по порядку обхода и путями
    относительно ``root``.
    """
    walk_root = extended_path(root)
    books: list[Book] = []

    for dirpath, dirnames, filenames in os.walk(walk_root):
        # Служебные папки (``_new``, ``_logs``) — не часть каталога книг.
        dirnames[:] = [name for name in dirnames if not name.startswith("_")]
        dirnames.sort(key=_sort_key)
        for name in sorted(filenames, key=_sort_key):
            if not is_book_file(name):
                continue
            full_path = os.path.join(dirpath, name)
            relative = os.path.relpath(full_path, walk_root)
            books.append(
                Book(
                    id=len(books) + 1,
                    name=name,
                    patterns=patterns_for(name),
                    path=relative,
                    author="",
                )
            )

    return books
