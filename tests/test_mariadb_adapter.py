import unittest

from personal_assistant.mariadb import HybridRow, translate_sql


class MariaDBAdapterTests(unittest.TestCase):
    def test_sqlite_insert_ignore_and_replace_translation(self):
        self.assertEqual(
            translate_sql("INSERT OR IGNORE INTO sample(value) VALUES(?)"),
            "INSERT IGNORE INTO sample(value) VALUES(%s)",
        )
        self.assertEqual(
            translate_sql("INSERT OR REPLACE INTO sample(value) VALUES(?)"),
            "REPLACE INTO sample(value) VALUES(%s)",
        )

    def test_sqlite_upsert_translation(self):
        sql = ("INSERT INTO tool_registry(id,name) VALUES(?,?) "
               "ON CONFLICT(id) DO UPDATE SET name=excluded.name")
        self.assertEqual(
            translate_sql(sql),
            "INSERT INTO tool_registry(id,name) VALUES(%s,%s) "
            "ON DUPLICATE KEY UPDATE name=VALUES(name)",
        )

    def test_placeholder_inside_quoted_text_is_preserved(self):
        self.assertEqual(
            translate_sql("SELECT '?' AS literal, value FROM sample WHERE id=?"),
            "SELECT '?' AS literal, value FROM sample WHERE id=%s",
        )

    def test_hybrid_row_supports_mapping_and_sqlite_numeric_access(self):
        row = HybridRow({"id": 9, "name": "Qwen"})
        self.assertEqual(row["id"], 9)
        self.assertEqual(row[0], 9)
        self.assertEqual(row[1], "Qwen")
        self.assertEqual(dict(row), {"id": 9, "name": "Qwen"})


if __name__ == "__main__":
    unittest.main()
