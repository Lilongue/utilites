"""Точка входа консольной утилиты blib.

Шаг 0.3: определить корень библиотеки, прочитать ``library.log`` из корня
(если его нет — собрать каталог и сохранить) и показать итог. Команды
REPL (``calc``/``many``) появятся на шаге 0.4.
"""

from __future__ import annotations

import argparse
import sys

from blib import __version__
from blib.catalog import collect_books
from blib.library import load_log, log_path, save_log
from blib.root import RootError, resolve_root


def _configure_streams() -> None:
    """UTF-8 для вывода: в консоли Windows иначе можно получить кракозябры."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="blib",
        description="Личный офлайн-каталог книг: корень, каталог, library.log.",
    )
    parser.add_argument(
        "path",
        nargs="?",
        metavar="ПАПКА",
        help="корень библиотеки; если не задан — буфер обмена, затем текущая папка",
    )
    parser.add_argument("--version", action="version", version=f"blib {__version__}")
    return parser


def main(argv=None) -> int:
    _configure_streams()
    args = build_parser().parse_args(argv)

    try:
        root, source = resolve_root(args.path)
    except RootError as error:
        print(f"blib: {error}", file=sys.stderr)
        return 2

    target = log_path(root)
    try:
        if target.exists():
            books = load_log(root)
            action = "загружен"
        else:
            books = collect_books(root)
            save_log(root, books)
            action = "собран"
    except OSError as error:
        print(f"blib: {error}", file=sys.stderr)
        return 1

    print(f"Корень:      {root} ({source})")
    print(f"library.log: {target} — {action}, книг: {len(books)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
