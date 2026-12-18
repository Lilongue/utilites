"""Сканирование папки новинок: категории, пороги, отчёт и сводка."""

import os

import pytest

from blib.library import Book
from blib.news import (
    CATEGORY_ALREADY,
    CATEGORY_NEW,
    CATEGORY_SIMILAR,
    Verdict,
    book_files,
    classify,
    format_summary,
    new_books_log_path,
    write_report,
)


def _book(book_id, name, patterns, path):
    return Book(book_id, name, patterns, path, "")


@pytest.fixture
def books():
    one = os.path.join("Fiction", "Book One.pdf")
    two = os.path.join("Fiction", "Book Two.pdf")
    return [
        _book(1, "Book One.pdf", ["Book", "One"], one),
        _book(2, "Book Two.pdf", ["Book", "Two"], two),
        _book(3, "Cooking.pdf", ["Cooking"], os.path.join("Home", "Cooking.pdf")),
    ]


def test_book_files_are_recursive_and_sorted(tmp_path):
    """Рекурсивно находит книжные файлы и сортирует их по относительному пути."""
    (tmp_path / "sub").mkdir()
    for relative in ("b.pdf", "A.FB2", "cover.jpg", "sub/C.pdf", "sub/archive.zip"):
        path = tmp_path.joinpath(*relative.split("/"))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x", encoding="utf-8")

    assert [relative for _, relative in book_files(tmp_path)] == [
        "A.FB2",
        "b.pdf",
        os.path.join("sub", "archive.zip"),
        os.path.join("sub", "C.pdf"),
    ]


def test_book_files_keeps_folder_book_as_one_item(tmp_path):
    """Папка-книга возвращается одной записью с завершающим / и не обходится внутри."""
    comic = tmp_path / "sub" / "Comic"
    (comic / "nested").mkdir(parents=True)
    (comic / ".book").write_text("", encoding="utf-8")
    (comic / "01.jpg").write_text("x", encoding="utf-8")
    (comic / "nested" / "Book.pdf").write_text("x", encoding="utf-8")

    assert [relative for _, relative in book_files(tmp_path)] == [
        os.path.join("sub", "Comic") + "/"
    ]


def test_folder_book_in_pile_is_new(books, tmp_path):
    """Новая папка-книга в _new классифицируется как новинка."""
    folder = tmp_path / "new"
    comic = folder / "Carrie"
    comic.mkdir(parents=True)
    (comic / ".book").write_text("", encoding="utf-8")
    (comic / "01.jpg").write_text("x", encoding="utf-8")

    [verdict] = classify(books, tmp_path, folder)

    assert verdict.relative == "Carrie/"
    assert verdict.category == CATEGORY_NEW
    assert verdict.matches == ()


def test_exact_name_is_already(books, tmp_path):
    """Совпадение имени со 100 % оценкой относит файл к уже имеющимся."""
    folder = tmp_path / "new"
    folder.mkdir()
    (folder / "Book Two.pdf").write_text("x", encoding="utf-8")

    [verdict] = classify(books, tmp_path, folder)

    assert verdict.category == CATEGORY_ALREADY
    assert verdict.exact is True
    assert verdict.matches[0].book.name == "Book Two.pdf"
    assert verdict.matches[0].score == 100


def test_exact_path_is_already(books, tmp_path):
    """Совпадение относительного пути относит файл к уже имеющимся."""
    folder = tmp_path / "Fiction"
    folder.mkdir()
    (folder / "Book One.pdf").write_text("x", encoding="utf-8")

    [verdict] = classify(books, tmp_path, folder)

    assert verdict.category == CATEGORY_ALREADY
    assert verdict.exact is True


def test_absolute_path_from_old_log_is_already(books, tmp_path):
    """Абсолютный путь из старого лога всё ещё распознаётся как совпадение."""
    folder = tmp_path / "old"
    folder.mkdir()
    (folder / "Old.pdf").write_text("x", encoding="utf-8")
    books.append(_book(9, "Old.pdf", ["Old"], str(folder / "Old.pdf")))

    [verdict] = classify(books, tmp_path, folder)

    assert verdict.category == CATEGORY_ALREADY
    assert verdict.exact is True


def test_thresholds_already_similar_new(books, tmp_path):
    """Оценки 90 и 66 % дают «уже есть» и «похоже», а Zebra — «новое»."""
    long_book = _book(
        10,
        "word0 word1 word2 word3 word4 word5 word6 word7 word8 word9.pdf",
        [f"word{i}" for i in range(10)],
        "long.pdf",
    )
    candidate = "word0 word1 word2 word3 word4 word5 word6 word7 word8 word9 extra.pdf"
    folder = tmp_path / "new"
    folder.mkdir()
    for name in (candidate, "Book One Extra.pdf", "Zebra.pdf"):
        (folder / name).write_text("x", encoding="utf-8")

    verdicts = {
        verdict.relative: verdict
        for verdict in classify(books + [long_book], tmp_path, folder)
    }

    already = verdicts[candidate]
    similar = verdicts["Book One Extra.pdf"]
    new = verdicts["Zebra.pdf"]

    assert already.category == CATEGORY_ALREADY
    assert already.exact is False
    assert already.matches[0].score == 90
    assert similar.category == CATEGORY_SIMILAR
    assert similar.matches[0].score == 66
    assert new.category == CATEGORY_NEW
    assert new.matches == ()


def test_similar_threshold_boundary(books, tmp_path):
    """Порог «похоже» — 60 %: 50 % уже «новое», 66 % — ещё «похоже»."""
    folder = tmp_path / "new"
    folder.mkdir()
    (folder / "Book.pdf").write_text("x", encoding="utf-8")
    (folder / "Book One Extra.pdf").write_text("x", encoding="utf-8")
    (folder / "Book Extra Extra Extra.pdf").write_text("x", encoding="utf-8")

    verdicts = {
        verdict.relative: verdict
        for verdict in classify(books, tmp_path, folder)
    }

    assert verdicts["Book.pdf"].category == CATEGORY_NEW
    assert verdicts["Book.pdf"].matches == ()
    assert verdicts["Book One Extra.pdf"].category == CATEGORY_SIMILAR
    assert verdicts["Book Extra Extra Extra.pdf"].category == CATEGORY_NEW


def test_classify_empty_folder_returns_nothing(books, tmp_path):
    """Пустая папка новинок не даёт ни одного вердикта."""
    assert classify(books, tmp_path, tmp_path) == []


def test_new_books_log_path(tmp_path):
    """Отчёт scan лежит в _logs/new-books.log."""
    assert new_books_log_path(tmp_path) == tmp_path / "_logs" / "new-books.log"


def test_write_report_format(books, tmp_path):
    """new-books.log содержит сводку и разделы по категориям в заданном формате."""
    folder = tmp_path / "new"
    folder.mkdir()
    (folder / "Book One.pdf").write_text("x", encoding="utf-8")
    (folder / "Zebra.pdf").write_text("x", encoding="utf-8")
    verdicts = classify(books, tmp_path, folder)

    path = write_report(tmp_path, folder, verdicts, catalog_size=3)

    assert path == tmp_path / "_logs" / "new-books.log"
    assert path.read_text(encoding="utf-8") == (
        f"папка: {folder}\n"
        f"каталог: {tmp_path} — книг: 3\n"
        "уже есть: 1   похоже: 0   новое: 1\n"
        "\n"
        "## УЖЕ ЕСТЬ\n"
        "\n"
        "Book One.pdf\n"
        "--------------------\n"
        "(тот же файл — точное совпадение с каталогом)\n"
        "\n"
        "## ПОХОЖЕ\n"
        "\n"
        "(нет)\n"
        "\n"
        "## НОВЫЕ\n"
        "\n"
        "Zebra.pdf\n"
    )


def test_format_summary(books, tmp_path):
    """Краткая сводка показывает счётчики, совпадение, новинку и путь отчёта."""
    folder = tmp_path / "new"
    folder.mkdir()
    (folder / "Book One.pdf").write_text("x", encoding="utf-8")
    (folder / "Zebra.pdf").write_text("x", encoding="utf-8")
    verdicts = classify(books, tmp_path, folder)

    log_path = tmp_path / "_logs" / "new-books.log"
    lines = format_summary(folder, verdicts, log_path=log_path)

    assert lines[0] == f"scan: {folder} — книг: 2"
    assert lines[1] == "уже есть: 1, похоже: 0, новое: 1"
    assert any("(тот же файл)" in line for line in lines)
    assert "  Zebra.pdf" in lines
    assert lines[-1] == f"отчёт: {log_path}"


def test_format_summary_limits_long_lists():
    """Длинный список в сводке обрезается и сообщает, сколько ещё есть в отчёте."""
    verdicts = [
        Verdict(relative=f"file{i}.pdf", category=CATEGORY_NEW) for i in range(25)
    ]

    lines = format_summary("_new", verdicts, show_limit=20)

    assert "новое (25):" in lines
    assert "  …и ещё 5 — в отчёте" in lines


def test_classify_keeps_exact_and_matches_together(books, tmp_path):
    """Точное совпадение не мешает соседнему файлу получить категорию «похоже»."""
    folder = tmp_path / "new"
    folder.mkdir()
    (folder / "Book One.pdf").write_text("x", encoding="utf-8")
    (folder / "Book One Extra.pdf").write_text("x", encoding="utf-8")

    verdicts = {
        verdict.relative: verdict
        for verdict in classify(books, tmp_path, folder)
    }

    assert verdicts["Book One.pdf"].exact is True
    assert verdicts["Book One Extra.pdf"].exact is False
    assert verdicts["Book One Extra.pdf"].category == CATEGORY_SIMILAR
