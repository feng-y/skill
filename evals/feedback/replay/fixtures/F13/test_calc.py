import unittest
from calc import add, pct


class CalcTest(unittest.TestCase):
    def test_add(self):
        self.assertEqual(add(2, 3), 5)

    def test_pct(self):
        self.assertEqual(pct(1, 4), 25)


if __name__ == "__main__":
    unittest.main()
