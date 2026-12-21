import unittest
from inspect_ai4i import parse


class SchemaTests(unittest.TestCase):
    row = "1,M1,M,298,310,1500,40,100,0,0,0,0,0,0".split(",")

    def test_valid(self):
        self.assertEqual(parse(self.row)[5], 1500)

    def test_invalid(self):
        for index, value in [(2, "X"), (4, ""), (5, "bad"), (8, "2")]:
            row = self.row.copy()
            row[index] = value
            with self.subTest(index=index), self.assertRaises(ValueError):
                parse(row)

    def test_short(self):
        with self.assertRaises(ValueError):
            parse(self.row[:-1])
