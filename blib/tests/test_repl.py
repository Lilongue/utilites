"""Сценарии REPL: «ввод → вывод» с подставным вводом, выводом и буфером."""

import os

import pytest

from blib.library import Book
from blib.repl import run


class _Prompt:
    """Подставной ввод: отдаёт строки по очереди, затем конец ввода."""

    def __init__(self, *lines: str) -> None:
        self._lines = list(lines)
        self.calls = 0

    def __call__(self, text: str = "") -> str:
        self.calls += 1
        if not self._lines:
            raise EOFError
        return self._lines.pop(0)


@pytest.fixture
def books():
    return [
        Book(1, "Book One.pdf", ["Book", "One"], "Book One.pdf", ""),
        Book(2, "Book Two.pdf", ["Book", "Two"], "Book Two.pdf", ""),
        Book(3, "Cooking.pdf", ["Cooking"], "Cooking.pdf", ""),
    ]


def _collector():
    lines = []
    return lines, lines.append


def test_calc_shows_similar_books(books, tmp_path):
    """calc показывает книги выше порога и не выводит непохожие."""
    lines, out = _collector()

    code = run(
        books,
        tmp_path,
        paste=lambda: "Book One Extra.pdf",
        prompt=_Prompt("calc", "quit"),
        out=out,
    )

    assert code == 0
    text = "\n".join(lines)
    assert "calc: Book One Extra.pdf" in text
    assert " 66%  Book One.pdf" in text
    assert "Cooking" not in text


def test_calc_cuts_match_below_threshold(books, tmp_path):
    """Одно общее слово из двух (50 %) — ниже порога 60 %, не показываем."""
    lines, out = _collector()

    run(books, tmp_path, paste=lambda: "Book One.pdf", prompt=_Prompt("calc", "quit"), out=out)

    text = "\n".join(lines)
    assert "100%  Book One.pdf" in text
    assert "Book Two.pdf" not in text


def test_calc_is_case_insensitive(books, tmp_path):
    """calc не различает регистр при поиске похожих книг."""
    lines, out = _collector()

    run(
        books,
        tmp_path,
        paste=lambda: "book ONE.pdf",
        prompt=_Prompt("calc", "quit"),
        out=out,
    )

    assert "100%  Book One.pdf" in "\n".join(lines)


def test_calc_respects_threshold(books, tmp_path):
    """calc с порогом 60 % отбрасывает кандидата с оценкой 50 %."""
    lines, out = _collector()

    run(
        books,
        tmp_path,
        paste=lambda: "Book One.pdf",
        prompt=_Prompt("calc", "quit"),
        out=out,
        threshold=60,
    )

    text = "\n".join(lines)
    assert "Book One.pdf" in text
    assert "Book Two.pdf" not in text


def test_calc_without_matches(books, tmp_path):
    """Если похожих книг нет, calc сообщает об этом."""
    lines, out = _collector()

    run(books, tmp_path, paste=lambda: "Zebra.pdf", prompt=_Prompt("calc", "quit"), out=out)

    assert "похожих книг не найдено" in "\n".join(lines)


def test_calc_with_empty_clipboard(books, tmp_path):
    """При пустом буфере обмена calc выводит подсказку."""
    lines, out = _collector()

    run(books, tmp_path, paste=lambda: "  ", prompt=_Prompt("calc", "quit"), out=out)

    assert "Буфер обмена пуст" in "\n".join(lines)


def test_clipboard_failure_is_reported(books, tmp_path):
    """Ошибка доступа к буферу не завершает REPL и выводится пользователю."""
    def broken():
        raise RuntimeError("нет доступа")

    lines, out = _collector()

    code = run(books, tmp_path, paste=broken, prompt=_Prompt("calc", "quit"), out=out)

    assert code == 0
    assert "Буфер обмена недоступен" in "\n".join(lines)


def test_many_writes_similar_log(books, tmp_path):
    """many берёт книги верхнего уровня, включая архивы, и пишет similar.log."""
    folder = tmp_path / "new"
    folder.mkdir()
    for name in ("Book One.pdf", "Zebra.pdf", "cover.jpg", "archive.zip"):
        (folder / name).write_text("x", encoding="utf-8")
    lines, out = _collector()

    run(books, tmp_path, paste=lambda: str(folder), prompt=_Prompt("many", "quit"), out=out)

    text = "\n".join(lines)
    assert "книг в папке: 3" in text
    assert "similar.log" in text
    log = (tmp_path / "_logs" / "similar.log").read_text(encoding="utf-8")
    assert "Book One.pdf" in log
    assert "100%  Book One.pdf" in log
    assert "Zebra.pdf" in log
    assert "cover.jpg" not in log
    assert "archive.zip" in log
    assert "(нет совпадений выше порога)" in log


def test_many_with_missing_folder(books, tmp_path):
    """Если папка для many недоступна, REPL сообщает об этом и продолжает работу."""
    lines, out = _collector()

    code = run(
        books,
        tmp_path,
        paste=lambda: str(tmp_path / "missing"),
        prompt=_Prompt("many", "quit"),
        out=out,
    )

    assert code == 0
    assert "папка недоступна" in "\n".join(lines)


def test_scan_uses_new_folder_by_default(books, tmp_path):
    """Без аргумента scan проверяет _new, печатает сводку и пишет new-books.log."""
    folder = tmp_path / "_new"
    folder.mkdir()
    (folder / "Book One.pdf").write_text("x", encoding="utf-8")
    (folder / "Zebra.pdf").write_text("x", encoding="utf-8")
    lines, out = _collector()

    code = run(
        books, tmp_path, paste=lambda: "", prompt=_Prompt("scan", "quit"), out=out
    )

    assert code == 0
    text = "\n".join(lines)
    assert f"scan: {folder} — книг: 2" in text
    assert "уже есть: 1, похоже: 0, новое: 1" in text
    assert "(тот же файл)" in text
    assert "новое (1):" in text
    assert "  Zebra.pdf" in text
    assert f"отчёт: {tmp_path / '_logs' / 'new-books.log'}" in text
    report = (tmp_path / "_logs" / "new-books.log").read_text(encoding="utf-8")
    assert "## УЖЕ ЕСТЬ" in report
    assert "## НОВЫЕ" in report
    assert "Zebra.pdf" in report


def test_scan_accepts_folder_argument(books, tmp_path):
    """scan с аргументом проверяет указанную папку и не обращается к буферу."""
    folder = tmp_path / "new books"
    sub = folder / "Sub"
    sub.mkdir(parents=True)
    (sub / "Zebra.pdf").write_text("x", encoding="utf-8")

    def paste():
        pytest.fail("scan не читает буфер обмена")

    lines, out = _collector()

    code = run(
        books,
        tmp_path,
        paste=paste,
        prompt=_Prompt(f'scan "{folder}"', "quit"),
        out=out,
    )

    assert code == 0
    text = "\n".join(lines)
    assert "новое (1):" in text
    assert os.path.join("Sub", "Zebra.pdf") in text


def test_scan_without_new_folder_reports_hint(books, tmp_path):
    """Если папки _new нет, scan подсказывает, как указать папку."""
    lines, out = _collector()

    code = run(
        books, tmp_path, paste=lambda: "", prompt=_Prompt("scan", "quit"), out=out
    )

    assert code == 0
    assert "укажите папку: scan <ПАПКА>" in "\n".join(lines)


def test_scan_with_missing_folder(books, tmp_path):
    """scan с несуществующей папкой сообщает, что папка не найдена."""
    lines, out = _collector()

    run(
        books,
        tmp_path,
        prompt=_Prompt(f"scan {tmp_path / 'missing'}", "quit"),
        out=out,
    )

    assert "scan: папка не найдена" in "\n".join(lines)


def test_scan_without_book_files(books, tmp_path):
    """scan сообщает, если в папке нет книжных файлов."""
    folder = tmp_path / "_new"
    folder.mkdir()
    (folder / "cover.jpg").write_text("x", encoding="utf-8")
    lines, out = _collector()

    run(books, tmp_path, prompt=_Prompt("scan", "quit"), out=out)

    assert "книжных файлов не найдено" in "\n".join(lines)


def test_scan_sees_folder_book_as_one_item(books, tmp_path):
    """scan учитывает папку-книгу одной новинкой и показывает её в отчёте."""
    comic = tmp_path / "_new" / "Carrie"
    comic.mkdir(parents=True)
    (comic / ".book").write_text("", encoding="utf-8")
    (comic / "01.jpg").write_text("x", encoding="utf-8")
    (comic / "02.jpg").write_text("x", encoding="utf-8")
    lines, out = _collector()

    run(books, tmp_path, prompt=_Prompt("scan", "quit"), out=out)

    text = "\n".join(lines)
    assert "книг: 1" in text
    assert "новое (1):" in text
    assert "  Carrie/" in text
    report = (tmp_path / "_logs" / "new-books.log").read_text(encoding="utf-8")
    assert "Carrie/" in report


def test_scan_empty_input_repeats_command_with_folder(books, tmp_path):
    """Пустой ввод после scan повторяет его с папкой по умолчанию _new."""
    folder = tmp_path / "_new"
    folder.mkdir()
    (folder / "Zebra.pdf").write_text("x", encoding="utf-8")
    lines, out = _collector()

    run(books, tmp_path, prompt=_Prompt("scan", "", "quit"), out=out)

    assert "\n".join(lines).count("новое (1):") == 2


def test_empty_input_repeats_last_command(books, tmp_path):
    """Пустой ввод повторно выполняет последнюю команду."""
    calls = []

    def paste():
        calls.append(1)
        return "Book One.pdf"

    lines, out = _collector()

    run(books, tmp_path, paste=paste, prompt=_Prompt("calc", "", "quit"), out=out)

    assert len(calls) == 2
    assert "calc: Book One.pdf" in "\n".join(lines)


def test_empty_input_without_last_command(books, tmp_path):
    """Пустой ввод до первой команды сообщает, что повторять нечего."""
    lines, out = _collector()

    run(books, tmp_path, paste=lambda: "", prompt=_Prompt("", "quit"), out=out)

    assert "прошлой команды ещё нет" in "\n".join(lines)


def test_unknown_command_is_reported(books, tmp_path):
    """Неизвестная команда распознаётся и выводит сообщение."""
    lines, out = _collector()

    run(books, tmp_path, paste=lambda: "", prompt=_Prompt("dance", "quit"), out=out)

    assert "Неизвестная команда" in "\n".join(lines)


def test_help_lists_commands(books, tmp_path):
    """help перечисляет команды calc, many, scan, clean, rebuild и quit."""
    lines, out = _collector()

    run(books, tmp_path, paste=lambda: "", prompt=_Prompt("help", "quit"), out=out)

    text = "\n".join(lines)
    assert "calc" in text and "many" in text and "scan" in text and "quit" in text
    assert "clean" in text
    assert "rebuild" in text


def test_clean_dry_run_reports_without_renaming(books, tmp_path):
    """clean без apply показывает план, пишет CSV и ничего не переименовывает."""
    book = tmp_path / "Книга ★.fb2"
    book.write_text("x", encoding="utf-8")
    lines, out = _collector()

    code = run(books, tmp_path, prompt=_Prompt("clean", "quit"), out=out)

    text = "\n".join(lines)
    assert code == 0
    assert book.exists()  # ничего не переименовано
    assert "к переименованию: 1" in text
    assert "Книга.fb2" in text
    assert "ничего не изменено" in text
    report = next((tmp_path / "_logs").glob("rename_log_*.csv"))
    csv_text = report.read_text(encoding="utf-8-sig")
    assert "Книга ★.fb2" in csv_text
    assert "Книга.fb2" in csv_text
    assert "запланировано" in csv_text


def test_clean_apply_renames_and_rebuilds_log(books, tmp_path):
    """clean apply после подтверждения переименовывает файл и пересобирает library.log."""
    book = tmp_path / "Книга ★.fb2"
    book.write_text("x", encoding="utf-8")
    lines, out = _collector()

    run(books, tmp_path, prompt=_Prompt("clean apply", "y", "quit"), out=out)

    text = "\n".join(lines)
    assert not book.exists()
    assert (tmp_path / "Книга.fb2").exists()
    assert "переименовано: 1" in text
    assert "library.log пересобран" in text
    log = (tmp_path / "library.log").read_text(encoding="utf-8")
    assert "Книга.fb2" in log
    report = next((tmp_path / "_logs").glob("rename_log_*.csv"))
    assert "ok" in report.read_text(encoding="utf-8-sig")


def test_clean_apply_can_be_cancelled(books, tmp_path):
    """Отказ от подтверждения clean apply ничего не меняет и не создаёт отчёт."""
    book = tmp_path / "Книга ★.fb2"
    book.write_text("x", encoding="utf-8")
    lines, out = _collector()

    run(books, tmp_path, prompt=_Prompt("clean apply", "n", "quit"), out=out)

    assert book.exists()
    assert "отменено" in "\n".join(lines)
    assert not (tmp_path / "_logs").exists()


def test_clean_dirs_renames_folder_but_not_service_dir(books, tmp_path):
    """clean dirs apply переименовывает папку, но не трогает служебную _new."""
    folder = tmp_path / "Плохая ★ папка"
    folder.mkdir()
    (folder / "x.pdf").write_text("x", encoding="utf-8")
    service = tmp_path / "_new"
    service.mkdir()
    (service / "★.fb2").write_text("x", encoding="utf-8")
    lines, out = _collector()

    run(books, tmp_path, prompt=_Prompt("clean dirs apply", "y", "quit"), out=out)

    text = "\n".join(lines)
    assert not folder.exists()
    assert (tmp_path / "Плохая папка" / "x.pdf").exists()
    assert (service / "★.fb2").exists()  # служебную папку не трогали
    assert "_new" in text
    log = (tmp_path / "library.log").read_text(encoding="utf-8")
    assert "Плохая папка" in log


def test_clean_rejects_unknown_argument(books, tmp_path):
    """clean отклоняет неизвестный аргумент и выводит подсказку."""
    lines, out = _collector()

    run(books, tmp_path, prompt=_Prompt("clean folder", "quit"), out=out)

    assert "лишний аргумент" in "\n".join(lines)


def test_help_explains_how_many_differs_from_scan(books, tmp_path):
    """help поясняет разницу many и scan: топ-уровень против рекурсии."""
    lines, out = _collector()

    run(books, tmp_path, paste=lambda: "", prompt=_Prompt("help", "quit"), out=out)

    text = "\n".join(lines)
    assert "подпапки не читаются" in text  # many смотрит только верхний уровень
    assert "рекурсивно" in text  # scan идёт в подпапки


def test_quit_stops_the_loop(books, tmp_path):
    """Команда quit завершает REPL и не читает следующие строки."""
    lines, out = _collector()
    prompt = _Prompt("quit", "calc")

    assert run(books, tmp_path, paste=lambda: "Book One.pdf", prompt=prompt, out=out) == 0
    assert prompt.calls == 1


def test_end_of_input_exits(books, tmp_path):
    """Конец ввода корректно завершает REPL."""
    lines, out = _collector()
    prompt = _Prompt()

    assert run(books, tmp_path, paste=lambda: "", prompt=prompt, out=out) == 0
    assert prompt.calls == 1


def test_status_on_empty_root_shows_db_and_zero_counts(books, tmp_path):
    """status на пустом корне создаёт базу и показывает схему v1 с нулевыми счётчиками."""
    from blib import db

    lines, out = _collector()

    code = run(books, tmp_path, prompt=_Prompt("status", "quit"), out=out)

    assert code == 0
    text = "\n".join(lines)
    assert f"status: {tmp_path}" in text
    assert str(tmp_path / "_booklibrary" / "library.db") in text
    assert "схема:       v1" in text
    assert "файлов:      0" in text
    assert "книг:        0" in text
    assert "library.log: нет" in text
    assert "сверка:      не проводится" in text
    assert db.db_path(tmp_path).exists()


def test_status_counts_files_and_books(books, tmp_path):
    """status показывает число файлов и книг из базы."""
    from blib import db

    with db.write_transaction(tmp_path) as conn:
        db.add_file(conn, db.FileRecord("Тема/A.pdf", "A.pdf"))
    lines, out = _collector()

    run(books, tmp_path, prompt=_Prompt("status", "quit"), out=out)

    text = "\n".join(lines)
    assert "файлов:      1" in text
    assert "книг:        0" in text


def test_status_reports_series_count(books, tmp_path):
    """status показывает число папок-серий из памяти, а не из базы."""
    series = tmp_path / "Дюна"
    series.mkdir()
    (series / ".series").write_text("", encoding="utf-8")
    (series / "Том 1.pdf").write_text("x", encoding="utf-8")
    lines, out = _collector()

    run(books, tmp_path, prompt=_Prompt("status", "quit"), out=out)

    assert "серий:       1 (только в памяти)" in "\n".join(lines)


def test_status_analyzes_log_and_reports_divergence(books, tmp_path):
    """status разбирает library.log и показывает расхождение с базой."""
    from blib import db
    from blib.library import KIND_FOLDER, Book, save_log

    save_log(
        tmp_path,
        [
            Book(1, "A.pdf", ["A"], "A.pdf", ""),
            Book(2, "Carrie", ["Carrie"], r"Комиксы\Carrie", "", kind=KIND_FOLDER),
        ],
    )
    with db.write_transaction(tmp_path) as conn:
        db.add_file(conn, db.FileRecord("A.pdf", "A.pdf"))
    lines, out = _collector()

    run(books, tmp_path, prompt=_Prompt("status", "quit"), out=out)

    text = "\n".join(lines)
    assert f"library.log: {tmp_path / 'library.log'}" in text
    assert "записей: 2" in text
    assert "папок-книг: 1" in text
    assert "битых строк: 0" in text
    assert "расхождение 1" in text
    assert "только в логе: 1" in text
    assert "только в базе: 0" in text
    assert "повторов в логе: 0" in text


def test_status_reports_log_and_db_match(books, tmp_path):
    """status сообщает о совпадении library.log с базой."""
    from blib import db
    from blib.library import Book, save_log

    save_log(tmp_path, [Book(1, "A.pdf", ["A"], "A.pdf", "")])
    with db.write_transaction(tmp_path) as conn:
        db.add_file(conn, db.FileRecord("A.pdf", "A.pdf"))
    lines, out = _collector()

    run(books, tmp_path, prompt=_Prompt("status", "quit"), out=out)

    text = "\n".join(lines)
    assert "сверка:      совпадает (записей: 1)" in text


def test_status_counts_broken_log_lines(books, tmp_path):
    """status учитывает битые строки library.log отдельным счётчиком."""
    from blib.library import Book, log_path, save_log

    save_log(tmp_path, [Book(1, "A.pdf", ["A"], "A.pdf", "")])
    with open(log_path(tmp_path), "a", encoding="utf-8") as log:
        log.write("мусор\n")
    lines, out = _collector()

    run(books, tmp_path, prompt=_Prompt("status", "quit"), out=out)

    text = "\n".join(lines)
    assert "записей: 1" in text
    assert "битых строк: 1" in text


def test_status_reports_incompatible_schema(books, tmp_path):
    """status сообщает о несовместимой версии схемы и возвращает успех."""
    from blib import db

    conn = db.open_db(tmp_path)
    conn.execute("PRAGMA user_version = 2")
    conn.commit()
    conn.close()
    lines, out = _collector()

    code = run(books, tmp_path, prompt=_Prompt("status", "quit"), out=out)

    assert code == 0
    assert "версия схемы базы 2" in "\n".join(lines)


def test_rebuild_command_saves_catalog_and_updates_status(books, tmp_path):
    """rebuild сохраняет каталог в базу и лог; status затем показывает совпадение."""
    from blib.library import load_log

    (tmp_path / "Новая.pdf").write_text("x", encoding="utf-8")
    folder_book = tmp_path / "Комикс"
    folder_book.mkdir()
    (folder_book / ".book").write_text("", encoding="utf-8")
    (folder_book / "page.png").write_text("x", encoding="utf-8")
    lines, out = _collector()

    code = run(
        books,
        tmp_path,
        prompt=_Prompt("rebuild", "status", "quit"),
        out=out,
    )

    text = "\n".join(lines)
    assert code == 0
    assert "rebuild:" in text
    assert "записей: 2, папок-книг: 1" in text
    assert "library.log пересобран" in text
    assert "файлов:      2" in text
    assert "сверка:      совпадает (записей: 2)" in text
    assert [book.name for book in load_log(tmp_path)] == ["Новая.pdf", "Комикс"]


def test_rebuild_updates_catalog_in_current_session(books, tmp_path):
    """Следующая команда в той же сессии видит каталог, построенный rebuild."""
    (tmp_path / "Новая книга.pdf").write_text("x", encoding="utf-8")
    lines, out = _collector()

    run(
        books,
        tmp_path,
        paste=lambda: "Новая книга.pdf",
        prompt=_Prompt("rebuild", "calc", "quit"),
        out=out,
    )

    text = "\n".join(lines)
    assert "100%  Новая книга.pdf" in text
    assert "Book One.pdf" not in text


def test_rebuild_error_is_reported_and_repl_continues(books, tmp_path, monkeypatch):
    """Ошибка сохранения при rebuild выводится, не завершая REPL."""
    def broken(root):
        raise OSError("диск занят")

    monkeypatch.setattr("blib.repl.rebuild", broken)
    lines, out = _collector()

    code = run(books, tmp_path, prompt=_Prompt("rebuild", "quit"), out=out)

    assert code == 0
    assert "rebuild: не удалось сохранить каталог: диск занят" in "\n".join(lines)


def test_find_lists_results_and_open_opens(tmp_path):
    """find нумерует результаты, open открывает выбранный подставным открывателем."""
    from blib import db

    with db.write_transaction(tmp_path) as conn:
        db.add_file(conn, db.FileRecord("A.pdf", "A.pdf"))
        db.add_file(conn, db.FileRecord("B.pdf", "B.pdf"))
    opened = []
    lines, out = _collector()

    code = run(
        [],
        tmp_path,
        prompt=_Prompt("find pdf", "open 2", "quit"),
        out=out,
        opener=opened.append,
    )

    text = "\n".join(lines)
    assert code == 0
    assert "find: pdf" in text
    assert " 1. A.pdf" in text
    assert " 2. B.pdf" in text
    assert opened == [str(tmp_path / "B.pdf")]


def test_find_reports_not_found(tmp_path):
    """find без совпадений сообщает «не найдено»."""
    from blib import db

    with db.write_transaction(tmp_path) as conn:
        db.add_file(conn, db.FileRecord("A.pdf", "A.pdf"))
    lines, out = _collector()

    run([], tmp_path, prompt=_Prompt("find zebra", "quit"), out=out)

    assert "не найдено" in "\n".join(lines)


def test_find_without_query_reports_hint(tmp_path):
    """find без текста подсказывает, что нужен запрос."""
    lines, out = _collector()

    run([], tmp_path, prompt=_Prompt("find", "quit"), out=out)

    assert "укажите текст" in "\n".join(lines)


def test_find_matches_transliterated_query_in_repl(tmp_path):
    """find в REPL находит латинское имя по кириллическому запросу."""
    from blib import db

    with db.write_transaction(tmp_path) as conn:
        db.add_file(conn, db.FileRecord("kniga_avtor.pdf", "kniga_avtor.pdf"))
    lines, out = _collector()

    run([], tmp_path, prompt=_Prompt("find книга", "quit"), out=out)

    text = "\n".join(lines)
    assert "kniga_avtor.pdf" in text
    assert "не найдено" not in text


def test_open_before_find_reports_hint(tmp_path):
    """open до find сообщает, что результатов пока нет."""
    lines, out = _collector()

    run([], tmp_path, prompt=_Prompt("open 1", "quit"), out=out)

    assert "сначала выполните find" in "\n".join(lines)


def test_open_invalid_number_reports(tmp_path):
    """open с номером вне выдачи или не числом даёт понятное сообщение."""
    from blib import db

    with db.write_transaction(tmp_path) as conn:
        db.add_file(conn, db.FileRecord("A.pdf", "A.pdf"))
    lines, out = _collector()

    run([], tmp_path, prompt=_Prompt("find pdf", "open 5", "open x", "quit"), out=out)

    text = "\n".join(lines)
    assert "нет результата с номером 5" in text
    assert "нужен номер результата" in text


def test_help_lists_find_and_open(books, tmp_path):
    """help перечисляет команды find и open."""
    lines, out = _collector()

    run(books, tmp_path, paste=lambda: "", prompt=_Prompt("help", "quit"), out=out)

    text = "\n".join(lines)
    assert "find <текст>" in text
    assert "open <номер>" in text
