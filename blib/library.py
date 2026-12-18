"""Модель книги и формат ``library.log``.

Формат — как в замороженном ``booklibrary``: одна строка на книгу, поля
через ``;``::

    id;name;patterns;path;author

Паттерны внутри поля перечисляются через ``,``. Поскольку ``;`` и ``,`` могут
встречаться в именах файлов, поля при записи экранируются обратной косой
чертой (``\\;``, ``\\,``) и разэкранируются при чтении. Старые логи без
экранирования читаются как раньше: последовательностей ``\\;`` и ``\\,``
в путях Windows не бывает.

Папка-книга отличается от файла по пути: путь папки-книги записывается с ``/``
на конце (``Комиксы\\Carrie/``). Слэш выбран потому, что обратная косая черта
перед разделителем полей выглядела бы как экранированный ``;``. У файлов путь
на ``/`` не кончается, поэтому старые логи читаются без изменений.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

LOG_NAME = "library.log"

# Вид книги: файл на диске или папка, помеченная ``.book`` (см. ADR-003).
KIND_FILE = "file"
KIND_FOLDER = "folder"

# Признак папки-книги в поле пути: ``Комиксы\\Carrie/``.
FOLDER_PATH_MARK = "/"

_FIELD_SEP = ";"
_PATTERN_SEP = ","
_ESCAPE = "\\"


class LibraryFormatError(ValueError):
    """Строку ``library.log`` не удалось разобрать."""


@dataclass
class Book:
    """Книга каталога: имя, паттерны, путь относительно корня и вид.

    ``kind`` — :data:`KIND_FILE` для файла или :data:`KIND_FOLDER` для
    папки-книги. По умолчанию файл: так читаются старые логи и так книгу
    строит сбор каталога.
    """

    id: int
    name: str
    patterns: list[str] = field(default_factory=list)
    path: str = ""
    author: str = ""
    kind: str = KIND_FILE


def log_path(root) -> Path:
    """Путь к ``library.log`` в корне библиотеки."""
    return Path(root) / LOG_NAME


def _escape(value: str) -> str:
    return value.replace(_FIELD_SEP, _ESCAPE + _FIELD_SEP).replace(
        _PATTERN_SEP, _ESCAPE + _PATTERN_SEP
    )


def _unescape(value: str) -> str:
    return value.replace(_ESCAPE + _FIELD_SEP, _FIELD_SEP).replace(
        _ESCAPE + _PATTERN_SEP, _PATTERN_SEP
    )


def _split_escaped(value: str, separator: str) -> list[str]:
    """Разделить строку по ``separator``, не трогая ``\\;`` и ``\\,``."""
    parts: list[str] = []
    current: list[str] = []
    index = 0
    while index < len(value):
        char = value[index]
        if (
            char == _ESCAPE
            and index + 1 < len(value)
            and value[index + 1] in (_FIELD_SEP, _PATTERN_SEP)
        ):
            current.append(value[index : index + 2])
            index += 2
            continue
        if char == separator:
            parts.append("".join(current))
            current = []
            index += 1
            continue
        current.append(char)
        index += 1
    parts.append("".join(current))
    return parts


def serialize(book: Book) -> str:
    """Строка ``library.log`` для одной книги (без перевода строки)."""
    path = book.path
    if book.kind == KIND_FOLDER and not path.endswith(FOLDER_PATH_MARK):
        path += FOLDER_PATH_MARK
    return _FIELD_SEP.join(
        (
            str(book.id),
            _escape(book.name),
            _PATTERN_SEP.join(_escape(pattern) for pattern in book.patterns),
            _escape(path),
            _escape(book.author),
        )
    )


def parse(line: str, line_no: int | None = None) -> Book:
    """Разобрать строку ``library.log`` в :class:`Book`."""
    fields = _split_escaped(line, _FIELD_SEP)
    where = f"library.log: строка {line_no}" if line_no is not None else "library.log"
    if len(fields) != 5:
        raise LibraryFormatError(
            f"{where}: ожидалось 5 полей через «{_FIELD_SEP}», получено {len(fields)}"
        )

    raw_id, raw_name, raw_patterns, raw_path, raw_author = fields
    try:
        book_id = int(raw_id)
    except ValueError as error:
        raise LibraryFormatError(
            f"{where}: id должен быть числом, получено «{raw_id}»"
        ) from error

    patterns = (
        []
        if raw_patterns == ""
        else [
            _unescape(pattern)
            for pattern in _split_escaped(raw_patterns, _PATTERN_SEP)
        ]
    )
    path = _unescape(raw_path)
    kind = KIND_FILE
    if path.endswith(FOLDER_PATH_MARK):
        path = path[: -len(FOLDER_PATH_MARK)]
        kind = KIND_FOLDER
    return Book(
        id=book_id,
        name=_unescape(raw_name),
        patterns=patterns,
        path=path,
        author=_unescape(raw_author),
        kind=kind,
    )


def load_log(root, on_error: Callable[[str], None] | None = None) -> list[Book]:
    """Прочитать ``library.log`` из корня библиотеки.

    Битые строки не прерывают чтение: сообщение уходит в ``on_error``, а если
    он не задан — в stderr.
    """
    path = log_path(root)
    books: list[Book] = []
    with open(path, "r", encoding="utf-8-sig", newline="") as log:
        for line_no, raw_line in enumerate(log, start=1):
            line = raw_line.rstrip("\r\n")
            if not line.strip():
                continue
            try:
                books.append(parse(line, line_no=line_no))
            except LibraryFormatError as error:
                if on_error is None:
                    print(str(error), file=sys.stderr)
                else:
                    on_error(str(error))
    return books


def save_log(root, books: list[Book]) -> Path:
    """Записать каталог в ``library.log`` корня библиотеки."""
    path = log_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as log:
        for book in books:
            log.write(serialize(book) + "\n")
    return path


@dataclass(frozen=True)
class LogAnalysis:
    """Разбор ``library.log`` для ``status``: записи, папки-книги, битые строки."""

    exists: bool
    books: tuple[Book, ...] = ()
    broken: int = 0


def analyze_log(root) -> LogAnalysis:
    """Прочитать ``library.log`` для сверки с базой.

    Файл — не источник, а экспорт ``files``: здесь он только читается. Битые
    строки не печатаются, а считаются; отсутствие файла — ``exists=False``.
    """
    if not log_path(root).exists():
        return LogAnalysis(exists=False)
    errors: list[str] = []
    books = load_log(root, on_error=errors.append)
    return LogAnalysis(exists=True, books=tuple(books), broken=len(errors))
