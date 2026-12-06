"""REPL: ``calc``, ``many``, ``scan``, ``help``, ``quit``.

Повторяет цикл ``runner.execute_commands`` замороженного ``booklibrary``:
команда вводится в консоли, имя файла или папка берётся из буфера обмена,
пустой ввод повторяет прошлую команду. Ввод, вывод и буфер подставляются
параметрами — поэтому сценарий «ввод → вывод» проверяется тестами без
настоящей консоли и буфера обмена.

``scan`` отличается от ``many``: папку можно передать прямо в команде, а по
умолчанию проверяется служебная папка ``<корень>/_new``; результат — вердикт
по каждому файлу («уже есть», «похоже», «новое») и отчёт в ``_logs``.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Sequence

import pyperclip

from blib import news
from blib.library import Book
from blib.root import clean_path
from blib.similar import (
    DEFAULT_THRESHOLD,
    find_similar,
    format_match,
    scan_folder,
    write_similar_log,
)

# Сколько похожих книг показывать — как в старом runner.py: calc — 5, many — 4.
# Порог похожести — в blib.similar.
CALC_LIMIT = 5
MANY_LIMIT = 4

PROMPT = "blib> "
HELP_TEXT = """\
calc — сравнить имя файла из буфера обмена с каталогом;
many — сравнить книги папки из буфера обмена, отчёт в _logs/similar.log;
scan [ПАПКА] — проверить папку новинок (по умолчанию <корень>/_new), отчёт в
               _logs/new-books.log;
help — эта справка;
quit — выход."""


def _paste(paste: Callable[[], str], out: Callable[[str], None]) -> str | None:
    """Строка из буфера обмена; ``None``, если буфер пуст или недоступен."""
    try:
        text = paste() or ""
    except Exception as error:  # pyperclip падает, если буфер обмена недоступен
        out(f"Буфер обмена недоступен: {error}")
        return None
    text = str(text).strip()
    if not text:
        out("Буфер обмена пуст.")
        return None
    return text


def _run_calc(
    books: Sequence[Book],
    paste: Callable[[], str],
    out: Callable[[str], None],
    *,
    limit: int,
    threshold: int,
) -> None:
    filename = _paste(paste, out)
    if filename is None:
        return
    matches = find_similar(books, filename, limit=limit, threshold=threshold)
    if not matches:
        out(f"calc: похожих книг не найдено — {filename}")
        return
    out(f"calc: {filename}")
    for match in matches:
        out(format_match(match))


def _run_many(
    books: Sequence[Book],
    root,
    paste: Callable[[], str],
    out: Callable[[str], None],
    *,
    limit: int,
    threshold: int,
) -> None:
    pasted = _paste(paste, out)
    if pasted is None:
        return
    folder = clean_path(pasted)
    try:
        files = scan_folder(folder)
    except OSError as error:
        out(f"many: папка недоступна ({folder}): {error}")
        return
    entries = [
        (name, find_similar(books, name, limit=limit, threshold=threshold))
        for name in files
    ]
    try:
        path = write_similar_log(root, entries)
    except OSError as error:
        out(f"many: не удалось записать similar.log: {error}")
        return
    out(f"many: {folder} — книг в папке: {len(files)}, отчёт: {path}")


def _scan_folder(argument: str, root, out: Callable[[str], None]) -> str | None:
    """Папка для ``scan``: из команды, иначе ``<корень>/_new``; ``None`` — нет."""
    if argument:
        folder = clean_path(argument)
        if not folder:
            out("scan: пустой путь к папке.")
            return None
        if not os.path.isdir(folder):
            out(f"scan: папка не найдена: {folder}")
            return None
        return folder

    folder = os.fspath(os.path.join(os.fspath(root), news.DEFAULT_FOLDER_NAME))
    if not os.path.isdir(folder):
        out(f"scan: папки {folder} нет; укажите папку: scan <ПАПКА>")
        return None
    return folder


def _run_scan(
    books: Sequence[Book],
    root,
    argument: str,
    out: Callable[[str], None],
    *,
    already_threshold: int,
    similar_threshold: int,
) -> None:
    folder = _scan_folder(argument, root, out)
    if folder is None:
        return

    try:
        verdicts = news.classify(
            books,
            root,
            folder,
            already_threshold=already_threshold,
            similar_threshold=similar_threshold,
        )
    except OSError as error:
        out(f"scan: папка недоступна ({folder}): {error}")
        return

    if not verdicts:
        out(f"scan: {folder} — книжных файлов не найдено")
        return

    try:
        path = news.write_report(root, folder, verdicts, catalog_size=len(books))
    except OSError as error:
        out(f"scan: не удалось записать отчёт: {error}")
        return

    for line in news.format_summary(folder, verdicts, log_path=path):
        out(line)


def run(
    books: Sequence[Book],
    root,
    *,
    paste: Callable[[], str] | None = None,
    prompt: Callable[[str], str] | None = None,
    out: Callable[[str], None] | None = None,
    threshold: int = DEFAULT_THRESHOLD,
    calc_limit: int = CALC_LIMIT,
    many_limit: int = MANY_LIMIT,
    scan_already: int = news.ALREADY_THRESHOLD,
    scan_similar: int = news.SIMILAR_THRESHOLD,
) -> int:
    """Цикл команд; возвращает код выхода (0 — ``quit`` или конец ввода)."""
    paste = pyperclip.paste if paste is None else paste
    prompt = input if prompt is None else prompt
    out = print if out is None else out

    out("Введите команду: calc, many, scan, help или quit.")
    last_command: str | None = None
    while True:
        try:
            raw = prompt(PROMPT)
        except (EOFError, KeyboardInterrupt):
            out("")
            return 0

        line = raw.strip()
        if not line:
            if last_command is None:
                out("Пустой ввод: прошлой команды ещё нет. Введите help.")
                continue
            line = last_command

        parts = line.split(None, 1)
        name = parts[0].lower()
        argument = parts[1].strip() if len(parts) > 1 else ""

        if name == "quit":
            return 0
        if name == "help":
            out(HELP_TEXT)
            continue
        if name == "calc":
            last_command = line
            _run_calc(books, paste, out, limit=calc_limit, threshold=threshold)
            continue
        if name == "many":
            last_command = line
            _run_many(
                books, root, paste, out, limit=many_limit, threshold=threshold
            )
            continue
        if name == "scan":
            last_command = line
            _run_scan(
                books,
                root,
                argument,
                out,
                already_threshold=scan_already,
                similar_threshold=scan_similar,
            )
            continue
        out(f"Неизвестная команда: {line!r}. Введите help.")
