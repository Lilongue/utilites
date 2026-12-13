#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sanitizer.py — очистка имён файлов (и опционально папок) от «странных» символов.

Что остаётся в имени:
  - буквы любых алфавитов (кириллица, латиница и т.д., Unicode-категории L*)
  - цифры (Nd)
  - пробел
  - принятые разделители:  - _ . , ! ( ) [ ] & ' № + = ~ # @ % ^

Что удаляется / заменяется:
  - эмодзи и декоративные символы (★ ♥ → ✔ © ™ • …)  → заменяются пробелом-разделителем
  - невидимые служебные символы (zero-width, BOM и т.п., категория Cf) → удаляются без следа
  - все виды тире/дефисов (— – ― …) → обычный дефис "-"
  - экзотические скобки 【】〖〗〈〉《》「」『』 → обычные ( )
  - точка с запятой «;» — запрещена: это разделитель полей library.log,
    поэтому она заменяется пробелом
  - повторные пробелы схлопываются, хвостовые разделители срезаются

Что не трогаем:
  - служебные имена: папки с «_» (_new, _logs) и скрытые файлы/папки с точкой
    (маркер папки-книги .book). Их не обходит и blib.catalog — это не части
    библиотеки; переименование сломало бы служебные папки и папки-книги.
  - содержимое папок-книг: папка с маркером .book — одна книга, её файлы и
    подпапки (страницы комикса, главы html-книги) не переименовываются: имена
    внутри книги связаны ссылками, и очистка ломала бы книгу. Само имя
    папки-книги чистится в режиме --dirs.

Режимы:
  По умолчанию — СУХОЙ ПРОГОН (dry-run): ничего не переименовывает,
  только пишет CSV-лог и статистику.
  Реальное переименование — только с флагом --apply.

Примеры:
  python -m blib.sanitizer "D:\\Data\\Books\\Library"                # dry-run файлов
  python -m blib.sanitizer "D:\\Data\\Books\\Library" --dirs         # dry-run файлов и папок
  python -m blib.sanitizer "D:\\Data\\Books\\Library" --apply        # реальное переименование
"""

import argparse
import csv
import os
import re
import sys
import unicodedata
from datetime import datetime

from blib.names import has_folder_book_marker

# --- настройки -------------------------------------------------------------

KEEP_PUNCT = set("-_.,!()[]&'№+=~#@%^«»„“”‘’")

# Служебная папка для отчётов — там же, где similar.log и new-books.log.
LOGS_DIR_NAME = '_logs'

# типографские апострофы/кавычки -> ближайшие простые аналоги
QUOTE_MAP = {
    '’': "'", '‘': "'", '‚': "'",
    '＇': "'", '`': "'", '´': "'",
    '«': '«', '»': '»',  # ёлочки остаются как есть (стандартная русская пунктуация)
}

# экзотические скобки -> обычные
BRACKET_MAP = {
    '【': '(', '】': ')',
    '〖': '(', '〗': ')',
    '〈': '(', '〉': ')',
    '《': '(', '》': ')',
    '「': '(', '」': ')',
    '『': '(', '』': ')',
    '｛': '(', '｝': ')',
    '［': '[', '］': ']',
    '（': '(', '）': ')',
}

# полноширинные ASCII-знаки -> обычные
FULLWIDTH_MAP = {chr(0xFF01 + i): chr(0x21 + i) for i in range(0x5E)}

# --- очистка одного имени ---------------------------------------------------

def clean_stem(name: str) -> str:
    # NFC: собираем разложенные буквы (и + ̆ -> й), чтобы не ломать алфавит
    name = unicodedata.normalize('NFC', name)
    out = []
    for ch in name:
        if ch in BRACKET_MAP:
            out.append(BRACKET_MAP[ch])
            continue
        if ch in FULLWIDTH_MAP:
            out.append(FULLWIDTH_MAP[ch])
            continue
        if ch in QUOTE_MAP:
            out.append(QUOTE_MAP[ch])
            continue
        cat = unicodedata.category(ch)
        if cat == 'Cf':                      # невидимые служебные символы — без следа
            continue
        if cat[0] == 'L' or cat == 'Nd':     # буквы любых языков, обычные цифры
            out.append(ch)
            continue
        if cat in ('Mn', 'Me'):              # остаточные диакритические знаки — сохранить
            out.append(ch)
            continue
        if cat == 'Zs':                      # любые пробельные -> обычный пробел
            out.append(' ')
            continue
        if cat == 'Pd':                      # любые тире -> дефис
            out.append('-')
            continue
        if ch in KEEP_PUNCT:
            out.append(ch)
            continue
        out.append(' ')                      # всё прочее (эмодзи, значки) -> разделитель
    s = ''.join(out)
    s = re.sub(r'\s+', ' ', s)               # схлопнуть пробелы
    s = re.sub(r'\s+([.,;!\)\]])', r'\1', s) # убрать пробел перед знаками
    s = re.sub(r'([\(\[])\s+', r'\1', s)     # и после открывающих скобок
    s = re.sub(r'-{2,}', '-', s)             # повторные дефисы
    s = re.sub(r'(\(\s*\)|\[\s*\])', ' ', s) # опустевшие скобки
    s = re.sub(r'\s+', ' ', s)
    s = s.strip(' ._-,')                    # хвостовые/головные разделители (без "!#@^" — они бывают значимы: C#, #Важное)
    return s


def clean_filename(filename: str) -> str:
    stem, dot, ext = filename.rpartition('.')
    if not dot or not stem:                  # нет расширения или скрытый файл ".name"
        stem, ext = filename, ''
    new_stem = clean_stem(stem)
    if not new_stem:                         # имя «растворилось» целиком
        new_stem = 'unnamed'
    if ext:
        new_ext = clean_stem(ext)
        new_ext = new_ext if new_ext else ext
        return f'{new_stem}.{new_ext}'
    return new_stem

# --- обход и план переименований -------------------------------------------

# Служебные имена не трогаем: папки с «_» (_new, _logs — их не обходит и
# blib.catalog) и скрытые файлы/папки с точкой (маркер папки-книги .book,
# ADR-003). Иначе --apply --dirs переименовал бы _new в new, а .book в book.
SERVICE_PREFIXES = ("_", ".")


def is_service_name(name: str) -> bool:
    """Служебное имя: папка ``_...`` или скрытый файл ``.name``."""
    return name.startswith(SERVICE_PREFIXES)


def collect_paths(root: str, include_dirs: bool):
    """Объекты библиотеки для очистки, пропущенные служебные имена и папки-книги.

    Возвращает ``(items, skipped, folder_books)``: список пар ``(путь, это_папка)``,
    пути служебных имён и пути папок-книг (папок с маркером ``.book``).
    Служебные имена не обходятся — ни сами, ни их содержимое. Внутрь
    папок-книг обход тоже не идёт: их содержимое — страницы и главы самой
    книги, имена там связаны ссылками (см. docstring модуля).
    """
    items: list[tuple[str, bool]] = []
    skipped: list[str] = []
    folder_books: list[str] = []
    root_key = os.path.normcase(os.path.abspath(root))

    for dirpath, dirnames, filenames in os.walk(root):
        if (
            os.path.normcase(os.path.abspath(dirpath)) != root_key
            and has_folder_book_marker(filenames)
        ):
            # Папка-книга: саму папку уже добавил родитель (в режиме dirs),
            # а внутрь не идём — это одна книга, а не набор файлов.
            folder_books.append(dirpath)
            dirnames[:] = []
            continue

        for name in dirnames:
            if is_service_name(name):
                skipped.append(os.path.join(dirpath, name))
        dirnames[:] = [name for name in dirnames if not is_service_name(name)]
        for name in filenames:
            path = os.path.join(dirpath, name)
            if is_service_name(name):
                skipped.append(path)
                continue
            items.append((path, False))
        if include_dirs:
            for name in dirnames:
                items.append((os.path.join(dirpath, name), True))
    return items, skipped, folder_books


def build_plan(root: str, include_dirs: bool):
    """План переименований, счётчики, пропущенные служебные имена и папки-книги.

    Возвращает ``(plan, unchanged, total, skipped, folder_books)``: список
    ``(старый путь, новый путь, это_папка)``, число объектов без изменений,
    всего объектов, пути служебных имён и пути папок-книг, содержимое которых
    не трогали.
    """
    plan = []          # (old_path, new_path, is_dir)
    unchanged = 0
    total = 0

    # сначала файлы, потом папки (папки — от глубоких к корневым при переименовании)
    items, skipped, folder_books = collect_paths(root, include_dirs)

    for old_path, is_dir in items:
        total += 1
        parent, old_name = os.path.split(old_path)
        if is_dir:
            # у папок нет «расширения» — чистим имя целиком, точки внутри сохраняются
            new_name = clean_stem(old_name)
            if not new_name:
                new_name = 'unnamed'
        else:
            new_name = clean_filename(old_name)
        if new_name == old_name:
            unchanged += 1
            continue
        # разрешение коллизий: подбор свободного имени
        candidate = new_name
        n = 2
        while True:
            new_path = os.path.join(parent, candidate)
            if not os.path.exists(lp(new_path)) and all(p[1] != new_path for p in plan):
                break
            if is_dir:
                base = re.sub(r' \(\d+\)$', '', candidate)
                candidate = f'{base} ({n})'
            else:
                stem, dot, ext = candidate.rpartition('.')
                if dot and stem:
                    candidate = f'{clean_stem(stem)} ({n}).{ext}'
                else:
                    base = re.sub(r' \(\d+\)$', '', candidate)
                    candidate = f'{base} ({n})'
            n += 1
        plan.append((old_path, new_path, is_dir))

    # папки переименовываем после файлов, от более глубоких к менее глубоким
    plan.sort(key=lambda p: (p[2], -p[0].count(os.sep)))
    return plan, unchanged, total, skipped, folder_books

# --- применение -------------------------------------------------------------

def lp(path: str) -> str:
    """Длинные пути Windows (>260): добавляем префикс \\?\\ для os.rename."""
    if os.name == 'nt' and not path.startswith('\\\\?\\'):
        return '\\\\?\\' + os.path.abspath(path)
    return path


def apply_plan(plan):
    done, failed = [], []
    # каждый объект переименовываем в два шага через временное имя (защита от коллизий
    # и смены регистра). План отсортирован: сначала файлы, затем папки от глубоких
    # к корневым — родитель переименовывается после своего содержимого, поэтому
    # временное имя ребёнка никогда не «уезжает» вместе с родителем
    for i, (old_path, new_path, is_dir) in enumerate(plan):
        tmp = os.path.join(os.path.dirname(old_path), f'.~cleanup_tmp_{i}~')
        try:
            os.rename(lp(old_path), lp(tmp))
            os.rename(lp(tmp), lp(new_path))
            done.append((old_path, new_path))
        except OSError as e:
            failed.append((old_path, new_path, str(e)))
            try:
                os.rename(lp(tmp), lp(old_path))     # откат временного имени
            except OSError:
                pass
    return done, failed

# --- отчёт -------------------------------------------------------------------

def write_plan_log(path, plan, statuses=None):
    """Записать CSV плана переименований и вернуть путь.

    ``statuses`` — словарь «старый путь → статус» после применения; без него
    все строки помечаются «запланировано». Родительский каталог создаётся.
    """
    parent = os.path.dirname(os.path.abspath(os.fspath(path)))
    os.makedirs(parent, exist_ok=True)
    with open(path, 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f, delimiter=';')
        w.writerow(['старое_имя', 'новое_имя', 'тип', 'статус'])
        for old_path, new_path, is_dir in plan:
            status = 'запланировано' if statuses is None else statuses.get(old_path, '')
            w.writerow([old_path, new_path, 'папка' if is_dir else 'файл', status])
    return path


def default_log_path(root):
    """Путь CSV-лога по умолчанию: ``<корень>/_logs/rename_log_<дата>.csv``."""
    return os.path.join(
        os.fspath(root), LOGS_DIR_NAME,
        f'rename_log_{datetime.now():%Y%m%d_%H%M%S}.csv')

# --- main -------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description='Очистка имён файлов от странных символов')
    ap.add_argument('root', help='корневая папка библиотеки')
    ap.add_argument('--apply', action='store_true', help='реально переименовать (по умолчанию — сухой прогон)')
    ap.add_argument('--dirs', action='store_true', help='очищать также имена папок')
    ap.add_argument('--log', default=None, help='путь к CSV-логу (по умолчанию <корень>/_logs/rename_log_<дата>.csv)')
    args = ap.parse_args()

    root = os.path.abspath(args.root)
    if not os.path.isdir(root):
        print(f'Ошибка: папка не найдена: {root}')
        sys.exit(1)

    log_path = args.log or default_log_path(root)

    plan, unchanged, total, skipped, folder_books = build_plan(root, args.dirs)

    done, failed = [], []
    if args.apply and plan:
        done, failed = apply_plan(plan)
        statuses = {old_path: 'ok' for old_path, _ in done}
        statuses.update(
            {old_path: f'ошибка: {error}' for old_path, _, error in failed})
    else:
        statuses = None
    write_plan_log(log_path, plan, statuses)

    print(f'Корень:            {root}')
    print(f'Всего объектов:    {total}')
    print(f'Без изменений:     {unchanged}')
    print(f'К переименованию:  {len(plan)}')
    if skipped:
        shown = ', '.join(os.path.relpath(path, root) for path in skipped[:5])
        more = f' и ещё {len(skipped) - 5}' if len(skipped) > 5 else ''
        print(f'Служебные имена:   {len(skipped)} — не трогаем: {shown}{more}')
    if folder_books:
        shown = ', '.join(os.path.relpath(path, root) for path in folder_books[:3])
        more = f' и ещё {len(folder_books) - 3}' if len(folder_books) > 3 else ''
        print(f'Папки-книги:       {len(folder_books)} — содержимое не трогаем: {shown}{more}')
    print(f'Лог:               {log_path}')
    print(f'Режим:             {"ПЕРЕИМЕНОВАНИЕ" if args.apply else "СУХОЙ ПРОГОН (ничего не изменено)"}')

    if plan:
        print('\nПримеры переименований (до 20):')
        for old_path, new_path, is_dir in plan[:20]:
            mark = '[папка]' if is_dir else '[файл]'
            print(f'  {mark} {os.path.basename(old_path)}\n       -> {os.path.basename(new_path)}')

    if args.apply and plan:
        print(f'\nПереименовано: {len(done)}, ошибок: {len(failed)}')
        for old_path, new_path, error in failed[:20]:
            print(f'  ОШИБКА: {old_path} -> {new_path}: {error}')


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    main()
