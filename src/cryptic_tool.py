"""
cryptic_tool.py — a local, offline toolkit for solving cryptic crossword clues.

Combines three local data sources (no web calls at query time):
  1. WordNet          — precise, dictionary-grade synonyms (via nltk)
  2. Moby Thesaurus    — loose/colloquial synonyms (great for cryptic slang)
  3. A plain word list — for pattern matching against crossing letters

Also includes basic cryptic wordplay helpers: anagram search, hidden-word
search, charades, and a combined "solve" helper that chains synonym lookup
with a letter-pattern filter.

Usage as a library:

    from cryptic_tool import Thesaurus

    t = Thesaurus()
    t.synonyms("money", length=5)
    t.synonyms("money", pattern="?R???")     # ? = any letter
    t.anagram("stone")
    t.anagram("mostlapses", pattern=(5, 5))
    t.anagram_of_letters("stone", length=5)
    t.hidden_word("brainstorm", length=4)    # substrings hidden inside a word/phrase
    t.charade(["sun", "star"], pattern="S???LIGHT")
    t.pattern_match(pattern="C?T", )         # plain word-list pattern search

Usage from the command line:

    python cryptic_tool.py syn money --length 5
    python cryptic_tool.py syn money --pattern "?R???"
    python cryptic_tool.py anagram stone
    python cryptic_tool.py anagram stone --length 5
    python cryptic_tool.py anagram mostlapses --pattern "(5,5)"
    python cryptic_tool.py pattern "C?T"
    python cryptic_tool.py hidden brainstorm --length 4
    python cryptic_tool.py charade sun star --pattern "S???LIGHT"

Data files expected in ./cryptic_data/ (next to this script):
    moby_thesaurus.txt   — headword,syn1,syn2,... one entry per line
    wordlist.txt         — one word per line
    wordnet/             — unzipped NLTK wordnet corpus directory

If wordnet/ isn't present, the tool falls back to nltk's normal download
location (~/nltk_data) or downloads it on first run.
"""

from __future__ import annotations

import argparse
import fnmatch
import os
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Sequence
from functools import lru_cache
from typing import Optional

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cryptic_data")
MOBY_PATH = os.path.join(DATA_DIR, "moby_thesaurus.txt")
WORDLIST_PATH = os.path.join(DATA_DIR, "wordlist.txt")
WORDNET_DIR = os.path.join(DATA_DIR, "wordnet")


def _load_wordnet():
    """Load WordNet from the local folder or NLTK's data path.

    Download it if it is not already available.
    """
    import nltk

    if os.path.isdir(WORDNET_DIR):
        # nltk expects a "<search_path>/corpora/wordnet" layout. Copy our
        # bundled wordnet/ folder into a corpora/ subfolder once (cheap,
        # ~35MB) so nltk can find it without needing symlinks (which may
        # not be supported on all filesystems).
        shim_root = os.path.join(DATA_DIR, "_nltk_shim")
        corpora_dir = os.path.join(shim_root, "corpora")
        wn_dest = os.path.join(corpora_dir, "wordnet")
        if not os.path.isdir(wn_dest):
            import shutil

            os.makedirs(corpora_dir, exist_ok=True)
            shutil.copytree(WORDNET_DIR, wn_dest)
        nltk.data.path.insert(0, shim_root)

    try:
        from nltk.corpus import wordnet as wn

        wn.synsets("test")  # force load, raises if missing
        return wn
    except LookupError:
        nltk.download("wordnet")
        from nltk.corpus import wordnet as wn

        return wn


class Thesaurus:
    """Find crossword candidates using local word lists and synonyms."""

    def __init__(self, load_wordnet: bool = True):
        """Initialize the thesaurus, optionally loading WordNet."""
        self._moby = None
        self._wordlist = None
        self._wn = None
        if load_wordnet:
            try:
                self._wn = _load_wordnet()
            except Exception as e:
                print(f"[warning] WordNet unavailable ({e}); continuing with Moby + word list only.", file=sys.stderr)

    # ---------- data loading (lazy) ----------

    @property
    def moby(self):
        """Return the lazily loaded Moby synonym mapping."""
        if self._moby is None:
            self._moby = defaultdict(set)
            if os.path.exists(MOBY_PATH):
                with open(MOBY_PATH, encoding="utf-8", errors="ignore") as f:
                    for line in f:
                        parts = [p.strip() for p in line.strip().split(",") if p.strip()]
                        if not parts:
                            continue
                        head, syns = parts[0], parts[1:]
                        self._moby[head.lower()].update(s.lower() for s in syns)
            else:
                print(f"[warning] Moby thesaurus not found at {MOBY_PATH}", file=sys.stderr)
        return self._moby

    @property
    def wordlist(self):
        """Return the lazily loaded set of dictionary words."""
        if self._wordlist is None:
            self._wordlist = set()
            if os.path.exists(WORDLIST_PATH):
                with open(WORDLIST_PATH, encoding="utf-8", errors="ignore") as f:
                    self._wordlist = {line.strip().lower() for line in f if line.strip()}
            else:
                print(f"[warning] Word list not found at {WORDLIST_PATH}", file=sys.stderr)
        return self._wordlist

    # ---------- synonym lookup ----------

    def synonyms(
        self,
        word: str,
        length: Optional[int] = None,
        pattern: Optional[str] = None,
        sources: tuple = ("wordnet", "moby"),
    ) -> list:
        """Find single-word synonyms, optionally filtered by length and pattern.

        Filters:
          length  — exact letter count
          pattern — crossword-style pattern, '?' = any single letter
                    e.g. "?R???" matches a 5-letter word with R as 2nd letter

        Only single words are returned (multi-word phrases are skipped by
        default since crossword answers are usually single words; pass
        sources=("moby",) etc. to control which sources are consulted).
        """
        word = word.lower().strip()
        found = set()

        if "wordnet" in sources and self._wn is not None:
            for syn in self._wn.synsets(word):
                for lemma in syn.lemmas():
                    name = lemma.name().replace("_", " ")
                    found.add(name)

        if "moby" in sources:
            found.update(self.moby.get(word, set()))

        # keep single words only (crossword answers are typically one word)
        single_words = {w for w in found if " " not in w and w.isalpha()}

        return sorted(self._filter(single_words, length=length, pattern=pattern))

    # ---------- pattern matching against the raw word list ----------

    def pattern_match(self, pattern: Optional[str] = None, length: Optional[int] = None) -> list:
        """Search the word list by length and/or crossword pattern.

        Matches are independent of any synonym relationship.
        """
        return sorted(self._filter(self.wordlist, length=length, pattern=pattern))

    @staticmethod
    def _filter(words, length=None, pattern=None):
        out = words
        if length is not None:
            out = {w for w in out if len(w) == length}
        if pattern is not None:
            pat = pattern.lower().replace("?", "?")  # fnmatch uses '?' natively
            out = {w for w in out if len(w) == len(pattern) and fnmatch.fnmatch(w, pat)}
        return out

    # ---------- wordplay helpers ----------

    def charade(
        self,
        parts: Sequence[str],
        length: int | None = None,
        pattern: str | None = None,
        sources: tuple[str, ...] = ("wordnet", "moby"),
    ) -> list[str]:
        """Find word-list answers made from ordered clue-part synonyms or literals.

        Parts may be multi-word synonym queries, but literal parts and synonyms
        must be single alphabetic words. Length and pattern filter the complete
        answer. Raise ValueError for empty parts or a non-positive length.
        """
        if isinstance(parts, str) or not parts or any(not isinstance(part, str) or not part.strip() for part in parts):
            raise ValueError("parts must contain non-empty clue strings")
        if length is not None and (type(length) is not int or length <= 0):
            raise ValueError("length must be a positive integer")

        candidates = []
        for part in parts:
            part = part.strip().lower()
            words = set(self.synonyms(part, sources=sources))
            if part.isalpha():
                words.add(part)
            if not words:
                return []
            candidates.append(words)

        sizes = [{len(word) for word in words} for words in candidates]
        min_length = sum(min(lengths) for lengths in sizes)
        max_length = sum(max(lengths) for lengths in sizes)
        matches = []
        for word in self._filter(self.wordlist, length=length, pattern=pattern):
            if not min_length <= len(word) <= max_length:
                continue
            offsets = {0}
            for words, lengths in zip(candidates, sizes):
                offsets = {
                    end
                    for start in offsets
                    for size in lengths
                    if (end := start + size) <= len(word) and word[start:end] in words
                }
                if not offsets:
                    break
            if len(word) in offsets:
                matches.append(word)
        return sorted(matches)

    def anagram(self, letters: str, length: int | None = None, pattern: tuple[int, ...] | None = None) -> list[str]:
        """Find anagrams using every letter exactly once.

        With pattern=(5, 5), return space-separated pairs of five-letter
        words. Each slot is filled from the word list; only complete
        answers are returned, sorted, including different word orders.
        Case and spaces in letters are ignored. Without a pattern, keep
        the single-word behavior.

        Raise ValueError if pattern contains no lengths, non-positive or
        non-integer lengths, does not account for all letters, or is
        combined with length.
        """
        letters = letters.lower().replace(" ", "")
        if pattern is not None:
            if length is not None:
                raise ValueError("use either length or pattern, not both")
            if not pattern or any(type(size) is not int or size <= 0 for size in pattern):
                raise ValueError("pattern must contain positive integer word lengths")
            if sum(pattern) != len(letters):
                raise ValueError("pattern lengths must add up to the number of letters")

            pool = Counter(letters)
            candidates: dict[int, list[tuple[str, Counter[str]]]] = {size: [] for size in pattern}
            for word in self.wordlist:
                if len(word) not in candidates:
                    continue
                counts = Counter(word)
                if all(pool[ch] >= count for ch, count in counts.items()):
                    candidates[len(word)].append((word, counts))

            word_lengths = pattern

            @lru_cache(maxsize=None)
            def search(remaining: str, slot: int) -> tuple[tuple[str, ...], ...]:
                if slot == len(word_lengths):
                    return ((),) if not remaining else ()
                available = Counter(remaining)
                matches = []
                for word, counts in candidates[word_lengths[slot]]:
                    if all(available[ch] >= count for ch, count in counts.items()):
                        rest = "".join(sorted((available - counts).elements()))
                        for suffix in search(rest, slot + 1):
                            matches.append((word, *suffix))
                return tuple(matches)

            return sorted(" ".join(words) for words in search("".join(sorted(letters)), 0))

        key = "".join(sorted(letters))
        target_len = length or len(letters)
        results = []
        for w in self.wordlist:
            if len(w) != target_len:
                continue
            if len(w) != len(letters):
                # allow anagram of a subset only if length explicitly shorter
                continue
            if "".join(sorted(w)) == key:
                results.append(w)
        return sorted(results)

    def anagram_of_subset(self, letters: str, length: int) -> list:
        """Find words of the given length using a subset of the letters.

        Each letter is used at most as many times as it appears in the input.
        """
        from collections import Counter

        letters = letters.lower().replace(" ", "")
        pool = Counter(letters)
        results = []
        for w in self.wordlist:
            if len(w) != length:
                continue
            wc = Counter(w)
            if all(pool[ch] >= cnt for ch, cnt in wc.items()):
                results.append(w)
        return sorted(results)

    def hidden_word(self, fodder: str, length: int, reverse: bool = False) -> list:
        """Find words hidden as contiguous substrings of the fodder.

        Spaces are ignored. If `reverse` is true, search backwards only.
        """
        fodder = fodder.lower().replace(" ", "")
        if reverse:
            fodder = fodder[::-1]
        found = set()
        for i in range(len(fodder) - length + 1):
            sub = fodder[i : i + length]
            if sub in self.wordlist:
                found.add(sub)
        return sorted(found)

    def solve(self, clue_word: str, length: Optional[int] = None, pattern: Optional[str] = None) -> list:
        """Find synonyms of the clue word filtered by length and pattern.

        Return an empty list if no synonyms match.
        """
        return self.synonyms(clue_word, length=length, pattern=pattern)


# ---------------- CLI ----------------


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


if __name__ == "__main__":
    main()
