"""Похожесть книг по паттернам имени: ``calc`` и ``many``.

Формула повторяет замороженный ``collector.check_pattern``: доля паттернов
книги, найденных среди паттернов запроса, от максимума длин, в процентах::

    score = 100 * совпавшие_паттерны_книги / max(длина_книги, длина_запроса)

Решения по похожести — местные, поэтому живут здесь:

* сравнение без учёта регистра (``str.casefold``): имена на Windows
  регистронезависимы;
* из запроса берётся только имя файла (``os.path.basename``): папки — это
  разделы библиотеки, их слова не должны размывать оценку; расширение
  отбрасывает ``patterns_for``, как при сборе каталога;
* порог 60 %: одно общее слово в коротком имени даёт 33–50 % — это шум (на
  ручном прогоне «Мой комикс» находил «Мой Рагнарёк», а «Book» — «Book.DigitalGraphics»);
  осмысленное совпадение — не меньше двух общих слов из трёх (66 %); книги
  ниже порога не показываем;
* ``many`` и ``scan`` берут только книжные расширения — тот же список, что при
  сборе каталога, включая архивы (старый код брал все файлы, включая картинки);
* папка с маркером ``.book`` сравнивается по имени папки: это одна книга, а не
  её страницы; на конце имени стоит ``/``, чтобы в отчёте было видно папку;
* ``similar.log`` пишется в служебную подпапку ``_logs`` корня библиотеки;
  формат блока — как у старого ``runner.find_similar``. Служебные папки
  начинаются с ``_`` и не обходятся при сборе каталога.
"""

from __future__ import annotations

import os
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from blib.library import KIND_FOLDER, Book
from blib.names import is_book_file, is_folder_book, patterns_for

# Порог похожести: ниже него совпадение считается шумом (см. docstring модуля).
DEFAULT_THRESHOLD = 60

LOGS_DIR_NAME = "_logs"
SIMILAR_LOG_NAME = "similar.log"


@dataclass(frozen=True)
class Match:
    """Книга каталога и её похожесть на запрос в процентах."""

    book: Book
    score: int


def _folded(patterns: Iterable[str]) -> list[str]:
    return [pattern.casefold() for pattern in patterns]


@dataclass(frozen=True)
class PreparedBook:
    """Книга и её паттерны в нижнем регистре — для повторных поисков."""

    book: Book
    patterns: tuple[str, ...]


def prepare(books: Iterable[Book]) -> list[PreparedBook]:
    """Свернуть паттерны каталога один раз (``str.casefold``).

    Скан папки новинок ищет по всему каталогу для каждого файла; без этого
    паттерны всех книг сворачивались бы заново на каждый файл.
    """
    return [
        PreparedBook(book=book, patterns=tuple(_folded(book.patterns)))
        for book in books
    ]


def _score(book_patterns: Sequence[str], query_patterns: Sequence[str]) -> int:
    pat_len = max(len(book_patterns), len(query_patterns))
    if pat_len == 0:
        return 0
    matches = sum(1 for pattern in book_patterns if pattern in query_patterns)
    return int(100 * matches / pat_len)


def similarity(book_patterns: Sequence[str], query_patterns: Sequence[str]) -> int:
    """Похожесть паттернов книги на паттерны запроса, 0–100.

    Считаются именно паттерны книги, найденные в запросе (как ``check_pattern``
    старого ``collector``), поэтому оценка несимметрична. Дубликаты паттернов
    книги считаются по отдельности — так же, как в старом коде.
    """
    return _score(_folded(book_patterns), _folded(query_patterns))


def _basename(name: str) -> str:
    """Имя без папок; у папки-книги отбрасывается маркер ``/`` на конце."""
    text = str(name)
    return os.path.basename(text.rstrip("/\\"))


def find_similar_prepared(
    prepared: Sequence[PreparedBook],
    filename: str,
    *,
    limit: int,
    threshold: int = DEFAULT_THRESHOLD,
) -> list[Match]:
    """Как :func:`find_similar`, но по заранее свёрнутому каталогу."""
    query = _folded(patterns_for(_basename(filename)))
    if not query:
        return []
    # Match создаётся только для книг выше порога: иначе на каталоге в 18 тысяч
    # книг и папке в сотню файлов получаются миллионы лишних объектов.
    matches = []
    for item in prepared:
        score = _score(item.patterns, query)
        if score >= threshold:
            matches.append(Match(book=item.book, score=score))
    matches.sort(key=lambda match: match.score, reverse=True)
    return matches[:limit]


def find_similar(
    books: Iterable[Book],
    filename: str,
    *,
    limit: int,
    threshold: int = DEFAULT_THRESHOLD,
) -> list[Match]:
    """Похожие книги для имени файла (или пути), лучшие ``limit``.

    Из пути берётся только имя файла: папки — это разделы библиотеки, а не
    часть названия книги, иначе их слова размывали бы оценку. Сначала
    отбрасываются книги ниже ``threshold``, затем сортировка по убыванию
    оценки; при равенстве сохраняется порядок каталога.
    """
    return find_similar_prepared(
        prepare(books), filename, limit=limit, threshold=threshold
    )


def format_match(match: Match) -> str:
    """Строка результата: оценка, имя книги, путь от корня.

    У папки-книги путь печатается с ``/`` на конце — так же, как в
    ``library.log``: видно, что это папка, а не файл.
    """
    path = match.book.path
    if match.book.kind == KIND_FOLDER and not path.endswith("/"):
        path += "/"
    return f"{match.score:>3}%  {match.book.name}  [{path}]"


def scan_folder(path) -> list[str]:
    """Книжные файлы папки без рекурсии, в устойчивом порядке.

    Старый ``collector.get_filenames`` брал все файлы; здесь тот же список
    книжных расширений, что и при сборе каталога, включая архивы. Папки с
    маркером ``.book`` возвращаются как одна книга — имя с ``/`` на конце.
    """
    folder = Path(path)
    names: list[str] = []
    for entry in folder.iterdir():
        if entry.is_file():
            if is_book_file(entry.name):
                names.append(entry.name)
        elif entry.is_dir() and is_folder_book(entry):
            names.append(entry.name + "/")
    return sorted(names, key=lambda name: (name.casefold(), name))


def similar_log_path(root) -> Path:
    """Путь к ``similar.log``: служебная подпапка ``_logs`` в корне библиотеки."""
    return Path(root) / LOGS_DIR_NAME / SIMILAR_LOG_NAME


def write_similar_log(root, entries: Iterable[tuple[str, Sequence[Match]]]) -> Path:
    """Записать ``similar.log``: блок на каждый файл папки.

    Формат блока — как в старом ``runner.find_similar``: имя файла, линия из
    двадцати дефисов, затем строки результатов; блоки разделены пустой строкой.
    """
    path = similar_log_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)

    blocks: list[str] = []
    for filename, matches in entries:
        lines = [format_match(match) for match in matches]
        body = "\n".join(lines) if lines else "(нет совпадений выше порога)"
        blocks.append(f"{filename}\n{'-' * 20}\n{body}")

    with open(path, "w", encoding="utf-8", newline="\n") as log:
        if blocks:
            log.write("\n\n".join(blocks) + "\n")
    return path
