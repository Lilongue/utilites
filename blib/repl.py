"""REPL: ``calc``, ``many``, ``scan``, ``clean``, ``status``, ``rebuild``, ``find``, ``open``, ``help``, ``quit``.

Повторяет цикл ``runner.execute_commands`` замороженного ``booklibrary``:
команда вводится в консоли, имя файла или папка берётся из буфера обмена,
пустой ввод повторяет прошлую команду. Ввод, вывод и буфер подставляются
параметрами — поэтому сценарий «ввод → вывод» проверяется тестами без
настоящей консоли и буфера обмена.

``scan`` отличается от ``many``: папку можно передать прямо в команде, а по
умолчанию проверяется служебная папка ``<корень>/_new``; обход рекурсивный (с
подпапками), результат — вердикт по каждому файлу («уже есть», «похоже»,
«новое») и отчёт в ``_logs``. ``many`` смотрит только файлы верхнего уровня
папки и показывает в консоли лишь счётчик — полный список в ``similar.log``.

``clean`` — та же очистка имён, что в ``blib.sanitizer``, но из REPL и только
по корню библиотеки: без ``apply`` — сухой прогон, с ``apply`` — переименование
после подтверждения. Служебные имена (``_new``, ``_logs``, ``.book``) не
трогаются, а после переименования каталог пересобирается, чтобы ``calc`` и
``scan`` видели новые пути.

``status`` — точка правды о базе: корень, путь к ``_booklibrary/library.db``,
версия схемы, число файлов, книг и серий, разбор ``library.log`` и сверка его
с базой (индикатор расхождения); при первом вызове создаёт базу.

``rebuild`` перестраивает производный каталог: собирает его в памяти, сохраняет
в ``files`` и экспортирует в ``library.log``; ``books`` и ``book_files`` не
трогает. Новый список сразу становится каталогом текущей сессии REPL.

``find`` ищет по базе (``files`` и ``books``, см. :mod:`blib.find`) и запоминает
результаты; ``open <номер>`` открывает результат предыдущего ``find``. Поиск
работает по базе, а не по ``library.log``, поэтому до ``rebuild`` он видит
пустой каталог.
"""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Callable, Sequence

import pyperclip

from blib import db, find, news, sanitizer
from blib.catalog import collect_books, collect_catalog
from blib.library import (
    KIND_FOLDER,
    Book,
    analyze_log,
    log_path,
    save_log,
)
from blib.rebuild import rebuild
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

# Сколько примеров переименований показывать в консоли (полный план — в CSV).
CLEAN_SHOW = 20

PROMPT = "blib> "
HELP_TEXT = """\
calc — сравнить имя файла из буфера обмена с каталогом;
many — для каждой книги папки из буфера обмена показать похожие книги
       каталога (порог 60 %, до 4 на файл); подпапки не читаются, в консоли —
       только счётчик, полный отчёт — в _logs/similar.log;
scan [ПАПКА] — разобрать папку новинок рекурсивно (с подпапками) на «уже есть»
       (от 90 %), «похоже» (60–89 %) и «новое»; по умолчанию <корень>/_new,
       отчёт — в _logs/new-books.log;
clean [dirs] [apply] — почистить имена в корне библиотеки: без apply — сухой
       прогон, с apply — переименовать (спросит подтверждение); dirs — вместе
       с папками; отчёт — в _logs/rename_log_<дата>.csv;
status — корень, путь к базе _booklibrary\\library.db, версия схемы, число
       файлов, книг и серий, разбор library.log и сверка его с базой;
rebuild — перестроить каталог по диску: обновить files в базе и заново
       экспортировать library.log; книги и связи не трогает;
find <текст> — искать по имени и пути файлов, по названию и автору книг
       (без учёта регистра, с транслитерацией рус/лат); до 10 результатов;
open <номер> — открыть результат последнего find: файл — приложением по
       умолчанию, папку-книгу — папкой, книгу без файла — сообщением;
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


def _parse_clean(argument: str) -> tuple[bool, bool] | None:
    """Флаги ``dirs`` и ``apply`` команды ``clean``; ``None`` — лишний токен."""
    dirs = apply = False
    for token in argument.split():
        word = token.lower()
        if word == "dirs":
            dirs = True
        elif word == "apply":
            apply = True
        else:
            return None
    return dirs, apply


def _clean_examples(plan: Sequence[tuple[str, str, bool]]) -> list[str]:
    """Примеры плана: не больше :data:`CLEAN_SHOW` объектов."""
    lines: list[str] = []
    for old_path, new_path, is_dir in plan[:CLEAN_SHOW]:
        mark = "[папка]" if is_dir else "[файл]"
        lines.append(f"  {mark} {os.path.basename(old_path)}")
        lines.append(f"       -> {os.path.basename(new_path)}")
    return lines


def _run_clean(
    root,
    argument: str,
    prompt: Callable[[str], str],
    out: Callable[[str], None],
) -> list[Book] | None:
    """``clean [dirs] [apply]``: очистка имён корня библиотеки.

    Без ``apply`` — сухой прогон: пишет CSV-план и ничего не меняет. С
    ``apply`` спрашивает подтверждение, переименовывает и пересобирает
    ``library.log``; возвращает новый каталог для следующих команд (``None``,
    если ничего не менялось).
    """
    flags = _parse_clean(argument)
    if flags is None:
        out("clean: лишний аргумент; можно: clean [dirs] [apply].")
        return None
    dirs, apply = flags

    plan, _, total, skipped, folder_books = sanitizer.build_plan(os.fspath(root), dirs)
    out(f"clean: {root} — объектов: {total}, к переименованию: {len(plan)}")
    if folder_books:
        out(f"папки-книги: {len(folder_books)} — содержимое не трогаем")
    if skipped:
        shown = ", ".join(
            os.path.relpath(path, os.fspath(root)) for path in skipped[:5]
        )
        more = f" и ещё {len(skipped) - 5}" if len(skipped) > 5 else ""
        out(f"служебные имена: {len(skipped)} — не трогаем: {shown}{more}")
    if not plan:
        out("clean: переименовывать нечего.")
        return None

    for line in _clean_examples(plan):
        out(line)
    if len(plan) > CLEAN_SHOW:
        out(f"  …и ещё {len(plan) - CLEAN_SHOW} — полный список в отчёте")

    if not apply:
        try:
            path = sanitizer.write_plan_log(
                sanitizer.default_log_path(root), plan
            )
        except OSError as error:
            out(f"clean: не удалось записать отчёт: {error}")
        else:
            out(f"отчёт: {path}")
        out("сухой прогон: ничего не изменено; переименовать — clean apply")
        return None

    try:
        answer = prompt(f"Переименовать, объектов {len(plan)}? [y/N] ")
    except (EOFError, KeyboardInterrupt):
        out("")
        out("clean: отменено, ничего не изменено.")
        return None
    if answer.strip().lower() not in ("y", "yes", "д", "да"):
        out("clean: отменено, ничего не изменено.")
        return None

    done, failed = sanitizer.apply_plan(plan)
    statuses = {old_path: "ok" for old_path, _ in done}
    statuses.update(
        {old_path: f"ошибка: {error}" for old_path, _, error in failed}
    )
    try:
        path = sanitizer.write_plan_log(
            sanitizer.default_log_path(root), plan, statuses
        )
    except OSError as error:
        out(f"clean: не удалось записать отчёт: {error}")
    else:
        out(f"отчёт: {path}")

    out(f"clean: переименовано: {len(done)}, ошибок: {len(failed)}")
    for old_path, new_path, error in failed[:CLEAN_SHOW]:
        out(f"  ОШИБКА: {old_path} -> {new_path}: {error}")

    try:
        books = collect_books(root)
        save_log(root, books)
    except OSError as error:
        out(f"clean: не удалось пересобрать library.log: {error}")
        return None
    out(f"library.log пересобран: книг {len(books)}")
    return books


def _run_status(root, out: Callable[[str], None]) -> None:
    """``status``: база, версия схемы, счётчики, анализ и сверка ``library.log``."""
    try:
        conn = db.open_db(root)
    except db.DatabaseError as error:
        out(f"status: {error}")
        return
    try:
        version = db.schema_version(conn)
        total = db.counts(conn)
        db_keys = {(record.path, record.kind) for record in db.read_files(conn)}
    finally:
        conn.close()

    try:
        series_count = len(collect_catalog(root).series)
    except OSError:
        series_count = 0

    out(f"status: {root}")
    out(f"  база:        {db.db_path(root)}")
    out(f"  схема:       v{version}")
    out(f"  файлов:      {total.files}")
    out(f"  книг:        {total.books}")
    out(f"  серий:       {series_count} (только в памяти)")

    try:
        analysis = analyze_log(root)
    except (OSError, UnicodeDecodeError) as error:
        out(f"  library.log: ошибка чтения: {error}")
        out("  сверка:      не проводится — library.log не прочитан")
        return
    if not analysis.exists:
        out(f"  library.log: нет ({log_path(root)})")
        out("  сверка:      не проводится — library.log отсутствует")
        return

    folders = sum(1 for book in analysis.books if book.kind == KIND_FOLDER)
    log_keys = {(book.path, book.kind) for book in analysis.books}
    only_log = log_keys - db_keys
    only_db = db_keys - log_keys
    duplicates = len(analysis.books) - len(log_keys)
    out(
        f"  library.log: {log_path(root)} — записей: {len(analysis.books)}, "
        f"папок-книг: {folders}, битых строк: {analysis.broken}"
    )
    if not only_log and not only_db and duplicates == 0:
        out(f"  сверка:      совпадает (записей: {len(log_keys)})")
        return
    excess = len(only_log) + len(only_db) + duplicates
    out(
        f"  сверка:      расхождение {excess} — только в логе: {len(only_log)}, "
        f"только в базе: {len(only_db)}, повторов в логе: {duplicates}"
    )


def _run_rebuild(root, out: Callable[[str], None]) -> list[Book] | None:
    """``rebuild``: сохранить заново построенный каталог в базу и ``library.log``."""
    try:
        books = rebuild(root)
    except db.DatabaseError as error:
        out(f"rebuild: {error}")
        return None
    except sqlite3.Error as error:
        out(f"rebuild: ошибка базы: {error}")
        return None
    except OSError as error:
        out(f"rebuild: не удалось сохранить каталог: {error}")
        return None

    folders = sum(1 for book in books if book.kind == KIND_FOLDER)
    out(
        f"rebuild: {root} — записей: {len(books)}, папок-книг: {folders}; "
        "library.log пересобран"
    )
    return books


def _run_find(root, query, out, *, limit: int = find.FIND_LIMIT) -> list[find.Result]:
    """``find <текст>``: поиск по базе; возвращает результаты для ``open``."""
    try:
        results, total = find.search(root, query, limit=limit)
    except db.DatabaseError as error:
        out(f"find: {error}")
        return []
    out(f"find: {query}")
    if not results:
        out("не найдено")
        return []
    for line in find.format_results(results, total):
        out(line)
    return results


def _run_open(
    root,
    argument: str,
    last_results: Sequence[find.Result],
    out: Callable[[str], None],
    *,
    opener: Callable[[str], None] | None,
) -> None:
    """``open <номер>``: открыть результат последнего ``find``."""
    if not last_results:
        out("open: результатов пока нет — сначала выполните find.")
        return
    try:
        number = int(argument.strip())
    except ValueError:
        out("open: нужен номер результата (например, open 2).")
        return
    if not 1 <= number <= len(last_results):
        out(f"open: нет результата с номером {number}.")
        return
    message = find.open_target(root, last_results[number - 1], opener=opener)
    if message is not None:
        out(message)


def run(
    books: Sequence[Book],
    root,
    *,
    paste: Callable[[], str] | None = None,
    prompt: Callable[[str], str] | None = None,
    out: Callable[[str], None] | None = None,
    opener: Callable[[str], None] | None = None,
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

    out("Введите команду: calc, many, scan, clean, status, rebuild, find, open, help или quit.")
    last_command: str | None = None
    last_results: list[find.Result] = []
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
        if name == "clean":
            last_command = line
            updated = _run_clean(root, argument, prompt, out)
            if updated is not None:
                books = updated
            continue
        if name == "status":
            last_command = line
            _run_status(root, out)
            continue
        if name == "rebuild":
            last_command = line
            updated = _run_rebuild(root, out)
            if updated is not None:
                books = updated
            continue
        if name == "find":
            last_command = line
            if argument.strip():
                last_results = _run_find(root, argument, out)
            else:
                out("find: укажите текст для поиска.")
            continue
        if name == "open":
            last_command = line
            _run_open(root, argument, last_results, out, opener=opener)
            continue
        out(f"Неизвестная команда: {line!r}. Введите help.")
