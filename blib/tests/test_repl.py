"""Сценарии REPL: «ввод → вывод» с подставным вводом, выводом и буфером."""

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
        paste=lambda: "Book One.pdf",
        prompt=_Prompt("calc", "quit"),
        out=out,
    )

    assert code == 0
    text = "\n".join(lines)
    assert "calc: Book One.pdf" in text
    assert "100%  Book One.pdf" in text
    assert " 50%  Book Two.pdf" in text
    assert "Cooking" not in text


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
    assert "книг в папке: 2" in text
    assert "similar.log" in text
    log = (tmp_path / "logs" / "similar.log").read_text(encoding="utf-8")
    assert "Book One.pdf" in log
    assert "100%  Book One.pdf" in log
    assert "Zebra.pdf" in log
    assert "cover.jpg" not in log
    assert "archive.zip" not in log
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
    assert "calc" in text and "many" in text and "quit" in text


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
