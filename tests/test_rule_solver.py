"""Independent checks of the opening rule progression and the bounded solver."""
from calendar import isleap
from datetime import datetime, timedelta, timezone
import re
from unittest import TestCase

from skyfall.rule_solver import Constraints, atomic_total, candidate, compact, complete, extended, moon_phase, planned, satisfies, solve


class RuleSolverTests(TestCase):
    def test_opening_reserves_digit_and_element_totals(self):
        final = candidate(9)
        self.assertTrue(isleap(int(re.search(r"[0-9]{4}", final)[0])))
        self.assertEqual(sum(map(int, re.findall("[0-9]", final))), 25)
        self.assertEqual(re.findall("[A-Z][a-z]?", final), ["A", "Vp", "Ar", "Zn", "V", "I", "I"])
        self.assertEqual(atomic_total("VpepsiVII"), 2*23 + 2*53)
        self.assertEqual(atomic_total("ArZn"), 18+30)
        self.assertEqual(atomic_total("HeHOg"), 2+1+118)
        self.assertEqual(atomic_total(final), 200)

    def test_compact_plan_reuses_digits_and_element_symbols(self):
        entry = compact()
        self.assertEqual(len(entry), 18)
        self.assertLess(len(entry), len(candidate(9)))
        self.assertTrue(isleap(int(entry[:4])))
        self.assertEqual(sum(map(int, re.findall("[0-9]", entry))), 25)
        self.assertIn("!", entry)
        self.assertIn("may", entry.lower())
        self.assertIn("pepsi", entry.lower())
        self.assertEqual(re.findall("[IVXLCDM]+", entry), ["V", "VII"])
        self.assertEqual(re.findall("[A-Z][a-z]?", entry), ["V", "P", "Si", "K", "V", "I", "I"])
        self.assertEqual(atomic_total(entry), 23+15+14+19+23+53+53)
        self.assertFalse(complete(entry))
        self.assertFalse(complete(candidate(9)+"~4"))
        for i in range(len(entry)):
            self.assertFalse(complete(entry[:i]+"Z"+entry[i+1:]+"~4"))

    def test_phase_selection_and_encoding_for_all_eight_symbols(self):
        # Principal phases from USNO, with intervening dates well away from boundaries.
        samples = ("01-18T19:52", "01-22T12:00", "01-26T04:47", "01-29T12:00",
                   "02-01T22:09", "02-05T12:00", "02-09T12:43", "02-13T12:00")
        for phase, stamp in enumerate(samples):
            utc = datetime.fromisoformat(f"2026-{stamp}+00:00")
            self.assertEqual(moon_phase(utc), phase)
            self.assertEqual(moon_phase(utc.astimezone(timezone(timedelta(hours=-6)))), phase)
            self.assertEqual(planned(utc), f"{compact()}~{phase}")
            self.assertTrue(complete(planned(utc)))
            token = extended(utc)
            self.assertTrue(complete(token))
            self.assertEqual(token.replace(f"~{phase}", ""), candidate(9))
            self.assertFalse(complete(token[:-1]))
            self.assertFalse(complete(compact() + f"~{phase}VII"))
        with self.assertRaises(ValueError):
            planned(datetime(2026, 1, 18))
        for suffix in ("~", "~8", "~00", "~1\n", "~４", "~1~2", "\U0001f311", "any"):
            self.assertFalse(complete(compact() + suffix))
        self.assertFalse(complete(candidate(8) + "~1"))

    def test_opening_rules_are_revealed_in_order(self):
        months = "january february march april may june july august september october november december".split()
        entries = [candidate(rule) for rule in range(10)]
        self.assertEqual(entries[:3], [entries[0]] * 3)
        self.assertEqual(len(set(entries)), 8)
        for rule, text in enumerate(entries):
            with self.subTest(rule=rule):
                self.assertEqual(text, candidate(rule))
                self.assertRegex(text, r"\A[A-Za-z0-9!]{5,64}\Z")
                self.assertRegex(text, "[0-9]")
                if rule:
                    self.assertTrue(text.startswith(entries[rule - 1]))
                self.assertEqual(any(c.isupper() for c in text), rule >= 3)
                self.assertEqual("!" in text, rule >= 4)
                self.assertEqual(sum(int(c) for c in text if c.isdigit()) == 25, rule >= 5)
                self.assertEqual(any(month in text.lower() for month in months), rule >= 6)
                romans = re.findall("[IVXLCDM]+", text)
                self.assertEqual(bool(romans), rule >= 7)
                self.assertEqual(any(s in text.lower() for s in ("pepsi", "shell", "starbucks")), rule >= 8)
                if rule == 9:
                    # Independent of the solver's parser. The two runs represent 5 and 7.
                    self.assertEqual(romans, ["V", "VII"])
                elif rule >= 7:
                    self.assertEqual(romans, ["V"])

    def test_reject_unobserved_and_unsupported_rule_numbers(self):
        for value in (True, False, None, "9", 1.0, -1, 10, 100000):
            with self.subTest(value=value), self.assertRaises(ValueError):
                candidate(value)

    def test_alternate_words_account_for_their_digits_and_numerals(self):
        rules = Constraints(digit_sum=12, roman_product=35, uppercase=True, punctuation=True,
                            tokens=(("X3", "V9", "V2"), ("shell", "pepsi")))
        text = solve(rules, "go6")
        self.assertTrue(satisfies(text, rules))
        self.assertIn("V2", text)
        self.assertIn("VII", text)
        self.assertEqual(sum(map(int, re.findall("[0-9]", text))), 12)
        self.assertFalse(satisfies(text + "7", rules))
        self.assertFalse(satisfies(text + "aV", rules))
        self.assertFalse(satisfies(text.replace("!", ""), rules))
        self.assertEqual(solve(Constraints(digit_sum=9, tokens=(("9",), ("go9",)))), "go9")

    def test_separate_adjacent_runs_and_subtractive_roman_values(self):
        rules = Constraints(roman_product=24, tokens=(("III",),))
        text = solve(rules, "IV")
        self.assertEqual(re.findall("[IVXLCDM]+", text), ["IV", "III", "II"])
        self.assertTrue(satisfies(text, rules))
        for value, notation in ((1, "I"), (9, "IX"), (49, "XLIX"), (3999, "MMMCMXCIX")):
            self.assertEqual(solve(Constraints(roman_product=value)), notation)
        for impossible in ("IIII", "VX", "IIV", "X"):
            with self.assertRaises(ValueError):
                solve(Constraints(roman_product=24), impossible)

    def test_empty_and_full_digit_budgets(self):
        self.assertEqual(solve(Constraints(digit_sum=0)), "0")
        self.assertEqual(solve(Constraints(digit_sum=576)), "9" * 64)
        self.assertEqual(len(solve(Constraints(min_length=64))), 64)
        with self.assertRaises(ValueError):
            solve(Constraints(digit_sum=576, uppercase=True))
        with self.assertRaises(ValueError):
            solve(Constraints(digit_sum=2), "3")

    def test_reject_unsafe_or_excessive_inputs(self):
        for seed in (None, True, 4, "☁", "１２", "a\n", "a b", "a" * 65):
            with self.subTest(seed=seed), self.assertRaises(ValueError):
                solve(Constraints(), seed)
            self.assertFalse(satisfies(seed, Constraints()))
        for fields in (dict(min_length=0), dict(min_length=65), dict(uppercase=1), dict(digit_sum=False),
                       dict(digit_sum=-1), dict(digit_sum=577), dict(roman_product=0), dict(roman_product=4000),
                       dict(tokens=("abc",)), dict(tokens=(("a\n",),)), dict(tokens=((),)),
                       dict(tokens=(("a", "b"),) * 10)):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                Constraints(**fields)
