"""The name matching that pairs an output channel with its virtual input
channel for the full-travel cover commands."""
from __future__ import annotations

from custom_components.innoxel import _fuzzy_match, _normalize_tokens, _pair_covers


def test_tokens_are_normalised():
    assert _normalize_tokens("Büro OG Store") == ["buro", "og", "store"]
    assert _normalize_tokens("Küche1") == ["kuche", "1"]
    assert _normalize_tokens("Zimmer 2b") == ["zimmer", "2", "b"]
    assert _normalize_tokens("Wohnen (Süd)") == ["wohnen", "sud"]
    assert _normalize_tokens("") == []


def test_exact_and_partial_matches():
    assert _fuzzy_match("Büro OG Store", "Buero OG Store") < 1.0  # "buro" vs "buero" is only a prefix match
    assert _fuzzy_match("Büro OG Store", "Büro OG Store") == 1.0
    assert _fuzzy_match("Kueche Store", "Kueche Storen") == 0.9  # one exact token, one prefix match
    assert _fuzzy_match("Bad", "Bad OG") == 1.0  # every output token found
    assert _fuzzy_match("Bad OG", "Bad") == 0.5
    assert _fuzzy_match("Garage", "Keller") == 0.0
    assert _fuzzy_match("", "Keller") == 0.0


def _pairs(covers: list[str], inputs: list[str]) -> dict[int, str]:
    """Position of the cover -> name of the input pair it got."""
    found = _pair_covers(list(enumerate(covers)), inputs)
    return {key: base for key, (base, _score) in found.items()}


def test_pairs_that_were_found_before_are_still_found():
    assert _pairs(["stube süd", "küche"], ["stube süd"]) == {0: "stube süd"}
    # similar names: a plural, words left out on either side, another spelling
    assert _pairs(["kueche store"], ["kueche storen"]) == {0: "kueche storen"}
    assert _pairs(["bad"], ["bad store"]) == {0: "bad store"}
    assert _pairs(["storen büro og"], ["büro og"]) == {0: "büro og"}
    assert _pairs(["büro og store"], ["buero og store"]) == {0: "buero og store"}
    assert _pairs(["büro"], ["buro"]) == {0: "buro"}
    # a number on one side only is no contradiction
    assert _pairs(["storen büro"], ["storen büro 1"]) == {0: "storen büro 1"}
    assert _pairs(["garage"], ["keller"]) == {}
    assert _pairs([], ["keller"]) == {}


def test_the_same_name_wins_over_similar_ones():
    assert _pairs(["bad"], ["bad og", "bad"]) == {0: "bad"}
    assert _pairs(["bad"], ["bad og", "Bad"]) == {0: "Bad"}
    # of two similar ones the name with fewer words of its own, not the first
    assert _pairs(["bad"], ["bad og store", "bad store"]) == {0: "bad store"}
    assert _pairs(["bad"], ["bad og", "bad eg"]) == {0: "bad og"}


def test_names_with_different_numbers_are_not_paired():
    assert _pairs(["storen büro 1"], ["storen büro 2"]) == {}
    assert _pairs(["büro 1"], ["büro 10"]) == {}
    assert _pairs(["zimmer 2b"], ["zimmer 3b"]) == {}
    assert _pairs(["storen büro 1", "storen büro 2"], ["storen büro 2", "storen büro 1"]) == {
        0: "storen büro 1", 1: "storen büro 2",
    }


def test_an_input_pair_goes_to_one_cover_only():
    # the same name twice: the first has it, the second gets no other either
    assert _pairs(["storen büro", "storen büro"], ["storen büro", "storen büro zentral"]) == {0: "storen büro"}
    # the pair of "bad og" is not there for "bad" as well
    assert _pairs(["bad", "bad og"], ["bad og"]) == {1: "bad og"}
    assert _pairs(["bad", "bad og"], ["bad og", "bad store"]) == {0: "bad store", 1: "bad og"}
    # similar names: the closer cover has it, whatever the order; equally close, the first
    assert _pairs(["kueche", "kueche store"], ["kueche storen"]) == {1: "kueche storen"}
    assert _pairs(["kueche store", "kueche"], ["kueche storen"]) == {0: "kueche storen"}
    assert _pairs(["bad", "bad og"], ["bad og store"]) == {1: "bad og store"}
    assert _pairs(["büro 1", "büro 2"], ["büro"]) == {}
    assert _pairs(["storen büro 1", "storen büro 2"], ["storen büro"]) == {0: "storen büro"}
