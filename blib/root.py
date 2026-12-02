"""Определение корня библиотеки: аргумент → буфер обмена → текущая папка.

Старый ``collector.get_path`` сначала спрашивал путь в консоли, потом читал
буфер обмена. На шаге 0.3 решено иначе: аргумент командной строки, затем
буфер обмена, затем текущая папка. Если аргумент задан явно, он не
подменяется: несуществующая папка — ошибка, а не повод искать дальше.
"""

from __future__ import annotations

import os
from pathlib import Path

import pyperclip

SOURCE_ARGUMENT = "аргумент"
SOURCE_CLIPBOARD = "буфер обмена"
SOURCE_CURRENT_DIR = "текущая папка"


class RootError(Exception):
    """Не удалось определить корень библиотеки."""


def _clean_path(text) -> str:
    """Убрать кавычки и пробелы, раскрыть ``~``."""
    value = str(text or "").strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        value = value[1:-1].strip()
    if not value:
        return ""
    return os.path.expanduser(value)


def resolve_root(argv_path=None, clipboard=None, cwd=None) -> tuple[Path, str]:
    """Вернуть корень библиотеки и источник, откуда он взялся."""
    if argv_path is not None and str(argv_path).strip():
        candidate = _clean_path(argv_path)
        if candidate and os.path.isdir(candidate):
            return Path(os.path.abspath(candidate)), SOURCE_ARGUMENT
        raise RootError(f"папка не найдена: {argv_path}")

    if clipboard is None:
        clipboard = pyperclip.paste
    try:
        copied = clipboard() or ""
    except Exception:  # pyperclip падает, если буфер обмена недоступен
        copied = ""

    candidate = _clean_path(copied)
    if candidate and os.path.isdir(candidate):
        return Path(os.path.abspath(candidate)), SOURCE_CLIPBOARD

    current = cwd if cwd is not None else os.getcwd()
    return Path(os.path.abspath(current)), SOURCE_CURRENT_DIR
