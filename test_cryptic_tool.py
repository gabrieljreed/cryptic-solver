import contextlib
import io
import unittest
from unittest.mock import patch

from cryptic_tool import Thesaurus, main


class HiddenWordTests(unittest.TestCase):
    def setUp(self):
        self.tool = Thesaurus(load_wordnet=False)
        self.tool._wordlist = {"cat", "tac"}

    def test_searches_forward_by_default(self):
        self.assertEqual(self.tool.hidden_word("TA C", length=3), ["tac"])

    def test_searches_backwards_across_spaces_when_requested(self):
        self.assertEqual(self.tool.hidden_word("TA C", length=3, reverse=True), ["cat"])

    def test_reverse_results_are_sorted_and_deduplicated(self):
        self.assertEqual(self.tool.hidden_word("TAC CAT TAC", length=3, reverse=True), ["cat", "tac"])

    def test_cli_searches_backwards_when_requested(self):
        output = io.StringIO()
        with (
            patch(
                "sys.argv",
                ["cryptic_tool.py", "hidden", "TA C", "--length", "3", "--reverse"],
            ),
            patch("cryptic_tool.Thesaurus", return_value=self.tool),
            contextlib.redirect_stdout(output),
        ):
            main()
        self.assertEqual(output.getvalue(), "1 result(s):\n  cat\n")


class AnagramTests(unittest.TestCase):
    def setUp(self):
        self.tool = Thesaurus(load_wordnet=False)
        self.tool._wordlist = {"epsom", "salts", "lapse", "stops", "stone", "tones"}

    def test_returns_only_complete_anagrams_in_each_slot_order(self):
        self.assertEqual(
            self.tool.anagram("mostlapses", pattern=(5, 5)),
            ["epsom salts", "salts epsom"],
        )

    def test_normalizes_case_and_spaces(self):
        self.assertEqual(
            self.tool.anagram("MOST LAPSES", pattern=(5, 5)),
            ["epsom salts", "salts epsom"],
        )

    def test_rejects_dead_ends_and_letter_overuse(self):
        self.tool._wordlist = {"epsom", "lapse", "stops"}
        self.assertEqual(self.tool.anagram("mostlapses", pattern=(5, 5)), [])

    def test_supports_three_words_and_repeated_words(self):
        self.tool._wordlist = {"a", "to", "too"}
        self.assertEqual(self.tool.anagram("atooto", pattern=(1, 2, 3)), ["a to too"])
        self.assertEqual(self.tool.anagram("toto", pattern=(2, 2)), ["to to"])

    def test_preserves_single_word_searches(self):
        self.assertEqual(self.tool.anagram("stone"), ["stone", "tones"])
        self.assertEqual(self.tool.anagram("stone", length=4), [])
        self.assertEqual(self.tool.anagram("stone", pattern=(5,)), ["stone", "tones"])

    def test_rejects_invalid_patterns(self):
        for pattern in ((), (0, 10), (-1, 11), (5.0, 5), (True, 9), (5, 4)):
            with self.subTest(pattern=pattern), self.assertRaises(ValueError):
                self.tool.anagram("mostlapses", pattern=pattern)

    def test_rejects_combining_length_and_pattern(self):
        with self.assertRaises(ValueError):
            self.tool.anagram("mostlapses", length=10, pattern=(5, 5))

    def test_cli_accepts_enumeration_with_optional_parentheses(self):
        for pattern in ("(5, 5)", "5,5"):
            output = io.StringIO()
            with (
                self.subTest(pattern=pattern),
                patch(
                    "sys.argv",
                    ["cryptic_tool.py", "anagram", "mostlapses", "--pattern", pattern],
                ),
                patch("cryptic_tool.Thesaurus", return_value=self.tool),
                contextlib.redirect_stdout(output),
            ):
                main()
                self.assertEqual(
                    output.getvalue(),
                    "2 result(s):\n  epsom salts\n  salts epsom\n",
                )

    def test_cli_reports_invalid_input(self):
        for flags, message in (
            (["--pattern", "(5,0)"], "positive integers"),
            (["--pattern", "(5,5"], "expected word lengths"),
            (["--pattern", "5,,5"], "expected word lengths"),
            (["--pattern", "5.5,5"], "expected word lengths"),
            (["--pattern", "(5,4)"], "add up to the number of letters"),
            (["--pattern", "(5,5)", "--length", "10"], "not allowed with"),
        ):
            error = io.StringIO()
            with (
                self.subTest(flags=flags),
                patch("sys.argv", ["cryptic_tool.py", "anagram", "mostlapses", *flags]),
                patch("cryptic_tool.Thesaurus", return_value=self.tool),
                contextlib.redirect_stderr(error),
            ):
                with self.assertRaises(SystemExit) as caught:
                    main()
                self.assertEqual(caught.exception.code, 2)
                self.assertIn(message, error.getvalue())


if __name__ == "__main__":
    unittest.main()
