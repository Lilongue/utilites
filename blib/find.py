"""Поиск по каталогу и открытие результата (шаги 4–5 этапа 1).

``find <текст>`` ищет подстроку без учёта регистра по ``files.name`` и
``files.path``, а также по ``books.title`` и ``books.author``. Запрос ищется и в
исходном, и в транслитерированном виде (см. :mod:`blib.translit`): так «книга»
находит ``kniga_avtor.pdf``, а «kniga» — файл с кириллическим именем.

Результат нумеруется; строка — имя/название, автор (если файл связан с книгой
или это книга), раздел (путь). Выдача ограничена лимитом; при превышении
показывается «и ещё N». Пустой результат — «не найдено».

Книга из ``books`` показывается отдельным результатом только когда её файлы не
попали в выдачу: у файла, связанного с книгой, автор книги уже стоит в строке,
и показывать рядом ещё и саму книгу значило бы дублировать её. Книга без файла
(бумажная) видна именно так — как результат с ``kind == "book"``.

``open <номер>`` открывает результат предыдущего ``find``: файл — приложением
по умолчанию, папку-книгу — папкой, книгу без файла — сообщением. Открытие —
``os.startfile``; при ошибке (нет ассоциации, файл исчез) — понятное сообщение.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from blib import db
from blib.db import KIND_FILE, KIND_FOLDER
from blib.translit import variants

# Книга из таблицы books (не файл на диске и не папка-книга).
KIND_BOOK = "book"

# Сколько результатов показывать по умолчанию (решение сессии 4).
FIND_LIMIT = 10

# Открытие по умолчанию: os.startfile открывает файл приложением по умолчанию,
# а папку — в Проводнике.
_DEFAULT_OPENER: Callable[[str], None] = os.startfile


@dataclass(frozen=True)
class Result:
    """Один результат ``find``: имя/название, автор, раздел и что открывать."""

    name: str
    """Имя файла/папки-книги или название книги (без ``/`` на конце)."""

    author: str = ""
    """Автор: у файла — из связанной книги, у книги — её поле."""

    section: str = ""
    """Раздел: у файла — папки пути, у книги — её поле ``section``."""

    path: str = ""
    """Путь относительно корня для открытия; пусто у книги без файла."""

    kind: str = KIND_FILE
    """``file``, ``folder`` или ``book`` (см. константы модуля и ``blib.db``)."""


def _matches(needles: Sequence[str], *fields: str) -> bool:
    """Есть ли среди ``fields`` поле, содержащее хотя бы один из ``needles``."""
    folded_fields = [field.casefold() for field in fields]
    return any(
        needle in field for needle in needles for field in folded_fields
    )


def _section_of(path: str) -> str:
    """Раздел по пути: родительские папки; корень — пустая строка."""
    return os.path.dirname(path)


def _sort_key(result: Result) -> tuple[str, str, str, str]:
    """Устойчивый порядок: имя, затем путь — без учёта регистра (решение сессии 4)."""
    return (
        result.name.casefold(),
        result.name,
        result.path.casefold(),
        result.path,
    )


def search(root, query: str, *, limit: int = FIND_LIMIT) -> tuple[list[Result], int]:
    """Найти книги и файлы по запросу; вернуть ``(результаты, всего)``.

    ``результаты`` обрезаны до ``limit``, ``всего`` — полное число совпадений
    до обрезки. База только читается: ``find`` ничего не меняет.
    """
    needles = variants(query.strip())
    if not needles:
        return [], 0

    conn = db.open_db(root)
    try:
        files = db.read_files(conn)
        books = db.read_books(conn)
        links = db.read_book_files(conn)
    finally:
        conn.close()

    authors_by_id = {book.id: book.author for book in books}
    link_author = {
        path: authors_by_id.get(book_id, "")
        for book_id, path in links
    }
    link_paths: dict[int, list[str]] = {}
    for book_id, path in links:
        link_paths.setdefault(book_id, []).append(path)

    results: list[Result] = []
    matched_file_paths: set[str] = set()
    for record in files:
        if not _matches(needles, record.name, record.path):
            continue
        matched_file_paths.add(record.path)
        results.append(
            Result(
                name=record.name,
                author=link_author.get(record.path, ""),
                section=_section_of(record.path),
                path=record.path,
                kind=record.kind,
            )
        )

    for book in books:
        if not _matches(needles, book.title, book.author):
            continue
        paths = link_paths.get(book.id, [])
        if any(path in matched_file_paths for path in paths):
            # Книга уже показана своим файлом: её автор подставлен в строку файла.
            continue
        results.append(
            Result(
                name=book.title,
                author=book.author,
                section=book.section,
                path=paths[0] if paths else "",
                kind=KIND_BOOK,
            )
        )

    results.sort(key=_sort_key)
    total = len(results)
    return results[:limit], total


def format_result(number: int, result: Result) -> str:
    """Строка результата: номер, имя/название, автор, раздел.

    У папки-книги к имени добавляется ``/`` — как в ``library.log``. Автор
    отделяется тире, раздел берётся в квадратные скобки.
    """
    name = result.name
    if result.kind == KIND_FOLDER:
        name += "/"
    line = f"{number:>2}. {name}"
    if result.author:
        line += f" — {result.author}"
    if result.section:
        line += f" [{result.section}]"
    return "  " + line


def format_results(results: Sequence[Result], total: int) -> list[str]:
    """Строки списка результатов; при обрезке — пометка «и ещё N»."""
    lines = [format_result(index + 1, result) for index, result in enumerate(results)]
    if total > len(results):
        lines.append(f"  …и ещё {total - len(results)}")
    return lines


def open_target(root, result: Result, *, opener=None) -> str | None:
    """Открыть результат; вернуть сообщение, если открыть нельзя (иначе ``None``).

    Книга без файла даёт сообщение «книга без файла». Ошибка открытия (нет
    ассоциации, файл исчез) — тоже сообщение, а не исключение.
    """
    if not result.path:
        return f"книга без файла: {result.name}"
    opener = _DEFAULT_OPENER if opener is None else opener
    target = Path(os.fspath(root)) / result.path
    try:
        opener(os.fspath(target))
    except OSError as error:
        return f"не удалось открыть {result.path}: {error}"
    return None
