import os
from pathlib import Path

import pytest

from blib.root import (
    SOURCE_ARGUMENT,
    SOURCE_CLIPBOARD,
    SOURCE_CURRENT_DIR,
    RootError,
    resolve_root,
)


def test_argument_wins(tmp_path):
    """Явный аргумент пути имеет приоритет над буфером обмена."""
    root, source = resolve_root(str(tmp_path), clipboard=lambda: "ignored")

    assert root == tmp_path
    assert source == SOURCE_ARGUMENT


def test_missing_argument_raises(tmp_path):
    """Несуществующий путь в аргументе даёт RootError и не заменяется буфером."""
    with pytest.raises(RootError, match="не найдена"):
        resolve_root(str(tmp_path / "missing"), clipboard=lambda: str(tmp_path))


def test_blank_argument_is_ignored(tmp_path):
    """Пустой или пробельный аргумент игнорируется в пользу буфера обмена."""
    root, source = resolve_root("   ", clipboard=lambda: str(tmp_path), cwd=tmp_path)

    assert root == tmp_path
    assert source == SOURCE_CLIPBOARD


def test_clipboard_is_used_without_argument(tmp_path):
    """Без аргумента корень берётся из буфера обмена."""
    root, source = resolve_root(clipboard=lambda: str(tmp_path))

    assert root == Path(os.path.abspath(tmp_path))
    assert source == SOURCE_CLIPBOARD


def test_clipboard_quotes_and_newlines_are_stripped(tmp_path):
    """Кавычки, пробелы и переводы строк из буфера обмена обрезаются."""
    root, source = resolve_root(clipboard=lambda: f'  "{tmp_path}"\n')

    assert root == Path(os.path.abspath(tmp_path))
    assert source == SOURCE_CLIPBOARD


def test_bad_clipboard_falls_back_to_cwd(tmp_path):
    """Если в буфере не путь, корнем становится текущая папка."""
    root, source = resolve_root(clipboard=lambda: "не путь", cwd=tmp_path)

    assert root == Path(os.path.abspath(tmp_path))
    assert source == SOURCE_CURRENT_DIR


def test_broken_clipboard_falls_back_to_cwd(tmp_path):
    """Ошибка чтения буфера обмена приводит к выбору текущей папки."""
    def broken():
        raise RuntimeError("буфер обмена недоступен")

    root, source = resolve_root(clipboard=broken, cwd=tmp_path)

    assert root == Path(os.path.abspath(tmp_path))
    assert source == SOURCE_CURRENT_DIR


def test_relative_argument_is_absolutized(tmp_path, monkeypatch):
    """Относительный аргумент превращается в абсолютный путь."""
    (tmp_path / "sub").mkdir()
    monkeypatch.chdir(tmp_path)

    root, source = resolve_root("sub")

    assert root == (tmp_path / "sub").resolve()
    assert source == SOURCE_ARGUMENT
