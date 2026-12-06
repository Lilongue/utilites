import pytest

from blib.library import (
    KIND_FOLDER,
    Book,
    LibraryFormatError,
    load_log,
    log_path,
    parse,
    save_log,
    serialize,
)


def test_save_and_load_roundtrip(tmp_path):
    books = [
        Book(
            1,
            "Book; part, two.pdf",
            ["Book", "part, two"],
            r"dir\Book; part, two.pdf",
            "A; B, C",
        ),
        Book(2, "Простая.fb2", ["Простая"], "Простая.fb2", ""),
    ]

    save_log(tmp_path, books)

    assert load_log(tmp_path) == books


def test_line_format(tmp_path):
    path = save_log(tmp_path, [Book(1, "Book.pdf", ["Book"], r"dir\Book.pdf", "")])

    assert path == log_path(tmp_path)
    assert path.read_text(encoding="utf-8") == "1;Book.pdf;Book;dir\\Book.pdf;\n"


def test_escaping_is_written(tmp_path):
    path = save_log(tmp_path, [Book(1, "A;B,C.pdf", ["A;B", "C"], "A;B,C.pdf", "")])

    text = path.read_text(encoding="utf-8")
    assert r"A\;B\,C.pdf" in text
    assert r"A\;B,C" in text


def test_parse_escaped_separators():
    line = r"1;A\;B\,C.pdf;A\;B\,C;dir\A\;B\,C.pdf;"

    assert parse(line, line_no=1) == Book(1, "A;B,C.pdf", ["A;B,C"], r"dir\A;B,C.pdf", "")


def test_load_skips_blank_lines(tmp_path):
    log_path(tmp_path).write_text(
        "1;A.pdf;A;a.pdf;\n\n\n2;B.pdf;B;b.pdf;\n", encoding="utf-8"
    )

    assert [book.id for book in load_log(tmp_path)] == [1, 2]


def test_load_accepts_crlf_and_bom(tmp_path):
    log_path(tmp_path).write_bytes("\ufeff1;A.pdf;A;a.pdf;\r\n".encode("utf-8"))

    assert load_log(tmp_path) == [Book(1, "A.pdf", ["A"], "a.pdf", "")]


def test_load_missing_log_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_log(tmp_path)


def test_malformed_id_reports_line():
    with pytest.raises(LibraryFormatError, match="строка 1"):
        parse("not-an-id;A.pdf;A;a.pdf;", line_no=1)


def test_malformed_field_count_reports_line():
    with pytest.raises(LibraryFormatError, match="ожидалось 5 полей"):
        parse("1;A.pdf;A;a.pdf", line_no=1)


def test_bad_line_is_skipped_and_reported(tmp_path):
    log_path(tmp_path).write_text(
        "1;A.pdf;A;a.pdf;\nмусор\n2;B.pdf;B;b.pdf;\n", encoding="utf-8"
    )
    errors = []

    books = load_log(tmp_path, on_error=errors.append)

    assert [book.id for book in books] == [1, 2]
    assert len(errors) == 1
    assert "строка 2" in errors[0]


def test_bad_line_goes_to_stderr_by_default(tmp_path, capsys):
    log_path(tmp_path).write_text("мусор\n", encoding="utf-8")

    assert load_log(tmp_path) == []

    err = capsys.readouterr().err
    assert "library.log: строка 1" in err


def test_legacy_absolute_path_is_preserved():
    book = parse(r"1;Old.pdf;Old;F:\temp\Old.pdf;", line_no=1)

    assert book.path == r"F:\temp\Old.pdf"


def test_empty_patterns_field_gives_empty_list():
    assert parse(r"1;Book.pdf;;dir\Book.pdf;", line_no=1).patterns == []


def test_serialize_and_parse_are_inverse():
    book = Book(7, "A;B,C.pdf", ["A;B", "C"], r"x\y;z,w.pdf", "Автор; Псевдоним")

    assert parse(serialize(book), line_no=1) == book


def test_folder_book_roundtrip_through_log(tmp_path):
    book = Book(1, "Carrie", ["Carrie"], r"Комиксы\Carrie", "", KIND_FOLDER)

    path = save_log(tmp_path, [book])

    assert path.read_text(encoding="utf-8") == "1;Carrie;Carrie;Комиксы\\Carrie/;\n"
    assert load_log(tmp_path) == [book]


def test_legacy_line_has_file_kind():
    assert parse("1;A.pdf;A;a.pdf;", line_no=1).kind == "file"
