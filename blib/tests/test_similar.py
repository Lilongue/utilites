"""Похожесть имён, отбор top-N, скан папки и формат similar.log."""

import pytest

from blib.library import KIND_FOLDER, Book
from blib.similar import (
    Match,
    find_similar,
    find_similar_prepared,
    format_match,
    prepare,
    scan_folder,
    similar_log_path,
    similarity,
    write_similar_log,
)


def _book(book_id, name, patterns, path=None):
    return Book(book_id, name, list(patterns), path or name, "")


def test_prepared_search_matches_plain_search():
    """Подготовленный поиск даёт тот же результат, что и обычный."""
    books = [
        _book(1, "Book One.pdf", ["Book", "One"]),
        _book(2, "Book Two.pdf", ["Book", "Two"]),
        _book(3, "Cooking.pdf", ["Cooking"]),
    ]

    plain = find_similar(books, "Book One 1985.pdf", limit=5)
    prepared = find_similar_prepared(prepare(books), "Book One 1985.pdf", limit=5)

    assert prepared == plain


def test_similarity_of_identical_patterns_is_100():
    """Совпадающие наборы слов имеют сходство 100 %."""
    assert similarity(["High", "energy", "PMT"], ["High", "energy", "PMT"]) == 100


def test_similarity_is_case_insensitive():
    """Сходство не зависит от регистра слов."""
    assert similarity(["Война", "и", "мир"], ["война", "МИР"]) == 66


def test_similarity_uses_maximum_length():
    """Знаменатель сходства — длина большего набора паттернов."""
    assert similarity(["A", "B"], ["A", "B", "C", "D"]) == 50


def test_similarity_counts_duplicate_book_patterns():
    """Повторы в паттернах книги учитываются при расчёте сходства."""
    assert similarity(["A", "A"], ["A"]) == 100


def test_similarity_without_patterns_is_zero():
    """Если один из наборов пуст, сходство равно нулю."""
    assert similarity([], []) == 0
    assert similarity([], ["Book"]) == 0


def test_find_similar_orders_by_score():
    """Результаты поиска отсортированы по убыванию сходства."""
    books = [
        _book(1, "Book One.pdf", ["Book", "One"]),
        _book(2, "Book Two.pdf", ["Book", "Two"]),
        _book(3, "Cooking.pdf", ["Cooking"]),
    ]

    matches = find_similar(books, "Book One.pdf", limit=5, threshold=30)

    assert [(match.score, match.book.id) for match in matches] == [(100, 1), (50, 2)]


def test_default_threshold_cuts_single_common_word():
    """Одно общее слово из двух (50 %) — ниже порога 60 %: это шум."""
    books = [
        _book(1, "Book One.pdf", ["Book", "One"]),
        _book(2, "Book Two.pdf", ["Book", "Two"]),
    ]

    matches = find_similar(books, "Book One.pdf", limit=5)

    assert [match.book.id for match in matches] == [1]


def test_find_similar_skips_extension_in_query():
    """Расширение файла в запросе не мешает найти точное совпадение."""
    books = [_book(1, "Book One.pdf", ["Book", "One"])]

    assert find_similar(books, "Book One.pdf", limit=5)[0].score == 100


def test_find_similar_accepts_path_and_case():
    """Запрос может быть путём и не учитывать регистр."""
    books = [_book(1, "Book One.pdf", ["Book", "One"])]

    matches = find_similar(books, r"F:\lib\dir\book ONE.pdf", limit=5)

    assert matches[0].score == 100


def test_find_similar_threshold_cuts_noise():
    """Порог 51 % отсекает совпадение с оценкой 50 %."""
    books = [
        _book(1, "Book One.pdf", ["Book", "One"]),
        _book(2, "Book Two.pdf", ["Book", "Two"]),
    ]

    matches = find_similar(books, "Book One.pdf", limit=5, threshold=51)

    assert [match.book.id for match in matches] == [1]


def test_find_similar_threshold_zero_keeps_zero_scores():
    """При пороге 0 в выдачу попадают даже нулевые совпадения."""
    books = [_book(1, "Book One.pdf", ["Book", "One"]), _book(2, "Cooking.pdf", ["Cooking"])]

    matches = find_similar(books, "Book One.pdf", limit=5, threshold=0)

    assert [match.score for match in matches] == [100, 0]


def test_find_similar_limit():
    """Параметр limit ограничивает число результатов поиска."""
    books = [
        _book(1, "Book One.pdf", ["Book", "One"]),
        _book(2, "Book Two.pdf", ["Book", "Two"]),
    ]

    assert len(find_similar(books, "Book.pdf", limit=1, threshold=30)) == 1


def test_find_similar_keeps_catalog_order_on_equal_scores():
    """При равной оценке результаты остаются в порядке каталога."""
    books = [
        _book(1, "Book One.pdf", ["Book", "One"]),
        _book(2, "Book Two.pdf", ["Book", "Two"]),
    ]

    matches = find_similar(books, "Book.pdf", limit=5, threshold=30)

    assert [match.book.id for match in matches] == [1, 2]


def test_find_similar_empty_query():
    """Пустой запрос не находит совпадений."""
    books = [_book(1, "Book One.pdf", ["Book", "One"])]

    assert find_similar(books, "", limit=5) == []


def test_format_match():
    """Строка совпадения содержит процент, имя книги и путь в скобках."""
    match = Match(book=_book(1, "Book One.pdf", ["Book"], "dir\\Book One.pdf"), score=83)

    assert format_match(match) == " 83%  Book One.pdf  [dir\\Book One.pdf]"


def test_format_match_marks_folder_book():
    """Строка папки-книги показывает её путь с завершающим /."""
    book = Book(1, "Carrie", ["Carrie"], "Комиксы\\Carrie", "", KIND_FOLDER)
    match = Match(book=book, score=100)

    assert format_match(match) == "100%  Carrie  [Комиксы\\Carrie/]"


def test_find_similar_accepts_folder_name_with_marker():
    """Запрос с завершающим / совпадает с папкой-книгой по имени."""
    books = [_book(1, "Carrie", ["Carrie"], "Комиксы\\Carrie")]

    matches = find_similar(books, "Carrie/", limit=5)

    assert [match.book.name for match in matches] == ["Carrie"]
    assert matches[0].score == 100


def test_scan_folder_keeps_only_book_files(tmp_path):
    """scan_folder отбирает книжные файлы верхнего уровня и сортирует имена."""
    for name in ("b.PDF", "A.pdf", "cover.jpg", "archive.zip", "notes.txt"):
        (tmp_path / name).write_text("x", encoding="utf-8")
    (tmp_path / "dir.pdf").mkdir()

    assert scan_folder(tmp_path) == ["A.pdf", "archive.zip", "b.PDF", "notes.txt"]


def test_scan_folder_returns_folder_book_as_item(tmp_path):
    """scan_folder возвращает папку-книгу одной записью с завершающим /."""
    comic = tmp_path / "Comic"
    comic.mkdir()
    (comic / ".book").write_text("", encoding="utf-8")
    (comic / "01.jpg").write_text("x", encoding="utf-8")

    assert scan_folder(tmp_path) == ["Comic/"]


def test_scan_folder_missing_raises(tmp_path):
    """Сканирование несуществующей папки выбрасывает OSError."""
    with pytest.raises(OSError):
        scan_folder(tmp_path / "missing")


def test_similar_log_path_is_under_logs(tmp_path):
    """Отчёт similar.log расположен в подпапке _logs."""
    assert similar_log_path(tmp_path) == tmp_path / "_logs" / "similar.log"


def test_write_similar_log_format(tmp_path):
    """similar.log содержит запросы, разделители, совпадения и пометку об их отсутствии."""
    book = _book(1, "Book One.pdf", ["Book"], "dir\\Book One.pdf")

    path = write_similar_log(
        tmp_path,
        [("Book One.pdf", [Match(book=book, score=83)]), ("Zebra.pdf", [])],
    )

    assert path == tmp_path / "_logs" / "similar.log"
    assert path.read_text(encoding="utf-8") == (
        "Book One.pdf\n"
        "--------------------\n"
        " 83%  Book One.pdf  [dir\\Book One.pdf]\n"
        "\n"
        "Zebra.pdf\n"
        "--------------------\n"
        "(нет совпадений выше порога)\n"
    )


def test_write_similar_log_without_entries_creates_empty_file(tmp_path):
    """Без запросов создаётся пустой файл similar.log."""
    path = write_similar_log(tmp_path, [])

    assert path.exists()
    assert path.read_text(encoding="utf-8") == ""
