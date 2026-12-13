"""Папка новинок: что из неё уже есть в каталоге, а что новое.

``scan`` проверяет внешнюю папку (кипу книг, принесённую мимо библиотеки)
против уже загруженного каталога и ничего не меняет: ни ``library.log``, ни
файлы на диске. Решения по проверке — местные, поэтому живут здесь:

* три категории: «уже есть» (оценка ≥ 90 %), «похоже» (60–89 %), «новое»
  (< 60 %). Совпадения ниже 60 % не показываем: одно общее слово (год,
  «мой») даёт 33–50 % — это шум (порог тот же, что в ``blib.similar``);
* точное совпадение пути или имени с книгой каталога — «уже есть» без счёта:
  так виден файл, который уже лежит в библиотеке, в том числе через старый
  ``library.log`` с абсолютными путями (путь книги склеивается с корнем,
  абсолютный путь остаётся абсолютным);
* папка по умолчанию — ``<корень>/_new``: служебные папки начинаются с ``_``,
  и ``blib.catalog`` их не обходит, поэтому книги из ``_new`` не попадают в
  каталог при его сборке;
* обход рекурсивный: кипа приходит с подпапками;
* папка с маркером ``.book`` — одна находка: сравнивается её имя, а её
  содержимое (страницы комикса, главы html-книги) не перебирается;
* отчёт — ``<корень>/_logs/new-books.log``: блок на находку (как
  ``similar.log``) и секция «НОВЫЕ» со списком путей; у папки-книги путь
  кончается на ``/``.
"""

from __future__ import annotations

import os
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from blib.library import Book
from blib.names import has_folder_book_marker, is_book_file
from blib.similar import (
    LOGS_DIR_NAME,
    Match,
    find_similar_prepared,
    format_match,
    prepare,
)

# Пороги скана: «уже есть» от 90 %, «похоже» от 60 %; ниже — не показываем.
ALREADY_THRESHOLD = 90
SIMILAR_THRESHOLD = 60

# Папка новинок по умолчанию и имя отчёта (в служебной папке ``_logs``).
DEFAULT_FOLDER_NAME = "_new"
NEW_BOOKS_LOG_NAME = "new-books.log"

# Сколько совпадений писать в отчёт на файл и сколько строк каждой категории
# показывать в консоли (полный список — в отчёте).
TOP_MATCHES = 3
SHOW_LIMIT = 20

CATEGORY_ALREADY = "already"
CATEGORY_SIMILAR = "similar"
CATEGORY_NEW = "new"

CATEGORY_TITLES = {
    CATEGORY_ALREADY: "УЖЕ ЕСТЬ",
    CATEGORY_SIMILAR: "ПОХОЖЕ",
    CATEGORY_NEW: "НОВЫЕ",
}


@dataclass(frozen=True)
class Verdict:
    """Результат проверки одного файла папки новинок."""

    relative: str
    """Путь файла относительно папки новинок."""

    category: str
    """``already``, ``similar`` или ``new`` (см. константы модуля)."""

    matches: tuple[Match, ...] = ()
    """Лучшие книги каталога; пусто у «нового»."""

    exact: bool = False
    """Совпал путь или имя файла — это та же книга, без счёта похожести."""


def _normalized(path) -> str:
    """Путь для сравнения: абсолютный, без учёта регистра (Windows)."""
    return os.path.normcase(os.path.abspath(os.fspath(path)))


def book_files(folder) -> list[tuple[Path, str]]:
    """Книжные файлы папки рекурсивно: ``(путь, путь относительно папки)``.

    Порядок устойчивый: по пути относительно папки без учёта регистра.
    Не-книжные расширения пропускаются — тот же список, что при сборе
    каталога, включая архивы. Папка с маркером ``.book`` даёт одну запись:
    путь относительно папки кончается на ``/``, внутрь не идём.
    """
    base = Path(folder)
    found: list[tuple[Path, str]] = []
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames.sort(key=lambda name: (name.casefold(), name))
        current = Path(dirpath)
        if current != base and has_folder_book_marker(filenames):
            relative = str(current.relative_to(base)) + "/"
            found.append((current, relative))
            dirnames[:] = []
            continue
        for name in sorted(filenames, key=lambda item: (item.casefold(), item)):
            if is_book_file(name):
                path = current / name
                found.append((path, str(path.relative_to(base))))
    found.sort(key=lambda item: (item[1].casefold(), item[1]))
    return found


def _catalog_index(
    books: Iterable[Book], root
) -> tuple[dict[str, Book], dict[str, Book]]:
    """Индексы каталога по абсолютному пути и по имени файла."""
    by_path: dict[str, Book] = {}
    by_name: dict[str, Book] = {}
    for book in books:
        by_name.setdefault(book.name.casefold(), book)
        if book.path:
            # Абсолютный путь старого лога ``os.path.join`` не меняет.
            by_path.setdefault(
                _normalized(os.path.join(os.fspath(root), book.path)), book
            )
    return by_path, by_name


def classify(
    books: Sequence[Book],
    root,
    folder,
    *,
    already_threshold: int = ALREADY_THRESHOLD,
    similar_threshold: int = SIMILAR_THRESHOLD,
    limit: int = TOP_MATCHES,
) -> list[Verdict]:
    """Проверить книжные файлы папки против каталога.

    Файл, чей путь или имя совпали с книгой каталога, — «уже есть» (``exact``).
    Иначе берутся лучшие совпадения выше ``similar_threshold``: оценка не ниже
    ``already_threshold`` — «уже есть», ниже — «похоже»; нет совпадений —
    «новое».
    """
    by_path, by_name = _catalog_index(books, root)
    prepared = prepare(books)
    verdicts: list[Verdict] = []

    for path, relative in book_files(folder):
        exact_book = by_path.get(_normalized(path)) or by_name.get(
            path.name.casefold()
        )
        if exact_book is not None:
            verdicts.append(
                Verdict(
                    relative=relative,
                    category=CATEGORY_ALREADY,
                    matches=(Match(book=exact_book, score=100),),
                    exact=True,
                )
            )
            continue

        matches = tuple(
            find_similar_prepared(
                prepared, path.name, limit=limit, threshold=similar_threshold
            )
        )
        if not matches:
            verdicts.append(Verdict(relative=relative, category=CATEGORY_NEW))
            continue
        category = (
            CATEGORY_ALREADY
            if matches[0].score >= already_threshold
            else CATEGORY_SIMILAR
        )
        verdicts.append(
            Verdict(relative=relative, category=category, matches=matches)
        )

    return verdicts


def new_books_log_path(root) -> Path:
    """Путь к ``new-books.log``: служебная подпапка ``_logs``."""
    return Path(root) / LOGS_DIR_NAME / NEW_BOOKS_LOG_NAME


def _group(verdicts: Iterable[Verdict], category: str) -> list[Verdict]:
    return [verdict for verdict in verdicts if verdict.category == category]


def _block(verdict: Verdict) -> str:
    """Блок отчёта: путь относительно папки, черта, совпадения."""
    lines = [verdict.relative, "-" * 20]
    if verdict.exact:
        lines.append("(тот же файл — точное совпадение с каталогом)")
    elif verdict.matches:
        lines.extend(format_match(match) for match in verdict.matches)
    return "\n".join(lines)


def write_report(
    root, folder, verdicts: Sequence[Verdict], *, catalog_size: int
) -> Path:
    """Записать отчёт ``_logs/new-books.log`` и вернуть его путь.

    Сводка, блоки «уже есть» и «похоже» (как в ``similar.log``) и список
    относительных путей новых файлов — по нему удобно проходить при раскладке.
    """
    path = new_books_log_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)

    already = _group(verdicts, CATEGORY_ALREADY)
    similar = _group(verdicts, CATEGORY_SIMILAR)
    new = _group(verdicts, CATEGORY_NEW)

    lines = [
        f"папка: {folder}",
        f"каталог: {root} — книг: {catalog_size}",
        f"уже есть: {len(already)}   похоже: {len(similar)}   новое: {len(new)}",
    ]
    for category, group in (
        (CATEGORY_ALREADY, already),
        (CATEGORY_SIMILAR, similar),
    ):
        lines.extend(["", f"## {CATEGORY_TITLES[category]}", ""])
        if group:
            lines.append("\n\n".join(_block(verdict) for verdict in group))
        else:
            lines.append("(нет)")

    lines.extend(["", "## НОВЫЕ", ""])
    lines.append("\n".join(verdict.relative for verdict in new) if new else "(нет)")

    with open(path, "w", encoding="utf-8", newline="\n") as log:
        log.write("\n".join(lines) + "\n")
    return path


def format_verdict(verdict: Verdict) -> str:
    """Строка консоли для найденной книги или для нового файла."""
    if not verdict.matches:
        return f"  {verdict.relative}"
    line = format_match(verdict.matches[0])
    if verdict.exact:
        line += "  (тот же файл)"
    return f"  {line}"


def format_summary(
    folder,
    verdicts: Sequence[Verdict],
    *,
    log_path: Path | None = None,
    show_limit: int = SHOW_LIMIT,
) -> list[str]:
    """Строки сводки для консоли; полные списки — в отчёте."""
    already = _group(verdicts, CATEGORY_ALREADY)
    similar = _group(verdicts, CATEGORY_SIMILAR)
    new = _group(verdicts, CATEGORY_NEW)

    lines = [
        f"scan: {folder} — книг: {len(verdicts)}",
        f"уже есть: {len(already)}, похоже: {len(similar)}, новое: {len(new)}",
    ]

    for title, group in (
        ("уже есть:", already),
        ("похоже (проверить глазами):", similar),
    ):
        if not group:
            continue
        lines.append(title)
        lines.extend(format_verdict(verdict) for verdict in group[:show_limit])
        if len(group) > show_limit:
            lines.append(f"  …и ещё {len(group) - show_limit} — в отчёте")

    if new:
        lines.append(f"новое ({len(new)}):")
        lines.extend(f"  {verdict.relative}" for verdict in new[:show_limit])
        if len(new) > show_limit:
            lines.append(f"  …и ещё {len(new) - show_limit} — в отчёте")

    if log_path is not None:
        lines.append(f"отчёт: {log_path}")
    return lines
