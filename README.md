# Cryptic Crossword Toolkit

Fully local/offline. No web APIs at query time.

## Setup

1. Install the project with `pip install .` from the project root.
2. `pip install nltk` (only needed for the WordNet-backed synonym source; everything else is pure stdlib).

`cryptic_data/` contains:
- `moby_thesaurus.txt` — Moby Thesaurus (public domain), loose/colloquial synonyms — great for cryptic slang like "money" → "bread", "brass", "loot".
- `wordlist.txt` — ~370k English words, for pattern/anagram matching.
- `wordnet/` — the NLTK WordNet corpus, for precise dictionary synonyms.

## Tests

Install pytest with `pip install pytest`, then run `python -m pytest` from
the project root.

## Command line

```
python -m cryptic_tool syn money --length 5
python -m cryptic_tool syn money --pattern "?R???"     # ? = any letter, R is 2nd letter
python -m cryptic_tool pattern "C?T"                    # plain word-list pattern search
python -m cryptic_tool anagram stone
python -m cryptic_tool anagram stone --length 5
python -m cryptic_tool anagram mostlapses --pattern "(5,5)"  # includes epsom salts
python -m cryptic_tool subset-anagram stones --length 5  # word using a subset of these letters
python -m cryptic_tool hidden brainstorm --length 4       # hidden-word device
python -m cryptic_tool hidden "tac" --length 3 --reverse  # backwards hidden word: cat
python -m cryptic_tool charade sun star --pattern "S???LIGHT"  # includes starlight
```

The installed `cryptic_solver` command accepts the same arguments.

## As a library

```python
from cryptic_tool import Thesaurus

t = Thesaurus()
t.synonyms("money", length=5)
t.synonyms("money", pattern="?R???")
t.anagram("stone")
t.anagram("mostlapses", pattern=(5, 5))  # includes "epsom salts"
t.anagram_of_subset("stones", length=5)
t.hidden_word("brainstorm", length=4)
t.hidden_word("tac", length=3, reverse=True)  # search backwards only
t.charade(["sun", "star"], pattern="S???LIGHT")  # includes starlight
```

Hidden-word searches ignore spaces and case. They search forwards by default;
use `--reverse` or `reverse=True` to search backwards instead.

## Multi-word anagrams

Use `--pattern "(5,5)"` (or `--pattern "5,5"`) to specify the length of
each word, in order. In Python, pass `pattern=(5, 5)` to `anagram()`.
Patterns can contain any number of positive word lengths, and their sum
must equal the number of input letters (case and spaces are ignored).
Use either `--length` or `--pattern`, not both. Invalid patterns produce
a command-line error or raise `ValueError` in Python.

Only complete answers using every letter exactly once are returned, as
sorted, lowercase, space-separated strings. Words may repeat if enough
letters remain. Results are dictionary-word combinations, not ranked
phrases, so both `epsom salts` and `salts epsom` can appear alongside other
valid combinations. Long inputs and patterns with many short words can
produce many results.

## Charades

Give the clue parts in order; quote a multi-word part on the command line.
The helper looks up single-word synonyms for each part, also allowing a
single alphabetic part to stand for itself, and joins one candidate per part.
Only complete words in the word list are returned, sorted and deduplicated.
For example, `sun` can give `star` and `star` can give `light`, producing
`starlight`. Results are not ranked or checked against the clue's definition.

Use `--length` and/or `--pattern` to filter the full answer (or `length`
and `pattern` in Python). Length must be a positive integer. Python callers
can select synonym sources with `sources`, as with `synonyms()`. No matches
returns an empty list in Python or `No results.` on the command line. This
does not parse whole clues or add cryptic abbreviations.

## Notes / next steps

- Synonym results merge WordNet + Moby; pass `sources=("moby",)` or
  `sources=("wordnet",)` to `synonyms()` if you want just one.
- Not yet covered: homophones, standalone reversals, and container/insertion
  wordplay — these are natural next additions on
  top of the same word list and synonym data.
- If you ever want to move off Moby/WordNet's occasional dated slang, you
  can layer in another local wordlist/thesaurus the same way — just drop
  the file into `cryptic_data/` and add a loader method.
