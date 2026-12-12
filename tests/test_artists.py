import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from festivalbeats_zl3785 import count_artist_appearances, normalize_artist_name, search_artist


@pytest.fixture
def lineup():
    return pd.DataFrame({
        "festival_id": [1, 1, 2, 2, 3, 3],
        "artist_id": [10, 10, 10, 11, 12, 13],
        "artist_name": ["Artist A", "Artist A", "ARTIST A", "Artist A", "DJ X  B 2 B  DJ Y", "A.*"],
        "festival_name": ["One", "One", "Two", "Two", "Three", "Three"],
    })


def test_normalization_preserves_punctuation_and_accents():
    assert normalize_artist_name("  DJ X\t B-2-B\n DJ Y ") == "dj x b2b dj y"
    assert normalize_artist_name("Björk & A.*") == "björk & a.*"
    assert normalize_artist_name("B2BRO") == "b2bro"


def test_search_keeps_original_names_and_distinct_ids(lineup):
    original = lineup.copy(deep=True)
    matches = search_artist(lineup, " artist   a ", exact=True)
    assert set(matches["artist_id"]) == {10, 11}
    assert matches["artist_name"].tolist() == ["Artist A", "Artist A", "ARTIST A", "Artist A"]
    assert "artist_name_normalized" in matches
    assert_frame_equal(lineup, original)


def test_b2b_query_finds_whole_act_without_splitting(lineup):
    matches = search_artist(lineup, "dj x B2B dj y", exact=True)
    assert matches["artist_id"].tolist() == [12]
    assert matches.iloc[0]["artist_name"] == "DJ X  B 2 B  DJ Y"


def test_substring_search_is_literal(lineup):
    assert search_artist(lineup, "A.*")["artist_id"].tolist() == [13]
    assert len(search_artist(lineup, "artist")) == 4
    assert search_artist(lineup, "artist", exact=True).empty


def test_counts_use_ids_and_unique_edition_pairs(lineup):
    original = lineup.copy(deep=True)
    counts = count_artist_appearances(lineup).set_index("artist_id")
    assert counts.loc[10, "festival_count"] == 2
    assert counts.loc[11, "festival_count"] == 1
    assert counts.loc[10, "artist_name"] == "Artist A"
    assert len(counts) == 4
    assert_frame_equal(lineup, original)


def test_empty_input_keeps_output_columns(lineup):
    empty = lineup.iloc[:0]
    assert search_artist(empty, "anything").empty
    counts = count_artist_appearances(empty)
    assert counts.empty
    assert counts.columns.tolist() == ["artist_id", "artist_name", "festival_count"]


@pytest.mark.parametrize("name", ["", "   ", None])
def test_invalid_query(lineup, name):
    with pytest.raises(ValueError):
        search_artist(lineup, name)


@pytest.mark.parametrize("function", [search_artist, count_artist_appearances])
def test_missing_identity_is_not_guessed(lineup, function):
    lineup.loc[0, "artist_id"] = None
    with pytest.raises(ValueError, match="missing"):
        if function is search_artist:
            function(lineup, "Artist A")
        else:
            function(lineup)


def test_missing_required_columns_and_invalid_options(lineup):
    with pytest.raises(ValueError, match="contain"):
        count_artist_appearances(lineup.drop(columns="festival_id"))
    with pytest.raises(ValueError, match="exact"):
        search_artist(lineup, "Artist A", exact="yes")


@pytest.mark.parametrize("name", ["A B2B B", "a b2b b", " A  b 2 b  B ", "A B-2-B B"])
def test_b2b_spellings_share_search_form(name):
    assert normalize_artist_name(name) == "a b2b b"
