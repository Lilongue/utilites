import pytest

from blib.cli import main
from blib.library import Book, load_log, log_path, save_log


def _make_tree(root):
    (root / "A.pdf").write_text("x", encoding="utf-8")
    (root / "sub").mkdir()
    (root / "sub" / "B.fb2").write_text("x", encoding="utf-8")


def test_builds_log_when_missing(tmp_path, capsys):
    _make_tree(tmp_path)

    assert main([str(tmp_path)]) == 0

    assert log_path(tmp_path).exists()
    assert [book.name for book in load_log(tmp_path)] == ["A.pdf", "B.fb2"]
    out = capsys.readouterr().out
    assert "собран" in out
    assert "книг: 2" in out


def test_loads_existing_log_without_rescan(tmp_path, capsys, monkeypatch):
    save_log(tmp_path, [Book(1, "Only.pdf", ["Only"], "Only.pdf", "")])

    def fail(root):
        pytest.fail("при готовом library.log каталог собирать заново нельзя")

    monkeypatch.setattr("blib.cli.collect_books", fail)

    assert main([str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "загружен" in out
    assert "книг: 1" in out


def test_missing_path_returns_2(tmp_path, capsys):
    assert main([str(tmp_path / "nope")]) == 2

    assert "не найдена" in capsys.readouterr().err


def test_no_argument_uses_cwd(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("blib.root.pyperclip.paste", lambda: "")
    (tmp_path / "Book.pdf").write_text("x", encoding="utf-8")

    assert main([]) == 0

    out = capsys.readouterr().out
    assert "текущая папка" in out
    assert "книг: 1" in out


def test_bad_line_warns_but_returns_0(tmp_path, capsys):
    log_path(tmp_path).write_text("1;A.pdf;A;a.pdf;\nмусор\n", encoding="utf-8")

    assert main([str(tmp_path)]) == 0

    captured = capsys.readouterr()
    assert "книг: 1" in captured.out
    assert "library.log: строка 2" in captured.err
