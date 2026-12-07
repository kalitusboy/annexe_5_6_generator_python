import unittest
from app.french import to_words, amount_in_digits, amount_in_words
from app import rules


class FrenchTests(unittest.TestCase):
    def test_template_sample(self):
        self.assertEqual(amount_in_words(280000), "DEUX CENT QUATRE VINGT MILLE DINARS (EN LETTRES)")
        self.assertEqual(amount_in_digits(280000), "280.000.00")

    def test_cases(self):
        cases = {420000: "QUATRE CENT VINGT MILLE", 700000: "SEPT CENT MILLE",
                 1000: "MILLE", 21: "VINGT ET UN", 71: "SOIXANTE ET ONZE", 81: "QUATRE VINGT UN",
                 91: "QUATRE VINGT ONZE", 80: "QUATRE VINGTS", 200: "DEUX CENTS",
                 1_000_000: "UN MILLION", 2_500_000: "DEUX MILLIONS CINQ CENT MILLE",
                 99999: "QUATRE VINGT DIX NEUF MILLE NEUF CENT QUATRE VINGT DIX NEUF",
                 0: "ZERO", 101: "CENT UN", 380000: "TROIS CENT QUATRE VINGT MILLE"}
        for n, w in cases.items():
            self.assertEqual(to_words(n), w, n)


class RulesTests(unittest.TestCase):
    def test_t1(self):
        lg = rules.compute(700000, 60, 40, "t1", "talia")
        self.assertEqual((lg.amount, lg.is_t1, lg.is_t2), (420000, True, False))
        self.assertEqual((lg.pct2_num, lg.rubrique1), ("0 %", "ACHEVEMENT DES POTEAUX"))

    def test_t2(self):
        lg = rules.compute(700000, 60, 40, "t2", "ardhi")
        self.assertEqual((lg.amount, lg.is_t1, lg.is_t2), (280000, False, True))
        self.assertEqual(lg.rubrique2, "ACHEVEMENT DES POTEAUX")

    def test_both(self):
        lg = rules.compute(700000, 60, 40, "both", "talia")
        self.assertEqual((lg.amount, lg.is_t1, lg.is_t2), (700000, True, True))
        self.assertEqual(lg.amount_txt, "SEPT CENT MILLE DINARS (EN LETTRES)")


if __name__ == "__main__":
    unittest.main()
