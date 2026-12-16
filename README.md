# Cryptic Crossword Toolkit

Fully local/offline. No web APIs at query time.

## Setup

1. Put `cryptic_tool.py` and the `cryptic_data/` folder in the same directory.
2. `pip install nltk` (only needed for the WordNet-backed synonym source; everything else is pure stdlib).

`cryptic_data/` contains:
- `moby_thesaurus.txt` — Moby Thesaurus (public domain), loose/colloquial synonyms — great for cryptic slang like "money" → "bread", "brass", "loot".
- `wordlist.txt` — ~370k English words, for pattern/anagram matching.
- `wordnet/` — the NLTK WordNet corpus, for precise dictionary synonyms.

## Command line

```
python cryptic_tool.py syn money --length 5
python cryptic_tool.py syn money --pattern "?R???"     # ? = any letter, R is 2nd letter
python cryptic_tool.py pattern "C?T"                     # plain word-list pattern search
python cryptic_tool.py anagram stone
python cryptic_tool.py anagram stone --length 5
python cryptic_tool.py subset-anagram stones --length 5  # word using a subset of these letters
python cryptic_tool.py hidden brainstorm --length 4       # hidden-word device
```

## As a library

```python
from cryptic_tool import Thesaurus

t = Thesaurus()
t.synonyms("money", length=5)
t.synonyms("money", pattern="?R???")
t.anagram("stone")
t.anagram_of_subset("stones", length=5)
t.hidden_word("brainstorm", length=4)
```

## Notes / next steps

- Synonym results merge WordNet + Moby; pass `sources=("moby",)` or
  `sources=("wordnet",)` to `synonyms()` if you want just one.
- Not yet covered: homophones, reversals, charades (combining word chunks),
  and container/insertion wordplay — these are natural next additions on
  top of the same word list and synonym data.
- If you ever want to move off Moby/WordNet's occasional dated slang, you
  can layer in another local wordlist/thesaurus the same way — just drop
  the file into `cryptic_data/` and add a loader method.
