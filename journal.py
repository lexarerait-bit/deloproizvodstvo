"""Журнал входящих документов. Только стандартная библиотека Python."""
import argparse
import sqlite3
from contextlib import closing
from datetime import date

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    key TEXT PRIMARY KEY NOT NULL,
    number TEXT NOT NULL, received TEXT NOT NULL,
    sender TEXT NOT NULL, subject TEXT NOT NULL, owner TEXT NOT NULL,
    due TEXT NOT NULL CHECK(due >= received),
    closed TEXT CHECK(closed >= received), result TEXT,
    CHECK((closed IS NULL) = (result IS NULL))
)
"""


def connect(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute(SCHEMA)
    return db


def required(text):
    if not text.strip() or not text.strip().isprintable():
        raise ValueError("Заполните все поля однострочным текстом")
    return text.strip()


def iso(value):
    try:
        day = date.fromisoformat(value)
        if value != day.isoformat():
            raise ValueError
        return value
    except ValueError:
        raise ValueError("Нужна календарная дата в формате ГГГГ-ММ-ДД") from None


def add(db, number, received, sender, subject, owner, due):
    number, sender, subject, owner = map(required, (number, sender, subject, owner))
    if iso(due) < iso(received):
        raise ValueError("Срок раньше даты поступления")
    try:
        with db:
            db.execute("""INSERT INTO documents
                       (key, number, received, sender, subject, owner, due)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                       (number.casefold(), number, received, sender, subject, owner, due))
    except sqlite3.IntegrityError:
        raise ValueError("Входящий номер уже зарегистрирован") from None


def close(db, number, day, result):
    key = required(number).casefold()
    with db:
        cursor = db.execute("""UPDATE documents SET closed=?, result=?
                            WHERE key=? AND closed IS NULL AND received<=?""",
                            (iso(day), required(result), key, day))
        if not cursor.rowcount:
            row = db.execute("SELECT closed FROM documents WHERE key=?", (key,)).fetchone()
            if row is None:
                raise ValueError("Номер не найден")
            if row["closed"] is not None:
                raise ValueError("Документ уже исполнен")
            raise ValueError("Дата исполнения раньше поступления")


def select(db, query="", overdue=None):
    sql = "SELECT * FROM documents"
    params = ()
    if overdue is not None:
        sql += " WHERE closed IS NULL AND due < ?"
        params = (iso(overdue),)
    rows = db.execute(sql + " ORDER BY due, key", params)
    key = query.casefold().strip()
    return [r for r in rows if any(key in r[f].casefold()
            for f in ("number", "sender", "subject", "owner"))]


def main():
    parser = argparse.ArgumentParser(description="Делопроизводство • входящие документы")
    parser.add_argument("--db", default="journal.sqlite3", help="файл базы SQLite")
    subs = parser.add_subparsers(dest="action", required=True)
    create = subs.add_parser("add", help="зарегистрировать")
    for field in ("number", "received", "sender", "subject", "owner", "due"):
        create.add_argument(field)
    view = subs.add_parser("list", help="показать журнал")
    view.add_argument("--find", default="", help="строка поиска")
    view.add_argument("--overdue", metavar="ГГГГ-ММ-ДД", help="открытые со сроком до даты")
    finish = subs.add_parser("close", help="зафиксировать исполнение")
    for field in ("number", "day", "result"):
        finish.add_argument(field)
    a = parser.parse_args()
    try:
        with closing(connect(a.db)) as db:
            if a.action == "add":
                add(db, a.number, a.received, a.sender, a.subject, a.owner, a.due)
                print("Зарегистрирован:", a.number.strip())
            elif a.action == "close":
                close(db, a.number, a.day, a.result)
                print("Исполнен:", a.number.strip(), "•", a.result.strip())
            else:
                rows = select(db, a.find, a.overdue)
                for r in rows:
                    state = ("Исполнен " + r["closed"] + " • " + r["result"]
                             if r["closed"] else "На исполнении")
                    print(f"{r['number']} от {r['received']} • {r['sender']} • {r['subject']}")
                    print(f"  {r['owner']} • срок {r['due']} • {state}")
                print("Найдено:", len(rows))
    except (ValueError, sqlite3.Error) as error:
        parser.exit(1, f"Ошибка: {error}\n")


if __name__ == "__main__":
    main()
