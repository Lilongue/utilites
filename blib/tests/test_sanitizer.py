import os

from blib.sanitizer import build_plan, clean_filename, clean_stem


def test_semicolon_is_forbidden():
    """Символ ; в основе имени заменяется пробелом."""
    assert clean_stem("a;b") == "a b"


def test_semicolon_in_filename():
    """Точка с запятой в имени файла заменяется пробелом перед расширением."""
    assert clean_filename("Том;1.pdf") == "Том 1.pdf"


def test_comma_is_kept():
    """Запятая допустима и не удаляется из имени."""
    assert clean_filename("Smith, John.fb2") == "Smith, John.fb2"


def test_emoji_is_replaced_with_space():
    """Недопустимый символ заменяется пробелом и не оставляет двойных пробелов."""
    assert clean_stem("Book ★ Title") == "Book Title"


def test_typographic_dash_becomes_hyphen():
    """Типографское тире заменяется обычным дефисом."""
    assert clean_stem("a—b") == "a-b"


def test_normal_name_is_unchanged():
    """Нормальное имя файла остаётся без изменений."""
    assert clean_filename("Обычное имя.pdf") == "Обычное имя.pdf"


def test_plan_still_cleans_library_names(tmp_path):
    """План с include_dirs очищает и имена файлов, и имена папок."""
    folder = tmp_path / "Плохая ★ папка"
    folder.mkdir()
    (folder / "Книга ★.fb2").write_text("x", encoding="utf-8")

    plan, unchanged, total, skipped, folder_books = build_plan(
        str(tmp_path), include_dirs=True
    )

    assert (str(folder), str(tmp_path / "Плохая папка"), True) in plan
    assert (str(folder / "Книга ★.fb2"), str(folder / "Книга.fb2"), False) in plan
    assert total == 2
    assert skipped == []
    assert folder_books == []


def test_service_folders_are_skipped(tmp_path):
    """Служебные папки _new и _logs не попадают в план чистки."""
    (tmp_path / "_new").mkdir()
    (tmp_path / "_new" / "Книга ★.fb2").write_text("x", encoding="utf-8")
    (tmp_path / "_logs").mkdir()
    (tmp_path / "_logs" / "similar.log").write_text("x", encoding="utf-8")
    book = tmp_path / "Книга ★.fb2"
    book.write_text("x", encoding="utf-8")

    plan, unchanged, total, skipped, folder_books = build_plan(
        str(tmp_path), include_dirs=True
    )

    assert [old for old, _, _ in plan] == [str(book)]
    assert total == 1
    assert {os.path.basename(path) for path in skipped} == {"_new", "_logs"}


def test_folder_book_contents_are_not_renamed(tmp_path):
    """Папка с маркером .book — одна книга: её содержимое не переименовываем."""
    comic = tmp_path / "Комикс ★"
    comic.mkdir()
    (comic / ".book").write_text("", encoding="utf-8")
    (comic / "01 ★.jpg").write_text("x", encoding="utf-8")
    chapter = comic / "Глава ★"
    chapter.mkdir()
    (chapter / "стр ★.jpg").write_text("x", encoding="utf-8")

    plan, unchanged, total, skipped, folder_books = build_plan(
        str(tmp_path), include_dirs=True
    )

    # чистится только имя самой папки-книги, страницы и главы не трогаем
    assert [(os.path.basename(old), os.path.basename(new))
            for old, new, _ in plan] == [("Комикс ★", "Комикс")]
    assert folder_books == [str(comic)]
    assert total == 1


def test_root_marker_does_not_skip_library(tmp_path):
    """Маркер .book в самом корне ничего не меняет: корень — не книга."""
    (tmp_path / ".book").write_text("", encoding="utf-8")
    (tmp_path / "Книга ★.fb2").write_text("x", encoding="utf-8")

    plan, unchanged, total, skipped, folder_books = build_plan(
        str(tmp_path), include_dirs=False
    )

    assert [os.path.basename(old) for old, _, _ in plan] == ["Книга ★.fb2"]
    assert folder_books == []


def test_folder_book_contents_ignored_without_dirs(tmp_path):
    """Без режима dirs план по корню с папкой-книгой пуст."""
    comic = tmp_path / "Комикс"
    comic.mkdir()
    (comic / ".book").write_text("", encoding="utf-8")
    (comic / "01 ★.jpg").write_text("x", encoding="utf-8")

    plan, unchanged, total, skipped, folder_books = build_plan(
        str(tmp_path), include_dirs=False
    )

    assert plan == []
    assert total == 0
    assert folder_books == [str(comic)]
