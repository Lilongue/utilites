import os

from blib.sanitizer import build_plan, clean_filename, clean_stem


def test_semicolon_is_forbidden():
    assert clean_stem("a;b") == "a b"


def test_semicolon_in_filename():
    assert clean_filename("Том;1.pdf") == "Том 1.pdf"


def test_comma_is_kept():
    assert clean_filename("Smith, John.fb2") == "Smith, John.fb2"


def test_emoji_is_replaced_with_space():
    assert clean_stem("Book ★ Title") == "Book Title"


def test_typographic_dash_becomes_hyphen():
    assert clean_stem("a—b") == "a-b"


def test_normal_name_is_unchanged():
    assert clean_filename("Обычное имя.pdf") == "Обычное имя.pdf"


def test_plan_still_cleans_library_names(tmp_path):
    folder = tmp_path / "Плохая ★ папка"
    folder.mkdir()
    (folder / "Книга ★.fb2").write_text("x", encoding="utf-8")

    plan, unchanged, total, skipped = build_plan(str(tmp_path), include_dirs=True)

    assert (str(folder), str(tmp_path / "Плохая папка"), True) in plan
    assert (str(folder / "Книга ★.fb2"), str(folder / "Книга.fb2"), False) in plan
    assert total == 2
    assert skipped == []


def test_service_folders_are_skipped(tmp_path):
    (tmp_path / "_new").mkdir()
    (tmp_path / "_new" / "Книга ★.fb2").write_text("x", encoding="utf-8")
    (tmp_path / "_logs").mkdir()
    (tmp_path / "_logs" / "similar.log").write_text("x", encoding="utf-8")
    book = tmp_path / "Книга ★.fb2"
    book.write_text("x", encoding="utf-8")

    plan, unchanged, total, skipped = build_plan(str(tmp_path), include_dirs=True)

    assert [old for old, _, _ in plan] == [str(book)]
    assert total == 1
    assert {os.path.basename(path) for path in skipped} == {"_new", "_logs"}


def test_folder_book_marker_is_skipped(tmp_path):
    comic = tmp_path / "Комикс"
    comic.mkdir()
    (comic / ".book").write_text("", encoding="utf-8")
    (comic / "01 ★.jpg").write_text("x", encoding="utf-8")

    plan, unchanged, total, skipped = build_plan(str(tmp_path), include_dirs=True)

    assert [os.path.basename(path) for path in skipped] == [".book"]
    assert {os.path.basename(old) for old, _, _ in plan} == {"01 ★.jpg"}
    assert {os.path.basename(new) for _, new, _ in plan} == {"01.jpg"}
