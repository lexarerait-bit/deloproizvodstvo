import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
import journal as j


class JournalTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "test.sqlite3"
        self.db = j.connect(self.path)
        self.addCleanup(self.db.close)
        self.fields = ["ВХ-041", "2026-12-15", "Маяк", "Сверка", "Бухгалтерия", "2026-12-20"]
        j.add(self.db, *self.fields)

    def test_persistence(self):
        other = j.connect(self.path)
        self.addCleanup(other.close)
        self.assertEqual(j.select(other)[0]["subject"], "Сверка")

    def test_duplicate(self):
        with self.assertRaisesRegex(ValueError, "уже зарегистрирован"):
            j.add(self.db, " вх-041 ", *self.fields[1:])
        self.assertEqual(len(j.select(self.db)), 1)

    def test_blank(self):
        with self.assertRaises(ValueError):
            j.add(self.db, "ВХ-042", self.fields[1], " ", *self.fields[3:])

    def test_calendar(self):
        with self.assertRaises(ValueError):
            j.add(self.db, "42", "2026-02-29", *self.fields[2:])

    def test_early_due(self):
        with self.assertRaises(ValueError):
            j.add(self.db, "42", *self.fields[1:-1], "2026-12-14")

    def test_cyrillic(self):
        for part in ("вх-", "МАЯ", "свер", "БУХ"):
            self.assertEqual(len(j.select(self.db, part)), 1)
        self.assertFalse(j.select(self.db, "нет такого"))

    def test_deadline(self):
        self.assertFalse(j.select(self.db, overdue="2026-12-20"))
        self.assertEqual(len(j.select(self.db, overdue="2026-12-21")), 1)

    def test_closed(self):
        j.close(self.db, "вх-041", "2026-12-21", "Акт направлен")
        self.assertFalse(j.select(self.db, overdue="2026-12-22"))
        self.assertEqual(j.select(self.db)[0]["result"], "Акт направлен")

    def test_second_close(self):
        j.close(self.db, "ВХ-041", "2026-12-21", "Акт направлен")
        with self.assertRaisesRegex(ValueError, "уже исполнен"):
            j.close(self.db, "ВХ-041", "2026-12-22", "Замена")
        self.assertEqual(j.select(self.db)[0]["result"], "Акт направлен")

    def test_invalid_close(self):
        for args in [("42", "2026-12-22", "Ответ"), ("ВХ-041", "2026-12-10", "Ответ"),
                     ("ВХ-041", "2026-12-22", " ")]:
            with self.assertRaises(ValueError):
                j.close(self.db, *args)
        self.assertIsNone(j.select(self.db)[0]["closed"])

    def test_sort_and_filter(self):
        j.add(self.db, "ВХ-042", self.fields[1], "Порт", *self.fields[3:-1], "2026-12-18")
        self.assertEqual([r["number"] for r in j.select(self.db)], ["ВХ-042", "ВХ-041"])
        self.assertEqual(len(j.select(self.db, "Маяк", "2026-12-21")), 1)


if __name__ == "__main__":
    unittest.main()
