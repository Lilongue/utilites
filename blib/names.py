"""Книжные расширения, маркер папки-книги и разбор имён на паттерны.

Список расширений повторяет замороженный ``booklibrary.collector`` и дополнен
архивами: книга может лежать в архиве, в том числе вложенном
(``Book.fb2.zip``), поэтому архив считаем книжным файлом.

Папка-книга не угадывается по содержимому: папку помечает владелец, положив в
неё файл ``.book``. Тогда вся папка — одна книга, а её содержимое (страницы
комикса, главы html-книги) не обходится. Так же, как архив, папка-книга
попадает в каталог одной записью.

Разбор имени на паттерны — из старого ``collector``: те же разделители, тот же
порядок.
"""

from __future__ import annotations

import os
from collections.abc import Iterable

# Разделители, по которым имя файла режется на паттерны (SEP_FOR_STAT
# старого collector).
SEP_FOR_STAT = "_-+. /|\\"

# Расширения архивов: архив считаем книжным файлом, чтобы упакованные книги
# попадали в каталог. ``cbz``/``cbr`` — комиксы в архиве.
ARCHIVE_EXTENSIONS = ("zip", "rar", "7z", "cbz", "cbr")

# Расширения, которые считаем книгами: список старого collector + архивы.
BOOK_EXTENSIONS = (
    "pdf",
    "djvu",
    "doc",
    "chm",
    "docx",
    "rtf",
    "txt",
    "fb2",
    "djv",
    "epub",
    *ARCHIVE_EXTENSIONS,
)

# Маркер папки-книги: файл с таким именем в папке делает её одной книгой.
FOLDER_BOOK_MARKER = ".book"

# Маркер папки-серии: файл с таким именем объявляет папку серией книг.
# В отличие от .book, обход внутрь не прекращается (см. blib.catalog).
SERIES_MARKER = ".series"


def extension_of(filename: str) -> str:
    """Расширение без точки в нижнем регистре; пустая строка, если его нет."""
    return os.path.splitext(filename)[1][1:].lower()


def is_book_file(filename: str) -> bool:
    """Считать ли файл книгой по расширению."""
    return extension_of(filename) in BOOK_EXTENSIONS


def has_folder_book_marker(names: Iterable[str]) -> bool:
    """Есть ли среди имён содержимого папки маркер папки-книги ``.book``."""
    return any(name.lower() == FOLDER_BOOK_MARKER for name in names)


def has_series_marker(names: Iterable[str]) -> bool:
    """Есть ли среди имён содержимого папки маркер серии ``.series``."""
    return any(name.lower() == SERIES_MARKER for name in names)


def is_folder_book(folder) -> bool:
    """Помечена ли папка как одна книга: в ней лежит ``.book``.

    Недоступная папка просто не считается папкой-книгой: решение принимает
    обходчик, а вызывающий код получает ответ, а не исключение.
    """
    try:
        return has_folder_book_marker(os.listdir(folder))
    except OSError:
        return False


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


def _stem_without_archive(filename: str) -> str:
    """Имя без расширения; у архива отбрасывается и книжное расширение внутри.

    ``Book.fb2.zip`` → ``Book``: иначе слово ``fb2`` стало бы паттерном и
    размывало оценку похожести архивных книг.
    """
    stem, ext = os.path.splitext(filename)
    if ext[1:].lower() in ARCHIVE_EXTENSIONS:
        inner_stem, inner_ext = os.path.splitext(stem)
        if inner_ext[1:].lower() in BOOK_EXTENSIONS:
            return inner_stem
    return stem


def patterns_for(filename: str) -> list[str]:
    """Паттерны книги по имени файла.

    Если в имени нет ни одного разделителя (например, ``Book.pdf``),
    паттерном становится всё имя без расширения — так же, как делал
    ``collector`` при поиске дубликатов.
    """
    stem = _stem_without_archive(filename)
    patterns = list(get_patterns(stem, SEP_FOR_STAT))
    if patterns:
        return patterns
    return [stem] if stem else []


def patterns_for_folder(name: str) -> list[str]:
    """Паттерны папки-книги по имени папки.

    Расширение у папки не отбрасывается: точка в имени папки — часть названия
    (``Book.DigitalGraphics``), а не расширение файла.
    """
    patterns = list(get_patterns(name, SEP_FOR_STAT))
    return patterns or [name]
