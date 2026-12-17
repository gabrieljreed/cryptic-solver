import subprocess
import sys

import pytest

from cryptic_tool import Thesaurus, main


def test_solver_module_exposes_thesaurus():
    from cryptic_tool.solver import Thesaurus as SolverThesaurus

    assert SolverThesaurus is Thesaurus


def test_module_cli_shows_help():
    result = subprocess.run(
        [sys.executable, "-m", "cryptic_tool", "--help"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "Local cryptic-crossword helper toolkit" in result.stdout


@pytest.fixture
def charade_tool():
    tool = Thesaurus(load_wordnet=False)
    tool._wordlist = {"catfish", "fishcat", "lionfish", "catfishy"}
    tool._moby = {
        "feline": {"cat", "catf", "lion"},
        "sea creature": {"fish", "ish"},
    }
    return tool


@pytest.fixture
def hidden_word_tool():
    tool = Thesaurus(load_wordnet=False)
    tool._wordlist = {"cat", "tac"}
    return tool


@pytest.fixture
def anagram_tool():
    tool = Thesaurus(load_wordnet=False)
    tool._wordlist = {"epsom", "salts", "lapse", "stops", "stone", "tones"}
    return tool


def test_charade_combines_synonyms_in_order_and_deduplicates_answers(charade_tool):
    assert charade_tool.charade(["feline", "sea creature"]) == ["catfish", "lionfish"]
    assert charade_tool.charade(["sea creature", "feline"]) == ["fishcat"]


def test_charade_includes_literal_parts_and_normalizes_case(charade_tool):
    assert charade_tool.charade([" CAT ", "FISH"]) == ["catfish"]


def test_charade_filters_the_complete_answer(charade_tool):
    assert charade_tool.charade(["feline", "sea creature"], length=7) == ["catfish"]
    assert charade_tool.charade(["feline", "sea creature"], pattern="L???FISH") == ["lionfish"]
    assert charade_tool.charade(["feline", "sea creature"], length=7, pattern="L???FISH") == []


def test_charade_respects_synonym_sources(charade_tool):
    assert charade_tool.charade(["feline", "sea creature"], sources=()) == []
    assert charade_tool.charade(["cat", "fish"], sources=()) == ["catfish"]


def test_charade_supports_more_than_two_parts(charade_tool):
    charade_tool._wordlist = {"catfish"}
    assert charade_tool.charade(["cat", "f", "ish"]) == ["catfish"]


@pytest.mark.parametrize("parts", [[], [""], ["cat", "  "]])
def test_charade_rejects_empty_parts(charade_tool, parts):
    with pytest.raises(ValueError):
        charade_tool.charade(parts)


@pytest.mark.parametrize("length", [0, -1, True, 1.5])
def test_charade_rejects_invalid_lengths(charade_tool, length):
    with pytest.raises(ValueError):
        charade_tool.charade(["cat", "fish"], length=length)


def test_charade_cli_combines_parts_and_filters_answers(charade_tool, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["cryptic_tool.py", "charade", "feline", "sea creature", "--pattern", "C?TFISH"])
    monkeypatch.setattr("cryptic_tool.cli.Thesaurus", lambda: charade_tool)
    main()
    assert capsys.readouterr().out == "1 result(s):\n  catfish\n"


def test_charade_cli_reports_invalid_length(charade_tool, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["cryptic_tool.py", "charade", "cat", "fish", "--length", "0"])
    monkeypatch.setattr("cryptic_tool.cli.Thesaurus", lambda: charade_tool)
    with pytest.raises(SystemExit) as caught:
        main()
    assert caught.value.code == 2
    assert "length must be a positive integer" in capsys.readouterr().err


def test_hidden_word_searches_forward_by_default(hidden_word_tool):
    assert hidden_word_tool.hidden_word("TA C", length=3) == ["tac"]


def test_hidden_word_searches_backwards_across_spaces_when_requested(hidden_word_tool):
    assert hidden_word_tool.hidden_word("TA C", length=3, reverse=True) == ["cat"]


def test_hidden_word_reverse_results_are_sorted_and_deduplicated(hidden_word_tool):
    assert hidden_word_tool.hidden_word("TAC CAT TAC", length=3, reverse=True) == ["cat", "tac"]


def test_hidden_word_cli_searches_backwards_when_requested(hidden_word_tool, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["cryptic_tool.py", "hidden", "TA C", "--length", "3", "--reverse"])
    monkeypatch.setattr("cryptic_tool.cli.Thesaurus", lambda: hidden_word_tool)
    main()
    assert capsys.readouterr().out == "1 result(s):\n  cat\n"


def test_anagram_returns_only_complete_anagrams_in_each_slot_order(anagram_tool):
    assert anagram_tool.anagram("mostlapses", pattern=(5, 5)) == ["epsom salts", "salts epsom"]


def test_anagram_normalizes_case_and_spaces(anagram_tool):
    assert anagram_tool.anagram("MOST LAPSES", pattern=(5, 5)) == ["epsom salts", "salts epsom"]


def test_anagram_rejects_dead_ends_and_letter_overuse(anagram_tool):
    anagram_tool._wordlist = {"epsom", "lapse", "stops"}
    assert anagram_tool.anagram("mostlapses", pattern=(5, 5)) == []


def test_anagram_supports_three_words_and_repeated_words(anagram_tool):
    anagram_tool._wordlist = {"a", "to", "too"}
    assert anagram_tool.anagram("atooto", pattern=(1, 2, 3)) == ["a to too"]
    assert anagram_tool.anagram("toto", pattern=(2, 2)) == ["to to"]


def test_anagram_preserves_single_word_searches(anagram_tool):
    assert anagram_tool.anagram("stone") == ["stone", "tones"]
    assert anagram_tool.anagram("stone", length=4) == []
    assert anagram_tool.anagram("stone", pattern=(5,)) == ["stone", "tones"]


@pytest.mark.parametrize("pattern", [(), (0, 10), (-1, 11), (5.0, 5), (True, 9), (5, 4)])
def test_anagram_rejects_invalid_patterns(anagram_tool, pattern):
    with pytest.raises(ValueError):
        anagram_tool.anagram("mostlapses", pattern=pattern)


def test_anagram_rejects_combining_length_and_pattern(anagram_tool):
    with pytest.raises(ValueError):
        anagram_tool.anagram("mostlapses", length=10, pattern=(5, 5))


@pytest.mark.parametrize("pattern", ["(5, 5)", "5,5"])
def test_anagram_cli_accepts_enumeration_with_optional_parentheses(anagram_tool, monkeypatch, capsys, pattern):
    monkeypatch.setattr(sys, "argv", ["cryptic_tool.py", "anagram", "mostlapses", "--pattern", pattern])
    monkeypatch.setattr("cryptic_tool.cli.Thesaurus", lambda: anagram_tool)
    main()
    assert capsys.readouterr().out == "2 result(s):\n  epsom salts\n  salts epsom\n"


@pytest.mark.parametrize(
    ("flags", "message"),
    [
        (["--pattern", "(5,0)"], "positive integers"),
        (["--pattern", "(5,5"], "expected word lengths"),
        (["--pattern", "5,,5"], "expected word lengths"),
        (["--pattern", "5.5,5"], "expected word lengths"),
        (["--pattern", "(5,4)"], "add up to the number of letters"),
        (["--pattern", "(5,5)", "--length", "10"], "not allowed with"),
    ],
)
def test_anagram_cli_reports_invalid_input(anagram_tool, monkeypatch, capsys, flags, message):
    monkeypatch.setattr(sys, "argv", ["cryptic_tool.py", "anagram", "mostlapses", *flags])
    monkeypatch.setattr("cryptic_tool.cli.Thesaurus", lambda: anagram_tool)
    with pytest.raises(SystemExit) as caught:
        main()
    assert caught.value.code == 2
    assert message in capsys.readouterr().err
