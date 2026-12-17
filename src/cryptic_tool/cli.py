"""Command-line interface for the cryptic crossword solver."""

from __future__ import annotations

import argparse
import re

from .solver import Thesaurus


def _parse_anagram_pattern(value: str) -> tuple[int, ...]:
    """Parse a comma-separated crossword enumeration, optionally parenthesized."""
    value = value.strip()
    if value.startswith("(") and value.endswith(")"):
        value = value[1:-1].strip()
    if not re.fullmatch(r"[0-9]+(?:\s*,\s*[0-9]+)*", value):
        raise argparse.ArgumentTypeError("expected word lengths such as '(5,5)'")
    lengths = tuple(int(size) for size in value.split(","))
    if any(size <= 0 for size in lengths):
        raise argparse.ArgumentTypeError("word lengths must be positive integers")
    return lengths


def main():
    """Run the command-line interface."""
    parser = argparse.ArgumentParser(description="Local cryptic-crossword helper toolkit")
    sub = parser.add_subparsers(dest="command", required=True)

    p_syn = sub.add_parser("syn", help="find synonyms of a word")
    p_syn.add_argument("word")
    p_syn.add_argument("--length", type=int)
    p_syn.add_argument("--pattern", type=str, help="e.g. '?R???' (5 letters, R 2nd)")

    p_pat = sub.add_parser("pattern", help="search the plain word list by pattern")
    p_pat.add_argument("pattern", help="e.g. 'C?T'")

    p_ana = sub.add_parser("anagram", help="find real-word anagrams of some letters")
    p_ana.add_argument("letters")
    ana_shape = p_ana.add_mutually_exclusive_group()
    ana_shape.add_argument("--length", type=int)
    ana_shape.add_argument("--pattern", type=_parse_anagram_pattern, help="word lengths, e.g. '(5,5)' or '5,5'")

    p_sub = sub.add_parser("subset-anagram", help="find words of given length using a subset of the letters")
    p_sub.add_argument("letters")
    p_sub.add_argument("--length", type=int, required=True)

    p_hid = sub.add_parser("hidden", help="find hidden words inside a fodder string")
    p_hid.add_argument("fodder")
    p_hid.add_argument("--length", type=int, required=True)
    p_hid.add_argument("--reverse", action="store_true", help="search backwards instead")

    p_charade = sub.add_parser("charade", help="combine ordered clue-part synonyms into words")
    p_charade.add_argument("parts", nargs="+", help="ordered clue parts; quote multi-word parts")
    p_charade.add_argument("--length", type=int)
    p_charade.add_argument("--pattern", help="crossing-letter pattern, e.g. 'C?TFISH'")

    args = parser.parse_args()
    t = Thesaurus()

    if args.command == "syn":
        results = t.synonyms(args.word, length=args.length, pattern=args.pattern)
    elif args.command == "pattern":
        results = t.pattern_match(pattern=args.pattern)
    elif args.command == "anagram":
        try:
            results = t.anagram(args.letters, length=args.length, pattern=args.pattern)
        except ValueError as exc:
            parser.error(str(exc))
    elif args.command == "subset-anagram":
        results = t.anagram_of_subset(args.letters, args.length)
    elif args.command == "hidden":
        results = t.hidden_word(args.fodder, args.length, reverse=args.reverse)
    elif args.command == "charade":
        try:
            results = t.charade(args.parts, length=args.length, pattern=args.pattern)
        except ValueError as exc:
            parser.error(str(exc))
    else:
        results = []

    if results:
        print(f"{len(results)} result(s):")
        for r in results:
            print(f"  {r}")
    else:
        print("No results.")
