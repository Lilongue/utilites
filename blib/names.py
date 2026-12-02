"""Книжные расширения и разбор имён файлов на паттерны.

Список расширений и разбор на паттерны повторяют замороженный
``booklibrary.collector``: те же разделители, тот же порядок разбора.
"""

from __future__ import annotations

import os

# Разделители, по которым имя файла режется на паттерны (SEP_FOR_STAT
# старого collector).
SEP_FOR_STAT = "_-+. /|\\"

# Расширения, которые считаем книгами. Список из старого collector.
BOOK_EXTENSIONS = ("pdf", "djvu", "doc", "chm", "docx", "rtf", "txt", "fb2", "djv", "epub")


def extension_of(filename: str) -> str:
    """Расширение без точки в нижнем регистре; пустая строка, если его нет."""
    return os.path.splitext(filename)[1][1:].lower()


def is_book_file(filename: str) -> bool:
    """Считать ли файл книгой по расширению."""
    return extension_of(filename) in BOOK_EXTENSIONS


def get_patterns(inp_str: str, delimiter: str | None = None) -> tuple[str, ...]:
    """Разбить строку на паттерны по разделителям.

    Повторяет ``collector.get_patterns``: по умолчанию разделители
    ``"_-. /"``; пустые куски отбрасываются.
    """
    delimiters = delimiter or "_-. /"

    out: list[str] = []
    for separator in delimiters:
        if not out:
            if separator in inp_str:
                out = [part for part in inp_str.split(separator) if part]
            continue

        parts: list[str] = []
        for part in out:
            parts.extend(part.split(separator))
        out = [part for part in parts if part]

    return tuple(part for part in out if part.strip() != "")


def patterns_for(filename: str) -> list[str]:
    """Паттерны книги по имени файла.

    Если в имени нет ни одного разделителя (например, ``Book.pdf``),
    паттерном становится всё имя без расширения — так же, как делал
    ``collector`` при поиске дубликатов.
    """
    stem = os.path.splitext(filename)[0]
    patterns = list(get_patterns(stem, SEP_FOR_STAT))
    if patterns:
        return patterns
    return [stem] if stem else []
