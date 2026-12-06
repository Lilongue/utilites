"""Сбор каталога: обход корня библиотеки и список книг.

Повторяет логику старого ``runner.collect_library``: корень обходится
рекурсивно, каждый книжный файл становится книгой. В каталог попадают только
книжные расширения ``blib.names`` (включая архивы), пути хранятся относительно
корня, а обход отсортирован — поэтому id и порядок строк в ``library.log`` не
зависят от порядка файловой системы.

Служебные папки (например, ``_new`` и ``_logs``) начинаются с подчёркивания и
в каталог не попадают: книги из ``_new`` — ещё не часть библиотеки, а отчёты в
``_logs`` книг не содержат.

Папка, в которой лежит маркер ``.book``, — одна книга (``kind == "folder"``):
владелец помечает так папки с комиксами, фотоальбомами или html-книгами.
Внутрь такой папки обход не идёт: её содержимое — это и есть книга. Маркер в
самом корне библиотеки ничего не меняет: корень — не книга.
"""

from __future__ import annotations

import os

from blib.library import KIND_FOLDER, Book
from blib.names import (
    has_folder_book_marker,
    is_book_file,
    patterns_for,
    patterns_for_folder,
)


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
    относительно ``root``. Папка с маркером ``.book`` даёт одну книгу и
    дальше не обходится.
    """
    walk_root = extended_path(root)
    books: list[Book] = []

    for dirpath, dirnames, filenames in os.walk(walk_root):
        # Служебные папки (``_new``, ``_logs``) — не часть каталога книг.
        dirnames[:] = [name for name in dirnames if not name.startswith("_")]
        dirnames.sort(key=_sort_key)

        relative_dir = os.path.relpath(dirpath, walk_root)
        if relative_dir != "." and has_folder_book_marker(filenames):
            name = os.path.basename(dirpath)
            books.append(
                Book(
                    id=len(books) + 1,
                    name=name,
                    patterns=patterns_for_folder(name),
                    path=relative_dir,
                    author="",
                    kind=KIND_FOLDER,
                )
            )
            # Содержимое папки-книги — её страницы и главы, а не отдельные книги.
            dirnames[:] = []
            continue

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
