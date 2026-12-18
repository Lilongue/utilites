import pytest

from blib.cli import main
from blib.library import Book, load_log, log_path, save_log


def _make_tree(root):
    (root / "A.pdf").write_text("x", encoding="utf-8")
    (root / "sub").mkdir()
    (root / "sub" / "B.fb2").write_text("x", encoding="utf-8")


def _scripted(*lines):
    """Подставной ввод REPL: строки по очереди, затем конец ввода."""
    queue = list(lines)

    def prompt(text=""):
        if not queue:
            raise EOFError
        return queue.pop(0)

    return prompt


def test_builds_log_when_missing(tmp_path, capsys):
    """Без library.log команда собирает каталог и сохраняет лог."""
    _make_tree(tmp_path)

    assert main([str(tmp_path), "--no-repl"]) == 0

    assert log_path(tmp_path).exists()
    assert [book.name for book in load_log(tmp_path)] == ["A.pdf", "B.fb2"]
    out = capsys.readouterr().out
    assert "собран" in out
    assert "книг: 2" in out


def test_loads_existing_log_without_rescan(tmp_path, capsys, monkeypatch):
    """При готовом library.log CLI загружает его и не пересобирает каталог."""
    save_log(tmp_path, [Book(1, "Only.pdf", ["Only"], "Only.pdf", "")])

    def fail(root):
        pytest.fail("при готовом library.log каталог собирать заново нельзя")

    monkeypatch.setattr("blib.cli.collect_books", fail)

    assert main([str(tmp_path), "--no-repl"]) == 0
    out = capsys.readouterr().out
    assert "загружен" in out
    assert "книг: 1" in out


def test_missing_path_returns_2(tmp_path, capsys):
    """Для несуществующего корня возвращает код 2 и сообщение об ошибке."""
    assert main([str(tmp_path / "nope")]) == 2

    assert "не найдена" in capsys.readouterr().err


def test_no_argument_uses_cwd(tmp_path, monkeypatch, capsys):
    """Без аргумента и буфера обмена корнем становится текущая папка."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("blib.root.pyperclip.paste", lambda: "")
    (tmp_path / "Book.pdf").write_text("x", encoding="utf-8")

    assert main(["--no-repl"]) == 0

    out = capsys.readouterr().out
    assert "текущая папка" in out
    assert "книг: 1" in out


def test_bad_line_warns_but_returns_0(tmp_path, capsys):
    """Битая строка лога даёт предупреждение, но команда завершается успешно."""
    log_path(tmp_path).write_text("1;A.pdf;A;a.pdf;\nмусор\n", encoding="utf-8")

    assert main([str(tmp_path), "--no-repl"]) == 0

    captured = capsys.readouterr()
    assert "книг: 1" in captured.out
    assert "library.log: строка 2" in captured.err


def test_no_repl_does_not_start_the_loop(tmp_path):
    """С флагом --no-repl диалог REPL не запускается."""
    _make_tree(tmp_path)

    def prompt(text=""):
        pytest.fail("с --no-repl REPL запускаться не должен")

    assert main([str(tmp_path), "--no-repl"], prompt=prompt) == 0


def test_repl_starts_after_summary(tmp_path):
    """После сводки запускается REPL, который выполняет команду calc."""
    _make_tree(tmp_path)
    lines = []

    code = main(
        [str(tmp_path)],
        prompt=_scripted("calc", "quit"),
        out=lines.append,
        paste=lambda: "A.pdf",
    )

    assert code == 0
    text = "\n".join(lines)
    assert "Корень:" in text
    assert "calc: A.pdf" in text
    assert "100%  A.pdf" in text
