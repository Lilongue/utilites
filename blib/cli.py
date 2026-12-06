"""Точка входа консольной утилиты blib.

Определяет корень библиотеки, читает ``library.log`` из корня (если его нет —
собирает каталог и сохраняет), показывает итог и запускает REPL с командами
``calc``, ``many`` и ``scan``. Флаг ``--no-repl`` оставляет только сводку.
"""

from __future__ import annotations

import argparse
import sys

from blib import __version__, repl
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
    parser.add_argument(
        "--no-repl",
        action="store_true",
        help="показать сводку и выйти, не запуская REPL",
    )
    return parser


def main(argv=None, *, prompt=None, out=None, paste=None) -> int:
    out = print if out is None else out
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

    out(f"Корень:      {root} ({source})")
    out(f"library.log: {target} — {action}, книг: {len(books)}")
    if args.no_repl:
        return 0
    return repl.run(books, root, prompt=prompt, out=out, paste=paste)


if __name__ == "__main__":
    sys.exit(main())
