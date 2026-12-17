"""
Local, offline tools for solving cryptic crossword clues.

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

Data files expected in the neighboring cryptic_data/ directory:
    moby_thesaurus.txt   — headword,syn1,syn2,... one entry per line
    wordlist.txt         — one word per line
    wordnet/             — unzipped NLTK wordnet corpus directory

If wordnet/ isn't present, the tool falls back to nltk's normal download
location (~/nltk_data) or downloads it on first run.
"""

from __future__ import annotations

import fnmatch
import sys
from collections import Counter, defaultdict
from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path
from typing import Optional

DATA_DIR = Path(__file__).absolute().parent.parent / "cryptic_data"
MOBY_PATH = DATA_DIR / "moby_thesaurus.txt"
WORDLIST_PATH = DATA_DIR / "wordlist.txt"
WORDNET_DIR = DATA_DIR / "wordnet"


def _load_wordnet():
    """Load WordNet from the local folder or NLTK's data path.

    Download it if it is not already available.
    """
    import nltk

    if WORDNET_DIR.is_dir():
        # nltk expects a "<search_path>/corpora/wordnet" layout. Copy our
        # bundled wordnet/ folder into a corpora/ subfolder once (cheap,
        # ~35MB) so nltk can find it without needing symlinks (which may
        # not be supported on all filesystems).
        shim_root = DATA_DIR / "_nltk_shim"
        corpora_dir = shim_root / "corpora"
        wn_dest = corpora_dir / "wordnet"
        if not wn_dest.is_dir():
            import shutil

            corpora_dir.mkdir(parents=True, exist_ok=True)
            shutil.copytree(WORDNET_DIR, wn_dest)
        nltk.data.path.insert(0, str(shim_root))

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
            if MOBY_PATH.exists():
                with MOBY_PATH.open(encoding="utf-8", errors="ignore") as f:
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
            if WORDLIST_PATH.exists():
                with WORDLIST_PATH.open(encoding="utf-8", errors="ignore") as f:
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
