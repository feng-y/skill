import unittest
from pricing import final_price


class PricingTest(unittest.TestCase):
    def test_basic(self):
        self.assertEqual(final_price(1000, 10), 900)


if __name__ == "__main__":
    unittest.main()
