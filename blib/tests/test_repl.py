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
    lines, out = _collector()

    run(books, tmp_path, paste=lambda: "Zebra.pdf", prompt=_Prompt("calc", "quit"), out=out)

    assert "похожих книг не найдено" in "\n".join(lines)


def test_calc_with_empty_clipboard(books, tmp_path):
    lines, out = _collector()

    run(books, tmp_path, paste=lambda: "  ", prompt=_Prompt("calc", "quit"), out=out)

    assert "Буфер обмена пуст" in "\n".join(lines)


def test_clipboard_failure_is_reported(books, tmp_path):
    def broken():
        raise RuntimeError("нет доступа")

    lines, out = _collector()

    code = run(books, tmp_path, paste=broken, prompt=_Prompt("calc", "quit"), out=out)

    assert code == 0
    assert "Буфер обмена недоступен" in "\n".join(lines)


def test_many_writes_similar_log(books, tmp_path):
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
    lines, out = _collector()

    code = run(
        books, tmp_path, paste=lambda: "", prompt=_Prompt("scan", "quit"), out=out
    )

    assert code == 0
    assert "укажите папку: scan <ПАПКА>" in "\n".join(lines)


def test_scan_with_missing_folder(books, tmp_path):
    lines, out = _collector()

    run(
        books,
        tmp_path,
        prompt=_Prompt(f"scan {tmp_path / 'missing'}", "quit"),
        out=out,
    )

    assert "scan: папка не найдена" in "\n".join(lines)


def test_scan_without_book_files(books, tmp_path):
    folder = tmp_path / "_new"
    folder.mkdir()
    (folder / "cover.jpg").write_text("x", encoding="utf-8")
    lines, out = _collector()

    run(books, tmp_path, prompt=_Prompt("scan", "quit"), out=out)

    assert "книжных файлов не найдено" in "\n".join(lines)


def test_scan_sees_folder_book_as_one_item(books, tmp_path):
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
    folder = tmp_path / "_new"
    folder.mkdir()
    (folder / "Zebra.pdf").write_text("x", encoding="utf-8")
    lines, out = _collector()

    run(books, tmp_path, prompt=_Prompt("scan", "", "quit"), out=out)

    assert "\n".join(lines).count("новое (1):") == 2


def test_empty_input_repeats_last_command(books, tmp_path):
    calls = []

    def paste():
        calls.append(1)
        return "Book One.pdf"

    lines, out = _collector()

    run(books, tmp_path, paste=paste, prompt=_Prompt("calc", "", "quit"), out=out)

    assert len(calls) == 2
    assert "calc: Book One.pdf" in "\n".join(lines)


def test_empty_input_without_last_command(books, tmp_path):
    lines, out = _collector()

    run(books, tmp_path, paste=lambda: "", prompt=_Prompt("", "quit"), out=out)

    assert "прошлой команды ещё нет" in "\n".join(lines)


def test_unknown_command_is_reported(books, tmp_path):
    lines, out = _collector()

    run(books, tmp_path, paste=lambda: "", prompt=_Prompt("dance", "quit"), out=out)

    assert "Неизвестная команда" in "\n".join(lines)


def test_help_lists_commands(books, tmp_path):
    lines, out = _collector()

    run(books, tmp_path, paste=lambda: "", prompt=_Prompt("help", "quit"), out=out)

    text = "\n".join(lines)
    assert "calc" in text and "many" in text and "scan" in text and "quit" in text
    assert "clean" in text


def test_clean_dry_run_reports_without_renaming(books, tmp_path):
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
    book = tmp_path / "Книга ★.fb2"
    book.write_text("x", encoding="utf-8")
    lines, out = _collector()

    run(books, tmp_path, prompt=_Prompt("clean apply", "n", "quit"), out=out)

    assert book.exists()
    assert "отменено" in "\n".join(lines)
    assert not (tmp_path / "_logs").exists()


def test_clean_dirs_renames_folder_but_not_service_dir(books, tmp_path):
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
    lines, out = _collector()

    run(books, tmp_path, prompt=_Prompt("clean folder", "quit"), out=out)

    assert "лишний аргумент" in "\n".join(lines)


def test_help_explains_how_many_differs_from_scan(books, tmp_path):
    lines, out = _collector()

    run(books, tmp_path, paste=lambda: "", prompt=_Prompt("help", "quit"), out=out)

    text = "\n".join(lines)
    assert "подпапки не читаются" in text  # many смотрит только верхний уровень
    assert "рекурсивно" in text  # scan идёт в подпапки


def test_quit_stops_the_loop(books, tmp_path):
    lines, out = _collector()
    prompt = _Prompt("quit", "calc")

    assert run(books, tmp_path, paste=lambda: "Book One.pdf", prompt=prompt, out=out) == 0
    assert prompt.calls == 1


def test_end_of_input_exits(books, tmp_path):
    lines, out = _collector()
    prompt = _Prompt()

    assert run(books, tmp_path, paste=lambda: "", prompt=prompt, out=out) == 0
    assert prompt.calls == 1
