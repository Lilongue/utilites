"""REPL: ``calc``, ``many``, ``help``, ``quit``.

Повторяет цикл ``runner.execute_commands`` замороженного ``booklibrary``:
команда вводится в консоли, имя файла или папка берётся из буфера обмена,
пустой ввод повторяет прошлую команду. Ввод, вывод и буфер подставляются
параметрами — поэтому сценарий «ввод → вывод» проверяется тестами без
настоящей консоли и буфера обмена.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

import pyperclip

from blib.library import Book
from blib.root import clean_path
from blib.similar import (
    DEFAULT_THRESHOLD,
    find_similar,
    format_match,
    scan_folder,
    write_similar_log,
)

# Сколько похожих книг показывать — как в старом runner.py (calc — 5, many — 4;
# в плане сессии для many ошибочно стояло 3). Порог похожести — в blib.similar.
CALC_LIMIT = 5
MANY_LIMIT = 4

PROMPT = "blib> "
HELP_TEXT = """\
calc — сравнить имя файла из буфера обмена с каталогом;
many — сравнить книги папки из буфера обмена, отчёт в logs/similar.log;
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
) -> int:
    """Цикл команд; возвращает код выхода (0 — ``quit`` или конец ввода)."""
    paste = pyperclip.paste if paste is None else paste
    prompt = input if prompt is None else prompt
    out = print if out is None else out

    out("Введите команду: calc, many, help или quit.")
    last_command: str | None = None
    while True:
        try:
            raw = prompt(PROMPT)
        except (EOFError, KeyboardInterrupt):
            out("")
            return 0

        command = raw.strip().lower()
        if not command:
            if last_command is None:
                out("Пустой ввод: прошлой команды ещё нет. Введите help.")
                continue
            command = last_command

        name = command.split()[0]
        if name == "quit":
            return 0
        if name == "help":
            out(HELP_TEXT)
            continue
        if name == "calc":
            last_command = command
            _run_calc(books, paste, out, limit=calc_limit, threshold=threshold)
            continue
        if name == "many":
            last_command = command
            _run_many(
                books, root, paste, out, limit=many_limit, threshold=threshold
            )
            continue
        out(f"Неизвестная команда: {command!r}. Введите help.")
